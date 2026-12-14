-- Synthetic, offline manifest and privilege assertions for the six-process successor.
DO $manifest$
DECLARE
    t constant timestamptz := '2026-01-15 07:00:00+00';
    req constant jsonb := '[{"kind":"VOO","url":"https://etfiq.com/markets/","request_id":101}]';
    ids constant bigint[] := ARRAY[1,2,3]::bigint[];
    fn record;
    n int := 0;
BEGIN
    IF investment_os_internal.br_etfiq_validate_request_manifest_v1(
        t,t,t+interval '1 minute',req,ids,ids,101) IS DISTINCT FROM req->0
    THEN RAISE EXCEPTION 'P02_MANIFEST_VALID'; END IF;
    BEGIN
        PERFORM investment_os_internal.br_etfiq_validate_request_manifest_v1(
            t,t,t,req||req,ids,ids,101);
        RAISE EXCEPTION 'P02_DUPLICATE_ACCEPTED';
    EXCEPTION WHEN raise_exception THEN
        IF SQLERRM<>'ETFIQ_TRANSPORT_REQUESTS' THEN RAISE; END IF;
    END;
    BEGIN
        PERFORM investment_os_internal.br_etfiq_validate_request_manifest_v1(
            t,t,t,jsonb_set(req,'{0,url}','"https://example.invalid/"'),ids,ids,101);
        RAISE EXCEPTION 'P02_WRONG_URL_ACCEPTED';
    EXCEPTION WHEN raise_exception THEN
        IF SQLERRM<>'ETFIQ_TRANSPORT_REQUESTS' THEN RAISE; END IF;
    END;
    BEGIN
        PERFORM investment_os_internal.br_etfiq_validate_request_manifest_v1(
            t,t,t,req,ids,ARRAY[1,2]::bigint[],101);
        RAISE EXCEPTION 'P02_WRONG_SCOPE_ACCEPTED';
    EXCEPTION WHEN raise_exception THEN
        IF SQLERRM<>'ETFIQ_TRANSPORT_DISPATCH' THEN RAISE; END IF;
    END;
    BEGIN
        PERFORM investment_os_internal.br_etfiq_validate_request_manifest_v1(
            t,t,t,req,ids,ids,102);
        RAISE EXCEPTION 'P02_UNKNOWN_REQUEST_ACCEPTED';
    EXCEPTION WHEN no_data_found THEN NULL;
    END;
    FOR fn IN
        SELECT p.oid,p.proname,p.prosecdef,p.provolatile
        FROM pg_proc p JOIN pg_namespace s ON s.oid=p.pronamespace
        WHERE s.nspname='investment_os_internal' AND p.proname IN (
            'br_etfiq_validate_request_manifest_v1','br_bronze_etfiq_prepare_response_v1',
            'br_control_finalize_etfiq_page_v1','br_control_finalize_etfiq_transport_failure_v1',
            'br_control_process_etfiq_batch_v1','br_etfiq_monitor_evidence_v1')
    LOOP
        n:=n+1;
        IF fn.prosecdef OR has_function_privilege('anon',fn.oid,'EXECUTE')
            OR has_function_privilege('authenticated',fn.oid,'EXECUTE')
            OR has_function_privilege('service_role',fn.oid,'EXECUTE')
            OR (fn.proname='br_etfiq_validate_request_manifest_v1' AND fn.provolatile<>'i')
        THEN RAISE EXCEPTION 'P02_SUCCESSOR_ACL_OR_VOLATILITY'; END IF;
    END LOOP;
    IF n<>6 THEN RAISE EXCEPTION 'P02_SUCCESSOR_SCOPE'; END IF;
    RAISE NOTICE 'PASS_P02_MANIFEST: exact request, duplicate, URL, scope, absent request, six ACLs';
END;
$manifest$;
