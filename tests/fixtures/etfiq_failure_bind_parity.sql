-- Exact failure binder and admitted scope/proof, synthetic queue and receipt relations only.
CREATE TRIGGER etfiq_failure_bind_fixture BEFORE INSERT ON public.decision_radar_ingestion_receipts
FOR EACH ROW EXECUTE FUNCTION investment_os_internal.br_etfiq_bind_transport_failure_v1();
DO $test$
DECLARE
    t timestamptz:=date_trunc('minute',clock_timestamp())-interval '2 minutes';
    k text:='AUTO-ETFIQ-'||to_char(t AT TIME ZONE 'Europe/Warsaw','YYYYMMDD-HH24MI');
    e uuid;
    rid uuid:=gen_random_uuid();
    code text:='DR_EQ_SPY_MA200_DISTANCE';
    provider text:='ETFIQ computed metrics';
    u text:='https://etfiq.com/funds/spy/technical/';
    n jsonb;
    scenario int;
BEGIN
    INSERT INTO radar_runtime.etfiq_fetch_log(run_key,mode,status,slot_at,dispatched_at,
        requests,due_ids,original_due_ids)
    VALUES(k,'DUE','REQUESTED',t,t,jsonb_build_array(jsonb_build_object(
        'kind','SPY','url',u,'request_id',993203)),ARRAY[31,32,33],ARRAY[31,32,33]);
    INSERT INTO public.market_indicators VALUES(code,true);
    INSERT INTO public.market_source_candidates VALUES(code,provider,'APPROVED',0,u);
    INSERT INTO public.decision_radar_source_occurrences
    SELECT id,code,d,'ETFIQ_COMPUTED',provider,ARRAY[d],'ETFIQ '||d::text,'GLOBAL',
        t-interval '1 day',t-interval '1 day',t-interval '1 day'
    FROM (VALUES(31,'2024-01-11'::date),(32,'2024-01-12'::date),(33,'2024-01-10'::date)) x(id,d);
    INSERT INTO radar_runtime.etfiq_settlement_queue_fixture VALUES
        (31,'DUE',t,NULL),(32,'DUE',t,NULL),(33,'RETRY_WAIT',t,NULL);
    INSERT INTO investment_os_internal.br_control_execution_v1(process_id,slot_at,request_id,requested_at,
        expires_at,transport_kind,response_role,etfiq_dispatch_key,etfiq_scope)
    VALUES('B.ETFIQ.SPY.001',t,993203,t,t+interval '10 minutes','DIRECT_ETFIQ_PAGE','PAGE',k,
        '[{"occurrence_id":31,"indicator_code":"DR_EQ_SPY_MA200_DISTANCE","source_date":"2024-01-11"},
          {"occurrence_id":32,"indicator_code":"DR_EQ_SPY_MA200_DISTANCE","source_date":"2024-01-12"},
          {"occurrence_id":33,"indicator_code":"DR_EQ_SPY_MA200_DISTANCE","source_date":"2024-01-10"}]')
    RETURNING execution_id INTO e;
    UPDATE investment_os_internal.br_control_execution_v1 SET state='FAILED',reason='RESPONSE_INVALID',
        finished_at=clock_timestamp() WHERE execution_id=e;
    FOR scenario IN 1..8 LOOP
        BEGIN
            INSERT INTO public.decision_radar_ingestion_receipts
                (receipt_id,run_key,source_url,status,recorded_at,notes,indicator_code,source_provider,
                    observation_ids,scoped_fact_ids)
            VALUES(gen_random_uuid(),'AUTO-ETFIQ-PAGE-'||e,CASE WHEN scenario=1 THEN u||'wrong' ELSE u END,
                CASE WHEN scenario=2 THEN 'SAVED_VERIFIED' ELSE 'FAILED' END,t,
                CASE WHEN scenario=3 THEN '{"transport_failure_target":32,"forged":true}'::jsonb
                    WHEN scenario=4 THEN '{"transport_failure_target":31}'::jsonb
                    WHEN scenario=5 THEN '{"transport_failure_target":33}'::jsonb
                    ELSE '{"transport_failure_target":32}'::jsonb END,
                CASE WHEN scenario=6 THEN code||'_WRONG' ELSE code END,
                CASE WHEN scenario=7 THEN NULL ELSE provider END,
                CASE WHEN scenario=8 THEN ARRAY[1::bigint] ELSE '{}'::bigint[] END,'{}');
            RAISE EXCEPTION 'P07_BIND_INVALID_ACCEPTED_%',scenario;
        EXCEPTION WHEN raise_exception OR no_data_found THEN
            IF SQLERRM NOT IN ('ETFIQ_TRANSPORT_FAILURE_RECEIPT','ETFIQ_TRANSPORT_FAILURE_NOTES',
                'ETFIQ_TRANSPORT_FAILURE_SCOPE','query returned no rows') THEN RAISE; END IF;
        END;
    END LOOP;
    UPDATE public.market_source_candidates SET automation_status='REVOKED' WHERE indicator_code=code;
    BEGIN
        INSERT INTO public.decision_radar_ingestion_receipts
            (receipt_id,run_key,source_url,status,recorded_at,notes,indicator_code,source_provider)
        VALUES(rid,'AUTO-ETFIQ-PAGE-'||e,u,'FAILED',t,'{"transport_failure_target":32}',code,provider);
        RAISE EXCEPTION 'P07_BIND_REVOKED_ACCEPTED';
    EXCEPTION WHEN no_data_found THEN NULL;
    END;
    UPDATE public.market_source_candidates SET automation_status='APPROVED' WHERE indicator_code=code;
    INSERT INTO public.decision_radar_ingestion_receipts
        (receipt_id,run_key,source_url,status,recorded_at,notes,indicator_code,source_provider)
    VALUES(rid,'AUTO-ETFIQ-PAGE-'||e,u,'FAILED',t,'{"transport_failure_target":32}',code,provider)
    RETURNING notes INTO n;
    IF n->>'reason' IS DISTINCT FROM 'SOURCE_UNAVAILABLE'
        OR n->>'release_reference' IS DISTINCT FROM 'ETFIQ 2024-01-12'
        OR n#>>'{worker_evidence,binding}' IS DISTINCT FROM 'SHARED_EXECUTION_TERMINAL_FAILURE'
        OR n#>'{worker_evidence,dispatch_scope_ids}' IS DISTINCT FROM '[31,32,33]'::jsonb
        OR n#>'{worker_evidence,registered_scope_ids}' IS DISTINCT FROM '[32]'::jsonb
        OR n->'worker_evidence' ?| ARRAY['capture_id','response_sha256']
        OR NOT investment_os_internal.br_etfiq_page_transport_proof_v1(rid,clock_timestamp())
        OR investment_os_internal.br_etfiq_page_transport_proof_v1(rid,t)
        OR (SELECT count(*) FROM public.decision_radar_ingestion_receipts WHERE run_key='AUTO-ETFIQ-PAGE-'||e)<>1
        OR EXISTS(SELECT 1 FROM investment_os_internal.br_bronze_retrieval_event_v1 WHERE execution_id=e)
    THEN RAISE EXCEPTION 'P07_BIND_PROOF'; END IF;
    IF has_function_privilege('service_role','investment_os_internal.br_etfiq_bind_transport_failure_v1()','EXECUTE')
        OR has_function_privilege('anon','investment_os_internal.br_etfiq_bind_transport_failure_v1()','EXECUTE')
        OR has_function_privilege('authenticated',
            'investment_os_internal.br_etfiq_bind_transport_failure_v1()','EXECUTE')
    THEN RAISE EXCEPTION 'P07_BIND_ACL'; END IF;
    DELETE FROM public.decision_radar_ingestion_receipts WHERE receipt_id=rid;
    DELETE FROM investment_os_internal.br_control_execution_v1 WHERE execution_id=e;
    DELETE FROM radar_runtime.etfiq_fetch_log WHERE run_key=k;
    DELETE FROM radar_runtime.etfiq_settlement_queue_fixture WHERE occurrence_id BETWEEN 31 AND 33;
    DELETE FROM public.decision_radar_source_occurrences WHERE occurrence_id BETWEEN 31 AND 33;
    DELETE FROM public.market_source_candidates WHERE indicator_code=code;
    DELETE FROM public.market_indicators WHERE indicator_code=code;
END;
$test$;
DROP TRIGGER etfiq_failure_bind_fixture ON public.decision_radar_ingestion_receipts;
