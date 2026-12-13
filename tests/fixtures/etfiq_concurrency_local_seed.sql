-- Local-only synthetic seed. Never apply to shared TEST/PROD.
CREATE TABLE public.etfiq_concurrency_input (
    execution_id uuid PRIMARY KEY,
    targets jsonb NOT NULL
);
-- Model the minimal queue read contract with committed receipt resolution.
-- This is NOT the actual legacy queue or Gold input predicate.
CREATE FUNCTION public.decision_radar_occurrence_queue_v1(p_as_of timestamptz)
RETURNS TABLE (
    occurrence_id bigint, indicator_code text, source_date date, source_group text,
    source_provider text, expected_dates date[], status text, next_check_at timestamptz
)
LANGUAGE sql STABLE SET search_path='' AS $$
    SELECT o.occurrence_id,o.indicator_code,o.source_date,o.source_group,o.source_provider,
        o.expected_dates,CASE WHEN EXISTS (
            SELECT 1 FROM public.decision_radar_ingestion_receipts r
            WHERE r.indicator_code=o.indicator_code AND r.source_provider=o.source_provider
                AND r.status IN ('SAVED_VERIFIED','NO_NEW_DATA') AND r.recorded_at<=p_as_of
                AND r.notes->'target_occurrence_ids' @> jsonb_build_array(o.occurrence_id)
        ) THEN 'RESOLVED' ELSE 'DUE' END,
        greatest(o.ready_after,o.first_slot)
    FROM public.decision_radar_source_occurrences o
    WHERE greatest(o.registered_at,o.ready_after,o.first_slot)<=p_as_of
$$;
CREATE FUNCTION public.decision_radar_global_input_valid_v1(p_id bigint,p_as_of timestamptz)
RETURNS boolean LANGUAGE sql STABLE SET search_path='' AS $$
    SELECT EXISTS (
        SELECT 1 FROM public.market_observations o
        JOIN public.decision_radar_ingestion_receipts r
            ON o.observation_id=ANY(r.observation_ids)
        WHERE o.observation_id=p_id AND o.quality_status='VERIFIED'
            AND o.retrieved_at<=p_as_of AND r.recorded_at<=p_as_of
            AND r.status='SAVED_VERIFIED'
            AND r.notes->>'provenance_kind'='AUTOMATED_WORKER_BOUND'
    )
$$;
CREATE TRIGGER actual_etfiq_receipt BEFORE INSERT ON public.decision_radar_ingestion_receipts
FOR EACH ROW EXECUTE FUNCTION investment_os_internal.br_etfiq_bind_page_receipt_v1();

DO $test$
DECLARE
    t timestamptz:=clock_timestamp()-interval '2 minutes';
    d date:=(t AT TIME ZONE 'America/New_York')::date-1;
    k text:='AUTO-ETFIQ-'||to_char(t AT TIME ZONE 'Europe/Warsaw','YYYYMMDD-HH24MI');
    u text:='https://etfiq.com/markets/';
    e uuid;
    c jsonb;
    rows jsonb;
    targets jsonb;
BEGIN
    INSERT INTO public.market_indicators
    SELECT 'DR_EQ_VOO_TR'||w,true,'PERCENT' FROM unnest(ARRAY['1W','1M','3M']) w;
    INSERT INTO public.market_source_candidates
    SELECT indicator_code,'ETFIQ computed metrics',u,'APPROVED',0 FROM public.market_indicators;
    INSERT INTO public.decision_radar_source_occurrences
    SELECT row_number() OVER(ORDER BY indicator_code),'ETFIQ_COMPUTED',indicator_code,'ETFIQ computed metrics',
        d,ARRAY[d],'ETFIQ '||d::text,'GLOBAL',t-interval '1 hour',t-interval '1 hour',t-interval '1 hour'
    FROM public.market_indicators;
    INSERT INTO radar_runtime.etfiq_fetch_log VALUES(k,'DUE','REQUESTED',t,t,
        jsonb_build_array(jsonb_build_object('kind','VOO','url',u,'request_id',101)),
        ARRAY[1,2,3]::bigint[],ARRAY[1,2,3]::bigint[]);
    INSERT INTO investment_os_internal.br_control_execution_v1(
        process_id,slot_at,request_id,requested_at,expires_at,
        transport_kind,response_role,etfiq_dispatch_key,etfiq_scope)
    SELECT 'B.ETFIQ.VOO.001',t,101,t,t+interval '10 minutes','DIRECT_ETFIQ_PAGE','PAGE',k,
        jsonb_agg(jsonb_build_object('occurrence_id',occurrence_id,
            'indicator_code',indicator_code,'source_date',source_date) ORDER BY occurrence_id)
    FROM public.decision_radar_source_occurrences RETURNING execution_id INTO e;
    SELECT jsonb_agg(jsonb_build_object('code','DR_EQ_VOO_TR'||w,'date',d,'value',2.5,'source_url',u,
        'release_reference','ETFIQ '||d::text,'capture_method','automated_etfiq_display_metric_v1',
        'window_start',d-days)) INTO rows FROM (VALUES('1W',7),('1M',30),('3M',90)) s(w,days);
    SELECT jsonb_agg(to_jsonb(q) ORDER BY q.occurrence_id) INTO targets
    FROM public.decision_radar_occurrence_queue_v1(clock_timestamp()) q;
    IF jsonb_array_length(targets)<>3 OR EXISTS (
        SELECT 1 FROM jsonb_array_elements(targets) j WHERE j->>'status'<>'DUE'
    ) THEN RAISE EXCEPTION 'ETFIQ_LOCAL_SEED_SCOPE'; END IF;
    c:=investment_os_internal.br_bronze_etfiq_store_computed_v1(
        investment_os_internal.br_bronze_etfiq_computed_capture_v1(u,repeat('a',64),rows),t);
    PERFORM investment_os_internal.br_bronze_record_retrieval_event_v1(
        e,101,(c->>'capture_id')::uuid,repeat('a',64),t);
    INSERT INTO public.etfiq_concurrency_input VALUES(e,targets);
END;
$test$;
