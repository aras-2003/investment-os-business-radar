-- Exact read-only scope and transport identity; synthetic transport rows only.
DO $test$
DECLARE
    t timestamptz:=date_trunc('minute',clock_timestamp())-interval '2 minutes';
    k text:='AUTO-ETFIQ-'||to_char(t AT TIME ZONE 'Europe/Warsaw','YYYYMMDD-HH24MI');
    spy uuid;
    voo uuid;
    c uuid;
    a uuid:=gen_random_uuid();
    b uuid:=gen_random_uuid();
    stamp timestamptz;
    request_set jsonb:='[{"kind":"VOO","url":"https://etfiq.com/markets/","request_id":993101},
        {"kind":"SPY","url":"https://etfiq.com/funds/spy/technical/","request_id":993102}]';
    sig text:='investment_os_internal.br_etfiq_page_transport_proof_v1(uuid,timestamptz)';
BEGIN
    INSERT INTO radar_runtime.etfiq_fetch_log VALUES(k,'DUE','REQUESTED',t,t,request_set,ARRAY[11,12],ARRAY[11,12]);
    INSERT INTO investment_os_internal.br_control_execution_v1(process_id,slot_at,request_id,requested_at,
        expires_at,transport_kind,response_role,etfiq_dispatch_key,etfiq_scope)
    VALUES('B.ETFIQ.VOO.001',t,993101,t,t+interval '10 minutes','DIRECT_ETFIQ_PAGE','PAGE',k,
        '[{"occurrence_id":11,"indicator_code":"DR_EQ_VOO_TR1W","source_date":"2024-01-12"}]')
    RETURNING execution_id INTO voo;
    INSERT INTO investment_os_internal.br_control_execution_v1(process_id,slot_at,request_id,requested_at,
        expires_at,transport_kind,response_role,etfiq_dispatch_key,etfiq_scope)
    VALUES('B.ETFIQ.SPY.001',t,993102,t,t+interval '10 minutes','DIRECT_ETFIQ_PAGE','PAGE',k,
        '[{"occurrence_id":12,"indicator_code":"DR_EQ_SPY_MA200_DISTANCE","source_date":"2024-01-12"}]')
    RETURNING execution_id INTO spy;
    IF investment_os_internal.br_etfiq_batch_scope_v1(k) IS DISTINCT FROM
        '{"pages":2,"pending":2,"failed":0,"original_ids":[11,12]}'::jsonb
    THEN RAISE EXCEPTION 'SCOPE_PENDING'; END IF;
    BEGIN
        UPDATE radar_runtime.etfiq_fetch_log SET original_due_ids=ARRAY[11,11],due_ids=ARRAY[11,11] WHERE run_key=k;
        PERFORM investment_os_internal.br_etfiq_batch_scope_v1(k);
        RAISE EXCEPTION 'SCOPE_DUPLICATE_ACCEPTED';
    EXCEPTION WHEN raise_exception THEN
        IF SQLERRM<>'ETFIQ_BATCH_SCOPE' THEN RAISE; END IF;
    END;
    BEGIN
        UPDATE radar_runtime.etfiq_fetch_log SET requests=jsonb_set(requests,'{0,url}','"https://wrong.invalid"')
        WHERE run_key=k;
        PERFORM investment_os_internal.br_etfiq_batch_scope_v1(k);
        RAISE EXCEPTION 'SCOPE_WRONG_REQUEST_ACCEPTED';
    EXCEPTION WHEN raise_exception THEN
        IF SQLERRM<>'ETFIQ_BATCH_SCOPE' THEN RAISE; END IF;
    END;
    INSERT INTO investment_os_internal.br_bronze_capture_v1
        (source_profile,source_url,retrieved_at,media_type,parser_version,body)
    VALUES('ETFIQ_COMPUTED_PAGE_V1','https://etfiq.com/markets/',t,
        'application/vnd.br.etfiq-computed+json','1.0.0',convert_to('{"synthetic":"p07-read-proof"}','UTF8'))
    RETURNING capture_id INTO c;
    INSERT INTO investment_os_internal.br_bronze_retrieval_event_v1
        (execution_id,control_request_id,capture_id,response_sha256,response_hash_basis,retrieved_at)
    VALUES(voo,993101,c,repeat('b',64),'DECODED_HTTP_TEXT_UTF8',t);
    INSERT INTO public.decision_radar_ingestion_receipts VALUES(a,'AUTO-ETFIQ-PAGE-'||voo,
        'https://etfiq.com/markets/','SAVED_VERIFIED',clock_timestamp(),
        jsonb_build_object('worker_evidence',jsonb_build_object('request_id',993101,'execution_id',voo,
            'binding','SHARED_EXECUTION_AND_COMPUTED_RETRIEVAL_EVENT',
            'capture_id',c,'response_sha256',repeat('b',64))));
    UPDATE investment_os_internal.br_control_execution_v1 SET state='SUCCEEDED',result_ref=c,
        finished_at=clock_timestamp() WHERE execution_id=voo;
    UPDATE investment_os_internal.br_control_execution_v1 SET state='FAILED',reason='RESPONSE_INVALID',
        finished_at=clock_timestamp() WHERE execution_id=spy;
    INSERT INTO public.decision_radar_ingestion_receipts VALUES(b,'AUTO-ETFIQ-PAGE-'||spy,
        'https://etfiq.com/funds/spy/technical/','FAILED',clock_timestamp(),
        jsonb_build_object('reason','SOURCE_UNAVAILABLE','worker_evidence',jsonb_build_object(
            'request_id',993102,'execution_id',spy,'binding','SHARED_EXECUTION_TERMINAL_FAILURE',
            'terminal_reason','RESPONSE_INVALID')));
    stamp:=clock_timestamp();
    IF investment_os_internal.br_etfiq_batch_scope_v1(k) IS DISTINCT FROM
        '{"pages":2,"pending":0,"failed":1,"original_ids":[11,12]}'::jsonb
        OR investment_os_internal.br_etfiq_page_transport_proof_v1(a,stamp) IS DISTINCT FROM true
        OR investment_os_internal.br_etfiq_page_transport_proof_v1(b,stamp) IS DISTINCT FROM true
        OR investment_os_internal.br_etfiq_page_transport_proof_v1(a,t) IS DISTINCT FROM false
        OR investment_os_internal.br_etfiq_page_transport_proof_v1(b,NULL) IS DISTINCT FROM false
        OR investment_os_internal.br_etfiq_page_transport_proof_v1(a,'infinity') IS DISTINCT FROM false
    THEN RAISE EXCEPTION 'TRANSPORT_READ_PROOF'; END IF;
    UPDATE public.decision_radar_ingestion_receipts SET notes=jsonb_set(notes,'{worker_evidence,response_sha256}',
        to_jsonb(repeat('c',64))) WHERE receipt_id=a;
    UPDATE public.decision_radar_ingestion_receipts SET notes=jsonb_set(notes,'{worker_evidence,capture_id}',
        to_jsonb(c::text)) WHERE receipt_id=b;
    IF investment_os_internal.br_etfiq_page_transport_proof_v1(a,stamp) IS DISTINCT FROM false
        OR investment_os_internal.br_etfiq_page_transport_proof_v1(b,stamp) IS DISTINCT FROM false
        OR has_function_privilege('anon',sig,'EXECUTE')
        OR has_function_privilege('authenticated',sig,'EXECUTE')
        OR has_function_privilege('service_role',sig,'EXECUTE')
    THEN RAISE EXCEPTION 'TRANSPORT_FORGERY_OR_ACL'; END IF;
    DELETE FROM public.decision_radar_ingestion_receipts WHERE receipt_id IN(a,b);
    DELETE FROM investment_os_internal.br_bronze_retrieval_event_v1 WHERE execution_id=voo;
    DELETE FROM investment_os_internal.br_control_execution_v1 WHERE execution_id IN(spy,voo);
    DELETE FROM investment_os_internal.br_bronze_capture_v1 WHERE capture_id=c;
    DELETE FROM radar_runtime.etfiq_fetch_log WHERE run_key=k;
END;
$test$;
