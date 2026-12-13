-- Exact candidate receipt triggers, disjoint success/transport-failure routes.
CREATE TRIGGER p02_g2_success_receipt BEFORE INSERT ON public.decision_radar_ingestion_receipts
FOR EACH ROW WHEN (NOT (NEW.notes ? 'transport_failure_target'))
EXECUTE FUNCTION investment_os_internal.br_etfiq_bind_page_receipt_v1();
CREATE TRIGGER p02_g2_failed_receipt BEFORE INSERT ON public.decision_radar_ingestion_receipts
FOR EACH ROW WHEN (NEW.notes ? 'transport_failure_target')
EXECUTE FUNCTION investment_os_internal.br_etfiq_bind_transport_failure_v1();

DO $test$
DECLARE
    t timestamptz:=clock_timestamp()-interval '2 minutes';
    d date:=(t AT TIME ZONE 'America/New_York')::date-1;
    k text:='AUTO-ETFIQ-'||to_char(t AT TIME ZONE 'Europe/Warsaw','YYYYMMDD-HH24MI');
    ids bigint[];
BEGIN
    INSERT INTO public.market_indicators
    SELECT 'DR_EQ_VOO_TR'||w,true,'PERCENT' FROM unnest(ARRAY['1W','1M','3M']) w;
    INSERT INTO public.market_indicators VALUES('DR_EQ_SPY_MA200_DISTANCE',true,'PERCENT');
    INSERT INTO public.market_source_candidates
    SELECT indicator_code,'ETFIQ computed metrics',CASE WHEN indicator_code LIKE 'DR_EQ_VOO_%'
        THEN 'https://etfiq.com/markets/' ELSE 'https://etfiq.com/funds/spy/technical/' END,
        'APPROVED',0 FROM public.market_indicators;
    INSERT INTO public.decision_radar_source_occurrences
    SELECT row_number() OVER(ORDER BY indicator_code),'ETFIQ_COMPUTED',indicator_code,
        'ETFIQ computed metrics',d,ARRAY[d],'ETFIQ '||d::text,'GLOBAL',
        t-interval '1 day',t-interval '1 day',t-interval '1 day'
    FROM public.market_indicators;
    SELECT array_agg(occurrence_id ORDER BY occurrence_id) INTO ids
    FROM public.decision_radar_source_occurrences;
    INSERT INTO radar_runtime.etfiq_fetch_log(
        run_key,mode,status,slot_at,dispatched_at,requests,due_ids,original_due_ids)
    VALUES(k,'DUE','REQUESTED',t,t,jsonb_build_array(
        jsonb_build_object('kind','VOO','url','https://etfiq.com/markets/','request_id',101),
        jsonb_build_object('kind','SPY','url','https://etfiq.com/funds/spy/technical/','request_id',102)),
        ids,NULL);
    INSERT INTO net._http_response VALUES
        (101,200,false,NULL,t,'<div data-markets-asof="'||d||'">P02_G2_SYNTHETIC_VOO'||repeat(' ',10000)),
        (102,503,false,NULL,t,'synthetic unavailable');
    IF (SELECT count(*) FROM investment_os_internal.br_control_execution_v1)<>2
    THEN RAISE EXCEPTION 'P02_G2_RESERVATION'; END IF;
END;
$test$;

CREATE FUNCTION public.p02_g2_test_page_v1() RETURNS jsonb
LANGUAGE sql VOLATILE SET search_path='' AS $$
    SELECT investment_os_internal.br_control_finalize_etfiq_page_v1(execution_id)
    FROM investment_os_internal.br_control_execution_v1 WHERE request_id=101
$$;
CREATE FUNCTION public.p02_g2_test_failure_v1() RETURNS jsonb
LANGUAGE sql VOLATILE SET search_path='' AS $$
    SELECT investment_os_internal.br_control_finalize_etfiq_transport_failure_v1(execution_id)
    FROM investment_os_internal.br_control_execution_v1 WHERE request_id=102
$$;
CREATE FUNCTION public.p02_g2_test_batch_v1() RETURNS jsonb
LANGUAGE sql VOLATILE SET search_path='' AS $$
    SELECT investment_os_internal.br_control_finalize_etfiq_batch_v1(run_key)
    FROM radar_runtime.etfiq_fetch_log
$$;
CREATE FUNCTION public.p02_g2_test_counts_v1() RETURNS boolean
LANGUAGE sql STABLE SET search_path='' AS $$
    SELECT (SELECT count(*) FROM public.market_observations)=3
        AND (SELECT count(*) FROM public.decision_radar_ingestion_receipts)=4
        AND (SELECT count(*) FROM public.decision_radar_ingestion_receipts WHERE status='FAILED')=1
        AND (SELECT count(*) FROM public.decision_radar_occurrence_attempts)=1
        AND EXISTS(SELECT 1 FROM public.decision_radar_occurrence_attempts a
            JOIN public.decision_radar_ingestion_receipts r USING(receipt_id,run_key)
            WHERE r.status='FAILED' AND a.binding_kind='BOUND_SOURCE_FAILURE'
                AND a.archive_run_key IS NULL)
        AND (SELECT count(*) FROM public.decision_radar_occurrence_queue_v1(clock_timestamp())
            WHERE status='RESOLVED')=3
        AND (SELECT count(*) FROM investment_os_internal.br_bronze_capture_v1)=1
        AND (SELECT count(*) FROM investment_os_internal.br_bronze_retrieval_event_v1)=1
        AND EXISTS(SELECT 1 FROM investment_os_internal.br_bronze_retrieval_event_v1 e
            JOIN net._http_response h ON h.id=e.control_request_id
            WHERE h.id=101 AND e.response_sha256=encode(sha256(convert_to(h.content,'UTF8')),'hex'))
        AND (SELECT count(*) FROM investment_os_internal.br_control_execution_v1
            WHERE state='SUCCEEDED' AND request_id=101)=1
        AND (SELECT count(*) FROM investment_os_internal.br_control_execution_v1
            WHERE state='FAILED' AND request_id=102 AND result_ref IS NULL)=1
        AND EXISTS(SELECT 1 FROM radar_runtime.etfiq_fetch_log
            WHERE status='PARTIAL' AND receipt_finalized_at=finished_at
                AND jsonb_array_length(page_results->'dispositions')=4)
        AND NOT EXISTS(SELECT 1 FROM public.decision_radar_global_runs)
        AND NOT EXISTS(SELECT 1 FROM public.market_observations
            GROUP BY indicator_code,observation_date,source_provider,revision_number HAVING count(*)>1)
$$;
