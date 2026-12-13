-- BLS failure/retry/replay and shared v4 tick, using qualified disposable source scope.
DO $test$
DECLARE
    ts timestamptz:=clock_timestamp();
    rd date;
    pd date;
    ids bigint[];
    ref text;
    e uuid;
    edge uuid;
    result jsonb;
    n bigint;
    f bigint;
    b bigint;
    cfg jsonb;
BEGIN
    SELECT source_date,expected_dates[1],expected_release_reference
    INTO STRICT rd,pd,ref FROM public.decision_radar_source_occurrences LIMIT 1;
    SELECT array_agg(occurrence_id ORDER BY occurrence_id) INTO ids FROM public.decision_radar_source_occurrences;
    UPDATE public.bls_mock_due SET status='DUE';
    UPDATE public.decision_radar_source_occurrences
    SET registered_at=ts-interval '20 minutes',ready_after=ts-interval '20 minutes',
        first_slot=ts-interval '20 minutes';
    UPDATE public.bls_mock_due SET next_check_at=ts-interval '20 minutes';
    SELECT count(*) INTO n FROM public.decision_radar_ingestion_receipts;
    SELECT count(*) INTO f FROM public.market_observations;
    SELECT count(*) INTO b FROM investment_os_internal.br_bronze_capture_v1;
    INSERT INTO investment_os_internal.br_control_execution_v1(
        process_id,slot_at,request_id,requested_at,expires_at,transport_kind,response_role,
        expected_date,expected_period,release_reference,occurrence_ids)
    VALUES('B.BLS.CAPTURE.001',ts-interval '13 minutes',9223372036854775001,ts-interval '13 minutes',
        ts-interval '3 minutes','DIRECT_SINGLE','API',rd,pd,ref,ids) RETURNING execution_id INTO e;
    result:=investment_os_internal.br_control_tick_v1();
    IF result->>'status' IS DISTINCT FROM 'FAILED' OR result->>'reason' IS DISTINCT FROM 'RESPONSE_EXPIRED'
       OR result->>'process_id' IS DISTINCT FROM 'B.BLS.CAPTURE.001'
       OR (SELECT count(*) FROM public.decision_radar_occurrence_attempts WHERE run_key='AUTO-BLS-SINGLE-'||e)<>3
       OR (SELECT count(*) FROM public.decision_radar_ingestion_receipts WHERE run_key='AUTO-BLS-SINGLE-'||e
           AND status='FAILED' AND notes->>'reason'='SOURCE_UNAVAILABLE')<>3
       OR (SELECT count(*) FROM public.market_observations)<>f
       OR (SELECT count(*) FROM investment_os_internal.br_bronze_capture_v1)<>b
    THEN RAISE EXCEPTION 'BLS_LIFECYCLE_EXPIRED: %',result; END IF;
    result:=investment_os_internal.br_control_finish_bls_single_v1(e);
    IF result->>'status' IS DISTINCT FROM 'FAILED'
       OR (SELECT count(*) FROM public.decision_radar_ingestion_receipts)<>n+3
    THEN RAISE EXCEPTION 'BLS_LIFECYCLE_REPLAY'; END IF;
    INSERT INTO investment_os_internal.br_control_execution_v1(
        process_id,slot_at,request_id,requested_at,expires_at,transport_kind,response_role,
        expected_date,expected_period,release_reference,occurrence_ids)
    VALUES('B.BLS.CAPTURE.001',ts-interval '2 minutes',9223372036854775002,ts-interval '2 minutes',
        ts+interval '8 minutes','DIRECT_SINGLE','API',rd,pd,ref,ids) RETURNING execution_id INTO e;
    result:=investment_os_internal.br_control_tick_v1();
    IF result->>'status' IS DISTINCT FROM 'PENDING'
       OR result->>'process_id' IS DISTINCT FROM 'B.BLS.CAPTURE.001'
    THEN RAISE EXCEPTION 'BLS_LIFECYCLE_PENDING'; END IF;
    SELECT decrypted_secret::jsonb INTO STRICT cfg FROM vault.decrypted_secrets
    WHERE name='br_control_bls_current_route_v1';
    UPDATE vault.decrypted_secrets SET decrypted_secret=jsonb_set(cfg,'{approved}','false')::text
    WHERE name='br_control_bls_current_route_v1';
    result:=investment_os_internal.br_control_tick_v1();
    IF result->>'status' IS DISTINCT FROM 'FAILED' OR result->>'reason' IS DISTINCT FROM 'AUTHORIZATION_REVOKED'
       OR (SELECT count(*) FROM public.decision_radar_ingestion_receipts)<>n+3
       OR EXISTS (SELECT 1 FROM public.decision_radar_occurrence_attempts WHERE run_key='AUTO-BLS-SINGLE-'||e)
    THEN RAISE EXCEPTION 'BLS_LIFECYCLE_REVOKED'; END IF;
    UPDATE vault.decrypted_secrets SET decrypted_secret=cfg::text WHERE name='br_control_bls_current_route_v1';
    INSERT INTO investment_os_internal.br_control_execution_v1(
        process_id,slot_at,request_id,claim_sha256,requested_at,expires_at)
    VALUES('B.BLS.CAPTURE.001',ts-interval '1 minute',9223372036854775003,repeat('c',64),
        ts-interval '1 minute',ts+interval '1 minute') RETURNING execution_id INTO edge;
    BEGIN
        PERFORM investment_os_internal.br_control_tick_v1();
        RAISE EXCEPTION 'BLS_LIFECYCLE_WRONG_TRANSPORT_ACCEPTED';
    EXCEPTION WHEN raise_exception THEN
        IF SQLERRM<>'CONTROL_TICK_WRONG_TRANSPORT' THEN RAISE; END IF;
    END;
    DELETE FROM investment_os_internal.br_control_execution_v1 WHERE execution_id=edge;
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname IN ('anon','authenticated','service_role')
       AND (has_function_privilege(oid,'investment_os_internal.br_control_finish_bls_single_v1(uuid)','EXECUTE')
       OR has_function_privilege(oid,'investment_os_internal.br_bls_bind_single_failure_v1()','EXECUTE')))
    THEN RAISE EXCEPTION 'BLS_LIFECYCLE_ACL'; END IF;
    RAISE NOTICE 'PASS: shared tick v4 BLS expiry, 3 bound attempts, replay, pending, revocation, wrong transport';
END;
$test$;
