-- Full three-occurrence dispatch and bound response; only mock transport in disposable CI.
DO $test$
DECLARE
    ts timestamptz:=statement_timestamp();
    rd date:=(ts AT TIME ZONE 'America/New_York')::date;
    pd date;
    cfg jsonb;
    result jsonb;
    eid uuid;
    rid bigint;
    ids bigint[];
    response text:=repeat('x',100);
BEGIN
    pd:=date_trunc('month',rd)::date-1;
    IF investment_os_internal.br_control_dispatch_bls_single_v1()->>'status'
        IS DISTINCT FROM 'BLOCKED_CONFIGURATION' THEN RAISE EXCEPTION 'BLS_NO_ROUTE'; END IF;
    cfg:=jsonb_build_object('process_id','B.BLS.CAPTURE.001','transport_kind','DIRECT_SINGLE',
        'approved',true,'enabled',true,'legacy_sha256',
        encode(sha256(convert_to(pg_get_functiondef('radar_runtime.macro_html_tick_v1()'::regprocedure),
            'UTF8')),'hex'));
    INSERT INTO vault.decrypted_secrets VALUES ('br_control_bls_current_route_v1',cfg::text);
    IF investment_os_internal.br_control_dispatch_bls_single_v1()->>'status'
        IS DISTINCT FROM 'NO_DUE_OCCURRENCE' THEN RAISE EXCEPTION 'BLS_NO_DUE'; END IF;
    INSERT INTO public.market_indicators(indicator_code,unit,source_series_code,is_enabled)
    VALUES ('DR_RAW_PAYROLL_LEVEL','THOUSAND_PERSONS','CES0000000001',true),
        ('DR_RAW_PAYROLL_CHANGE','THOUSAND_PERSONS','CES0000000001_CHANGE',true),
        ('DR_RAW_UNEMP_RATE','PERCENT','LNS14000000',true);
    INSERT INTO public.market_source_candidates(indicator_code,provider,automation_status,restriction_note)
    SELECT indicator_code,'BLS Employment Situation HTML','APPROVED','BLS_API_V1_AUTO_20261205'
    FROM public.market_indicators;
    INSERT INTO public.decision_radar_source_occurrences(source_group,source_date,indicator_code,
        source_provider,expected_dates,expected_release_reference,ready_after,first_slot,timing_basis,
        scope_kind,registered_at)
    SELECT 'BLS_EMP',rd,indicator_code,provider,ARRAY[pd],'SYNTHETIC BLS',ts-interval '2 minutes',
        ts-interval '1 minute','OFFICIAL_SCHEDULE','GLOBAL',ts-interval '3 minutes'
    FROM public.market_source_candidates;
    INSERT INTO public.bls_mock_due SELECT occurrence_id,'DUE',ts-interval '1 minute'
    FROM public.decision_radar_source_occurrences;
    SELECT array_agg(occurrence_id ORDER BY occurrence_id) INTO ids FROM public.bls_mock_due;
    UPDATE public.bls_mock_due SET status='RESOLVED' WHERE occurrence_id=ids[1];
    IF investment_os_internal.br_control_dispatch_bls_single_v1()->>'status'
        IS DISTINCT FROM 'BLOCKED_OCCURRENCE' THEN RAISE EXCEPTION 'BLS_INCOMPLETE'; END IF;
    UPDATE public.bls_mock_due SET status='DUE';
    UPDATE public.market_source_candidates SET automation_status='NEEDS_VALIDATION'
    WHERE indicator_code='DR_RAW_UNEMP_RATE';
    IF investment_os_internal.br_control_dispatch_bls_single_v1()->>'status'
        IS DISTINCT FROM 'BLOCKED_OCCURRENCE' THEN RAISE EXCEPTION 'BLS_UNAPPROVED'; END IF;
    UPDATE public.market_source_candidates SET automation_status='APPROVED';
    UPDATE vault.decrypted_secrets SET decrypted_secret=jsonb_set(cfg,'{legacy_sha256}','"wrong"')::text;
    IF investment_os_internal.br_control_dispatch_bls_single_v1()->>'status'
        IS DISTINCT FROM 'BLOCKED_LEGACY_ROUTE' THEN RAISE EXCEPTION 'BLS_LEGACY_HASH'; END IF;
    UPDATE vault.decrypted_secrets SET decrypted_secret=cfg::text;
    IF EXISTS (SELECT 1 FROM net.mock_queue) THEN RAISE EXCEPTION 'BLS_UNAUTHORIZED_HTTP'; END IF;
    BEGIN
        result:=investment_os_internal.br_control_dispatch_bls_single_v1();
        IF result->>'status' IS DISTINCT FROM 'REQUESTED' THEN RAISE EXCEPTION 'BLS_ENQUEUE'; END IF;
        RAISE EXCEPTION USING ERRCODE='Z9012',MESSAGE='EXPECTED_ROLLBACK';
    EXCEPTION WHEN SQLSTATE 'Z9012' THEN NULL;
    END;
    IF EXISTS (SELECT 1 FROM net.mock_queue) OR EXISTS (
        SELECT 1 FROM investment_os_internal.br_control_execution_v1
    ) THEN RAISE EXCEPTION 'BLS_ENQUEUE_ROLLBACK'; END IF;
    result:=investment_os_internal.br_control_dispatch_bls_single_v1();
    IF result->>'status' IS DISTINCT FROM 'REQUESTED' THEN RAISE EXCEPTION 'BLS_DISPATCH'; END IF;
    eid:=(result->>'execution_id')::uuid;
    SELECT request_id INTO STRICT rid FROM investment_os_internal.br_control_execution_v1
    WHERE execution_id=eid AND occurrence_ids=ids AND expected_period=pd AND expected_date=rd;
    IF (SELECT count(*) FROM net.mock_queue)<>1 OR NOT EXISTS (
        SELECT 1 FROM net.mock_queue WHERE id=rid
        AND url='https://api.bls.gov/publicAPI/v1/timeseries/data/'
        AND body=investment_os_internal.br_bronze_bls_request_body_v1(pd)
        AND params='{}'::jsonb AND headers='{"Content-Type":"application/json"}'::jsonb AND timeout_ms=15000
    ) OR investment_os_internal.br_control_dispatch_bls_single_v1()->>'status'
        IS DISTINCT FROM 'PENDING_OR_LEGACY_ACTIVE'
      OR investment_os_internal.br_control_read_bls_single_v1(eid)->>'status'
        IS DISTINCT FROM 'PENDING' THEN RAISE EXCEPTION 'BLS_BINDING_OR_PENDING'; END IF;
    INSERT INTO net._http_response VALUES(rid+1,200,'application/json',response,false,NULL,clock_timestamp());
    IF investment_os_internal.br_control_read_bls_single_v1(eid)->>'status'
        IS DISTINCT FROM 'PENDING' THEN RAISE EXCEPTION 'BLS_WRONG_RESPONSE'; END IF;
    INSERT INTO net._http_response VALUES(rid,200,'application/json',response,false,NULL,clock_timestamp());
    result:=investment_os_internal.br_control_read_bls_single_v1(eid);
    IF result->>'status' IS DISTINCT FROM 'READY' OR result->'occurrence_ids' IS DISTINCT FROM to_jsonb(ids)
       OR result->>'api_sha256' IS DISTINCT FROM encode(sha256(convert_to(response,'UTF8')),'hex')
       OR result ? 'body' THEN RAISE EXCEPTION 'BLS_READY'; END IF;
    UPDATE net._http_response SET timed_out=true WHERE id=rid;
    IF investment_os_internal.br_control_read_bls_single_v1(eid)->>'status'
        IS DISTINCT FROM 'RESPONSE_INVALID' THEN RAISE EXCEPTION 'BLS_TIMEOUT'; END IF;
    UPDATE net._http_response SET timed_out=false WHERE id=rid;
    UPDATE public.bls_mock_due SET status='RESOLVED' WHERE occurrence_id=ids[1];
    IF investment_os_internal.br_control_read_bls_single_v1(eid)->>'status'
        IS DISTINCT FROM 'OCCURRENCE_NOT_DUE' THEN RAISE EXCEPTION 'BLS_SCOPE_DRIFT'; END IF;
    UPDATE public.bls_mock_due SET status='DUE';
    UPDATE vault.decrypted_secrets SET decrypted_secret=jsonb_set(cfg,'{approved}','false')::text;
    IF investment_os_internal.br_control_read_bls_single_v1(eid)->>'status'
        IS DISTINCT FROM 'AUTHORIZATION_REVOKED' THEN RAISE EXCEPTION 'BLS_REVOKED'; END IF;
    UPDATE vault.decrypted_secrets SET decrypted_secret=cfg::text;
    UPDATE investment_os_internal.br_control_execution_v1 SET state='FAILED',
        reason='ADAPTER_REJECTED',finished_at=clock_timestamp() WHERE execution_id=eid;
    IF investment_os_internal.br_control_read_bls_single_v1(eid)->>'status' IS DISTINCT FROM 'FAILED'
       OR investment_os_internal.br_control_dispatch_bls_single_v1()->>'status'
        IS DISTINCT FROM 'SLOT_ALREADY_ATTEMPTED'
       OR (SELECT count(*) FROM net.mock_queue)<>1 THEN RAISE EXCEPTION 'BLS_REPLAY'; END IF;
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname IN ('anon','authenticated','service_role')
        AND (has_function_privilege(oid,'investment_os_internal.br_control_dispatch_bls_single_v1()','EXECUTE')
        OR has_function_privilege(oid,'investment_os_internal.br_control_read_bls_single_v1(uuid)','EXECUTE')
        OR has_function_privilege(oid,
            'investment_os_internal.br_control_select_bls_scope_v1(timestamptz,timestamptz)','EXECUTE')))
    THEN RAISE EXCEPTION 'BLS_TRANSPORT_ACL'; END IF;
    RAISE NOTICE 'PASS: BLS three-occurrence dispatch, atomic enqueue, bound response, negative cases and replay';
END;
$test$;
