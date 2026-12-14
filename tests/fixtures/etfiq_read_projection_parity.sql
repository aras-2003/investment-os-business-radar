-- Exact audit/monitor projections over admitted validators and synthetic relation inputs.
DO $test$
DECLARE
    t timestamptz:=date_trunc('minute',clock_timestamp())-interval '2 minutes';
    k text:='AUTO-ETFIQ-'||to_char(t AT TIME ZONE 'Europe/Warsaw','YYYYMMDD-HH24MI');
    e uuid;
    c uuid;
    r uuid:=gen_random_uuid();
    stamp timestamptz;
    proof jsonb;
    expected jsonb;
    code text:='DR_EQ_VOO_TR1W';
    provider text:='ETFIQ computed metrics';
    u text:='https://etfiq.com/markets/';
BEGIN
    INSERT INTO radar_runtime.etfiq_fetch_log(run_key,mode,status,slot_at,dispatched_at,
        requests,due_ids,original_due_ids)
    VALUES(k,'DUE','REQUESTED',t,t,jsonb_build_array(jsonb_build_object(
        'kind','VOO','url',u,'request_id',993301)),ARRAY[21],ARRAY[21]);
    INSERT INTO public.decision_radar_source_occurrences
    VALUES(21,code,'2024-01-12','ETFIQ_COMPUTED',provider,ARRAY['2024-01-12'::date],
        'ETFIQ 2024-01-12','GLOBAL',t-interval '1 day',t-interval '1 day',t-interval '1 day');
    INSERT INTO investment_os_internal.br_control_execution_v1(process_id,slot_at,request_id,requested_at,
        expires_at,transport_kind,response_role,etfiq_dispatch_key,etfiq_scope)
    VALUES('B.ETFIQ.VOO.001',t,993301,t,t+interval '10 minutes','DIRECT_ETFIQ_PAGE','PAGE',k,
        '[{"occurrence_id":21,"indicator_code":"DR_EQ_VOO_TR1W","source_date":"2024-01-12"}]')
    RETURNING execution_id INTO e;
    proof:=investment_os_internal.br_etfiq_monitor_evidence_v1(k,t);
    IF proof->>'status' IS DISTINCT FROM 'PENDING' OR proof->'receipt_ids' IS DISTINCT FROM '[]'::jsonb
    THEN RAISE EXCEPTION 'MONITOR_PENDING'; END IF;
    IF investment_os_internal.br_etfiq_monitor_evidence_v1(k,t-interval '1 microsecond')->>'status'
        IS DISTINCT FROM 'EVIDENCE_GAP' THEN RAISE EXCEPTION 'MONITOR_PRE_DISPATCH'; END IF;
    INSERT INTO investment_os_internal.br_bronze_capture_v1
        (source_profile,source_url,retrieved_at,media_type,parser_version,body)
    VALUES('ETFIQ_COMPUTED_PAGE_V1',u,t,'application/vnd.br.etfiq-computed+json','1.0.0',
        convert_to('{"synthetic":"p07-read-projection"}','UTF8')) RETURNING capture_id INTO c;
    INSERT INTO investment_os_internal.br_bronze_retrieval_event_v1
        (execution_id,control_request_id,capture_id,response_sha256,response_hash_basis,retrieved_at)
    VALUES(e,993301,c,repeat('b',64),'DECODED_HTTP_TEXT_UTF8',t);
    INSERT INTO public.decision_radar_ingestion_receipts
        (receipt_id,run_key,source_url,status,recorded_at,notes,indicator_code,source_provider)
    VALUES(r,'AUTO-ETFIQ-PAGE-'||e,u,'SAVED_VERIFIED',clock_timestamp(),
        jsonb_build_object('target_occurrence_ids',jsonb_build_array(21),
            'release_reference','ETFIQ 2024-01-12','provenance_kind','AUTOMATED_WORKER_BOUND',
            'worker_evidence',jsonb_build_object('contract','worker_receipt_provenance_v2',
                'worker','ETFIQ_PAGE','source_group','ETFIQ_COMPUTED','run_key','AUTO-ETFIQ-PAGE-'||e,
                'request_id',993301,'execution_id',e,'binding','SHARED_EXECUTION_AND_COMPUTED_RETRIEVAL_EVENT',
                'capture_id',c,'response_sha256',repeat('b',64),'registered_scope_ids',jsonb_build_array(21),
                'dispatch_scope_ids',jsonb_build_array(21))),code,provider);
    INSERT INTO radar_runtime.etfiq_settlement_queue_fixture VALUES(21,'RESOLVED',t,r);
    UPDATE investment_os_internal.br_control_execution_v1 SET state='SUCCEEDED',result_ref=c,
        finished_at=clock_timestamp() WHERE execution_id=e;
    stamp:=clock_timestamp();
    proof:=investment_os_internal.br_etfiq_monitor_evidence_v1(k,stamp);
    IF proof->>'status' IS DISTINCT FROM 'PENDING'
        OR proof->'receipt_ids' IS DISTINCT FROM jsonb_build_array(r)
    THEN RAISE EXCEPTION 'MONITOR_PENDING_BOUND_RECEIPT %',proof; END IF;
    IF investment_os_internal.br_etfiq_monitor_evidence_v1(k,t)->>'status'
        IS DISTINCT FROM 'EVIDENCE_GAP' THEN RAISE EXCEPTION 'MONITOR_FUTURE_TERMINAL'; END IF;
    UPDATE radar_runtime.etfiq_fetch_log SET status='VERIFIED',finished_at=stamp,receipt_finalized_at=stamp,
        page_results='{"contract":"P07_BATCH_DISPOSITION_V1","dispositions":[
            {"occurrence_id":21,"disposition":"SAVED_VERIFIED"}]}' WHERE run_key=k;
    proof:=investment_os_internal.br_etfiq_batch_audit_v1(k,stamp);
    IF proof->>'status' IS DISTINCT FROM 'OBSERVED_INTERNAL_EVIDENCE'
        OR proof->>'batch_status' IS DISTINCT FROM 'VERIFIED'
        OR proof->>'data_date' IS DISTINCT FROM '2024-01-12'
        OR proof->>'saved' IS DISTINCT FROM '1'
        OR proof->>'valid_bindings' IS DISTINCT FROM '1'
        OR proof->'receipt_ids' IS DISTINCT FROM jsonb_build_array(r)
    THEN RAISE EXCEPTION 'MONITOR_VERIFIED %',proof; END IF;
    expected:=proof;
    IF investment_os_internal.br_etfiq_monitor_evidence_v1(k,stamp) IS DISTINCT FROM expected
    THEN RAISE EXCEPTION 'MONITOR_REPLAY'; END IF;
    UPDATE radar_runtime.etfiq_fetch_log SET page_results=jsonb_set(page_results,
        '{dispositions,0,occurrence_id}','99') WHERE run_key=k;
    proof:=investment_os_internal.br_etfiq_monitor_evidence_v1(k,stamp);
    IF proof->>'status' IS DISTINCT FROM 'EVIDENCE_GAP' OR proof->'receipt_ids' IS DISTINCT FROM '[]'::jsonb
    THEN RAISE EXCEPTION 'MONITOR_CORRUPT_DISPOSITION'; END IF;
    UPDATE radar_runtime.etfiq_fetch_log SET page_results=jsonb_set(page_results,
        '{dispositions,0,occurrence_id}','21') WHERE run_key=k;
    UPDATE public.decision_radar_ingestion_receipts SET notes=jsonb_set(notes,
        '{worker_evidence,response_sha256}',to_jsonb(repeat('c',64))) WHERE receipt_id=r;
    IF investment_os_internal.br_etfiq_monitor_evidence_v1(k,stamp)->>'status'
        IS DISTINCT FROM 'EVIDENCE_GAP' THEN RAISE EXCEPTION 'MONITOR_FORGED_RECEIPT'; END IF;
    IF investment_os_internal.br_etfiq_monitor_evidence_v1(k,NULL)->>'status' IS DISTINCT FROM 'EVIDENCE_GAP'
        OR investment_os_internal.br_etfiq_monitor_evidence_v1(k,'infinity')->>'status'
            IS DISTINCT FROM 'EVIDENCE_GAP'
        OR investment_os_internal.br_etfiq_monitor_evidence_v1('missing',stamp)->>'status'
            IS DISTINCT FROM 'EVIDENCE_GAP'
    THEN RAISE EXCEPTION 'MONITOR_INVALID_INPUT'; END IF;
    IF has_function_privilege('service_role',
        'investment_os_internal.br_etfiq_batch_audit_v1(text,timestamptz)','EXECUTE')
        OR has_function_privilege('anon',
        'investment_os_internal.br_etfiq_monitor_evidence_v1(text,timestamptz)','EXECUTE')
        OR has_function_privilege('authenticated',
        'investment_os_internal.br_etfiq_monitor_evidence_v1(text,timestamptz)','EXECUTE')
    THEN RAISE EXCEPTION 'MONITOR_ACL'; END IF;
    DELETE FROM public.decision_radar_ingestion_receipts WHERE receipt_id=r;
    DELETE FROM investment_os_internal.br_bronze_retrieval_event_v1 WHERE execution_id=e;
    DELETE FROM investment_os_internal.br_control_execution_v1 WHERE execution_id=e;
    DELETE FROM investment_os_internal.br_bronze_capture_v1 WHERE capture_id=c;
    DELETE FROM radar_runtime.etfiq_fetch_log WHERE run_key=k;
    DELETE FROM radar_runtime.etfiq_settlement_queue_fixture WHERE occurrence_id=21;
    DELETE FROM public.decision_radar_source_occurrences WHERE occurrence_id=21;
END;
$test$;
