-- Synthetic failed SPY transport with two eligible vintages and one waiting target.
DO $test$
DECLARE
    t timestamptz:=date_trunc('minute',clock_timestamp())-interval '2 minutes';
    k text:='AUTO-ETFIQ-'||to_char(t AT TIME ZONE 'Europe/Warsaw','YYYYMMDD-HH24MI');
    e uuid;
    r uuid:=gen_random_uuid();
    stamp timestamptz;
    result jsonb;
    provider text:='ETFIQ computed metrics';
    u text:='https://etfiq.com/funds/spy/technical/';
    code text:='DR_EQ_SPY_MA200_DISTANCE';
    req jsonb:='[{"kind":"SPY","url":"https://etfiq.com/funds/spy/technical/","request_id":993202}]';
BEGIN
    INSERT INTO radar_runtime.etfiq_fetch_log VALUES(k,'DUE','REQUESTED',t,t,req,ARRAY[12,13,14],ARRAY[12,13,14]);
    INSERT INTO public.market_indicators VALUES(code,true);
    INSERT INTO public.market_source_candidates VALUES(code,provider,'APPROVED',0,u);
    INSERT INTO public.decision_radar_source_occurrences
    SELECT id,code,d,'ETFIQ_COMPUTED',provider,ARRAY[d],'ETFIQ '||d::text,'GLOBAL',
        t-interval '1 day',t-interval '1 day',t-interval '1 day'
    FROM (VALUES(12,'2024-01-11'::date),(13,'2024-01-12'::date),(14,'2024-01-10'::date)) x(id,d);
    INSERT INTO radar_runtime.etfiq_settlement_queue_fixture VALUES
        (12,'DUE',t,NULL),(13,'DUE',t,NULL),(14,'RETRY_WAIT',t,NULL);
    INSERT INTO investment_os_internal.br_control_execution_v1(process_id,slot_at,request_id,requested_at,
        expires_at,transport_kind,response_role,etfiq_dispatch_key,etfiq_scope)
    VALUES('B.ETFIQ.SPY.001',t,993202,t,t+interval '10 minutes','DIRECT_ETFIQ_PAGE','PAGE',k,
        '[{"occurrence_id":12,"indicator_code":"DR_EQ_SPY_MA200_DISTANCE","source_date":"2024-01-11"},
          {"occurrence_id":13,"indicator_code":"DR_EQ_SPY_MA200_DISTANCE","source_date":"2024-01-12"},
          {"occurrence_id":14,"indicator_code":"DR_EQ_SPY_MA200_DISTANCE","source_date":"2024-01-10"}]')
    RETURNING execution_id INTO e;
    UPDATE investment_os_internal.br_control_execution_v1 SET state='FAILED',reason='RESPONSE_INVALID',
        finished_at=clock_timestamp() WHERE execution_id=e;
    stamp:=clock_timestamp();
    result:=investment_os_internal.br_etfiq_failure_scope_v1(e,stamp);
    IF jsonb_array_length(result)<>3
        OR result#>>'{0,disposition}'<>'DEFERRED_OTHER_VINTAGE'
        OR result#>>'{1,disposition}'<>'SELECTED_FAILURE'
        OR result#>>'{1,reason}'<>'SOURCE_UNAVAILABLE'
        OR result#>>'{2,disposition}'<>'NOT_CURRENTLY_DUE'
    THEN RAISE EXCEPTION 'P07_SCOPE_SELECTION %',result; END IF;
    UPDATE public.market_source_candidates SET automation_status='REVOKED' WHERE indicator_code=code;
    IF EXISTS(SELECT 1 FROM jsonb_array_elements(investment_os_internal.br_etfiq_failure_scope_v1(e,stamp)) j
        WHERE j->>'disposition'<>'AUTHORIZATION_UNAVAILABLE')
    THEN RAISE EXCEPTION 'P07_SCOPE_REVOKED'; END IF;
    UPDATE public.market_source_candidates SET automation_status='APPROVED' WHERE indicator_code=code;
    INSERT INTO public.decision_radar_ingestion_receipts VALUES(r,'AUTO-ETFIQ-PAGE-'||e,u,
        'FAILED',clock_timestamp(),jsonb_build_object('target_occurrence_ids',jsonb_build_array(13),
            'release_reference','ETFIQ 2024-01-12','provenance_kind','AUTOMATED_WORKER_BOUND',
            'reason','SOURCE_UNAVAILABLE','worker_evidence',jsonb_build_object(
            'contract','worker_receipt_provenance_v2','worker','ETFIQ_PAGE','source_group','ETFIQ_COMPUTED',
            'run_key','AUTO-ETFIQ-PAGE-'||e,'request_id',993202,'execution_id',e,
            'binding','SHARED_EXECUTION_TERMINAL_FAILURE','terminal_reason','RESPONSE_INVALID',
            'registered_scope_ids',jsonb_build_array(13),'dispatch_scope_ids',jsonb_build_array(12,13,14))),
        code,provider);
    stamp:=clock_timestamp();
    result:=investment_os_internal.br_etfiq_batch_receipts_v1(k,stamp);
    IF jsonb_array_length(result)<>1 OR result#>>'{0,receipt_id}'<>r::text
        OR result#>>'{0,occurrence_id}'<>'13' OR result#>>'{0,status}'<>'FAILED'
    THEN RAISE EXCEPTION 'P07_RECEIPT_SET %',result; END IF;
    BEGIN
        UPDATE public.decision_radar_ingestion_receipts SET notes=jsonb_set(notes,
            '{worker_evidence,dispatch_scope_ids}','[13]') WHERE receipt_id=r;
        PERFORM investment_os_internal.br_etfiq_batch_receipts_v1(k,stamp);
        RAISE EXCEPTION 'P07_FORGED_SCOPE_ACCEPTED';
    EXCEPTION WHEN raise_exception THEN
        IF SQLERRM<>'ETFIQ_BATCH_RECEIPT_IDENTITY' THEN RAISE; END IF;
    END;
    BEGIN
        PERFORM investment_os_internal.br_etfiq_batch_receipts_v1(k,t);
        RAISE EXCEPTION 'P07_PRETERMINAL_ACCEPTED';
    EXCEPTION WHEN raise_exception THEN
        IF SQLERRM<>'ETFIQ_BATCH_RECEIPT_IDENTITY' THEN RAISE; END IF;
    END;
    BEGIN
        PERFORM investment_os_internal.br_etfiq_failure_scope_v1(e,'infinity');
        RAISE EXCEPTION 'P07_INFINITE_CUTOFF_ACCEPTED';
    EXCEPTION WHEN raise_exception THEN
        IF SQLERRM<>'ETFIQ_FAILURE_CUTOFF' THEN RAISE; END IF;
    END;
    IF has_function_privilege('service_role',
        'investment_os_internal.br_etfiq_failure_scope_v1(uuid,timestamptz)','EXECUTE')
        OR has_function_privilege('service_role',
        'investment_os_internal.br_etfiq_batch_receipts_v1(text,timestamptz)','EXECUTE')
    THEN RAISE EXCEPTION 'P07_SETTLEMENT_ACL'; END IF;
    DELETE FROM public.decision_radar_ingestion_receipts WHERE receipt_id=r;
    DELETE FROM investment_os_internal.br_control_execution_v1 WHERE execution_id=e;
    DELETE FROM radar_runtime.etfiq_fetch_log WHERE run_key=k;
    DELETE FROM radar_runtime.etfiq_settlement_queue_fixture;
    DELETE FROM public.decision_radar_source_occurrences;
    DELETE FROM public.market_source_candidates;
    DELETE FROM public.market_indicators;
END;
$test$;
