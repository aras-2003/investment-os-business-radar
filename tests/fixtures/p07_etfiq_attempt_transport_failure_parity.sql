-- Exact page-attempt atom; synthetic terminal receipts, actual page transport proof.
DO $test$
DECLARE
    t timestamptz:=date_trunc('minute',clock_timestamp())-interval '2 minutes';
    k text:='AUTO-ETFIQ-'||to_char(t AT TIME ZONE 'Europe/Warsaw','YYYYMMDD-HH24MI');
    s timestamptz:=public.decision_radar_warsaw_slot_v1(clock_timestamp(),'FLOOR');
    e uuid;
    rid uuid;
    rid2 uuid;
    duplicate_id uuid;
    code text:='DR_EQ_VOO_TR1W';
    provider text:='ETFIQ computed metrics';
    u text:='https://etfiq.com/markets/';
    result jsonb;
BEGIN
    INSERT INTO radar_runtime.etfiq_fetch_log(run_key,mode,status,slot_at,dispatched_at,
        requests,due_ids,original_due_ids)
    VALUES(k,'DUE','REQUESTED',t,t,jsonb_build_array(jsonb_build_object(
        'kind','VOO','url',u,'request_id',993204)),ARRAY[41,42],ARRAY[41,42]);
    INSERT INTO public.decision_radar_source_occurrences
    SELECT id,c,'2024-01-12','ETFIQ_COMPUTED',provider,ARRAY['2024-01-12'::date],
        'ETFIQ 2024-01-12','GLOBAL',t-interval '1 day',t-interval '1 day',t-interval '1 day'
    FROM (VALUES(41,code),(42,'DR_EQ_VOO_TR1M')) x(id,c);
    INSERT INTO radar_runtime.etfiq_settlement_queue_fixture VALUES
        (41,'DUE',s-interval '1 minute',NULL),(42,'DUE',s-interval '1 minute',NULL);
    INSERT INTO investment_os_internal.br_control_execution_v1(process_id,slot_at,request_id,requested_at,
        expires_at,transport_kind,response_role,etfiq_dispatch_key,etfiq_scope)
    VALUES('B.ETFIQ.VOO.001',t,993204,t,t+interval '10 minutes','DIRECT_ETFIQ_PAGE','PAGE',k,
        '[{"occurrence_id":41,"indicator_code":"DR_EQ_VOO_TR1W","source_date":"2024-01-12"},
          {"occurrence_id":42,"indicator_code":"DR_EQ_VOO_TR1M","source_date":"2024-01-12"}]')
    RETURNING execution_id INTO e;
    UPDATE investment_os_internal.br_control_execution_v1 SET state='FAILED',reason='RESPONSE_INVALID',
        finished_at=clock_timestamp() WHERE execution_id=e;
    rid:=gen_random_uuid(); rid2:=gen_random_uuid();
    INSERT INTO public.decision_radar_ingestion_receipts
        (receipt_id,run_key,source_url,status,recorded_at,notes,indicator_code,source_provider)
    SELECT id,'AUTO-ETFIQ-PAGE-'||e,u,'FAILED',clock_timestamp(),
        jsonb_build_object('target_occurrence_ids',jsonb_build_array(target),'matched_existing_ids','[]'::jsonb,
            'release_reference','ETFIQ 2024-01-12','provenance_kind','AUTOMATED_WORKER_BOUND',
            'reason','SOURCE_UNAVAILABLE','worker_evidence',jsonb_build_object(
            'contract','worker_receipt_provenance_v2','worker','ETFIQ_PAGE','source_group','ETFIQ_COMPUTED',
            'run_key','AUTO-ETFIQ-PAGE-'||e,'request_id',993204,'execution_id',e,
            'binding','SHARED_EXECUTION_TERMINAL_FAILURE','terminal_reason','RESPONSE_INVALID',
            'registered_scope_ids',jsonb_build_array(target),'dispatch_scope_ids',jsonb_build_array(41,42))),
        c,provider
    FROM (VALUES(rid,41,code),(rid2,42,'DR_EQ_VOO_TR1M')) x(id,target,c);
    result:=investment_os_internal.br_etfiq_record_page_failure_attempt_v1(rid);
    IF result->>'status' IS DISTINCT FROM 'RECORDED' OR (result->>'slot')::timestamptz IS DISTINCT FROM s
    THEN RAISE EXCEPTION 'P07_ATTEMPT_WRITE %',result; END IF;
    IF investment_os_internal.br_etfiq_record_page_failure_attempt_v1(rid)->>'status'
        IS DISTINCT FROM 'ALREADY_RECORDED'
    THEN RAISE EXCEPTION 'P07_ATTEMPT_REPLAY'; END IF;
    BEGIN
        UPDATE public.decision_radar_ingestion_receipts SET notes=jsonb_set(notes,
            '{worker_evidence,response_sha256}',to_jsonb(repeat('0',64))) WHERE receipt_id=rid;
        PERFORM investment_os_internal.br_etfiq_record_page_failure_attempt_v1(rid);
        RAISE EXCEPTION 'P07_ATTEMPT_FORGED_ACCEPTED';
    EXCEPTION WHEN raise_exception THEN
        IF SQLERRM<>'ETFIQ_ATTEMPT_BINDING' THEN RAISE; END IF;
    END;
    duplicate_id:=gen_random_uuid();
    INSERT INTO public.decision_radar_ingestion_receipts
        (receipt_id,run_key,source_url,status,recorded_at,notes,indicator_code,source_provider)
    SELECT duplicate_id,run_key,source_url,status,recorded_at,notes,indicator_code,source_provider
    FROM public.decision_radar_ingestion_receipts WHERE receipt_id=rid;
    BEGIN
        PERFORM investment_os_internal.br_etfiq_record_page_failure_attempt_v1(duplicate_id);
        RAISE EXCEPTION 'P07_ATTEMPT_CONFLICT_ACCEPTED';
    EXCEPTION WHEN raise_exception THEN
        IF SQLERRM<>'ETFIQ_ATTEMPT_SLOT_CONFLICT' THEN RAISE; END IF;
    END;
    INSERT INTO radar_runtime.manual_ohlcv_failure_attempts VALUES(42,s);
    BEGIN
        PERFORM investment_os_internal.br_etfiq_record_page_failure_attempt_v1(rid2);
        RAISE EXCEPTION 'P07_ATTEMPT_MANUAL_ACCEPTED';
    EXCEPTION WHEN raise_exception THEN
        IF SQLERRM<>'ETFIQ_ATTEMPT_NOT_DUE' THEN RAISE; END IF;
    END;
    DELETE FROM radar_runtime.manual_ohlcv_failure_attempts WHERE occurrence_id=42;
    UPDATE radar_runtime.etfiq_settlement_queue_fixture SET status='RETRY_WAIT' WHERE occurrence_id=42;
    BEGIN
        PERFORM investment_os_internal.br_etfiq_record_page_failure_attempt_v1(rid2);
        RAISE EXCEPTION 'P07_ATTEMPT_WAIT_ACCEPTED';
    EXCEPTION WHEN raise_exception THEN
        IF SQLERRM<>'ETFIQ_ATTEMPT_NOT_DUE' THEN RAISE; END IF;
    END;
    IF (SELECT count(*) FROM public.decision_radar_occurrence_attempts)<>1
        OR NOT EXISTS(SELECT 1 FROM public.decision_radar_occurrence_attempts
            WHERE occurrence_id=41 AND receipt_id=rid AND archive_run_key IS NULL
                AND binding_kind='BOUND_SOURCE_FAILURE')
        OR EXISTS(SELECT 1 FROM public.decision_radar_global_runs)
        OR EXISTS(SELECT 1 FROM investment_os_internal.br_bronze_retrieval_event_v1)
    THEN RAISE EXCEPTION 'P07_ATTEMPT_EFFECT'; END IF;
    IF has_function_privilege('service_role',
        'investment_os_internal.br_etfiq_record_page_failure_attempt_v1(uuid)','EXECUTE')
    THEN RAISE EXCEPTION 'P07_ATTEMPT_ACL'; END IF;
END;
$test$;
