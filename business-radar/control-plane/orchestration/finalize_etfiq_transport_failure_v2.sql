-- TEST-only finalization of actual missing, invalid or rejected response, no retrieval event.
CREATE OR REPLACE FUNCTION investment_os_internal.br_control_finalize_etfiq_transport_failure_v1(p_execution_id uuid)
RETURNS jsonb LANGUAGE plpgsql VOLATILE SECURITY INVOKER SET search_path=''
SET DateStyle='ISO, YMD' SET TimeZone='UTC'
AS $function$
DECLARE
    e record;
    response jsonb;
    terminal_reason text;
    u text;
    scope jsonb;
    r jsonb;
    n int:=0;
BEGIN
    IF current_user<>'postgres' OR p_execution_id IS NULL THEN RAISE EXCEPTION 'ETFIQ_TRANSPORT_AUTHORITY'; END IF;
    PERFORM pg_advisory_xact_lock(hashtextextended('radar_runtime.etfiq_tick_v1',0));
    SELECT * INTO STRICT e FROM investment_os_internal.br_control_execution_v1
    WHERE execution_id=p_execution_id AND transport_kind='DIRECT_ETFIQ_PAGE' FOR UPDATE;
    IF e.state<>'REQUESTED' THEN
        RETURN jsonb_build_object('status','ALREADY_TERMINAL','state',e.state,'reason',e.reason);
    END IF;
    PERFORM investment_os_internal.br_etfiq_batch_scope_v1(e.etfiq_dispatch_key);
    IF EXISTS(SELECT 1 FROM investment_os_internal.br_bronze_retrieval_event_v1 WHERE execution_id=p_execution_id)
    THEN RAISE EXCEPTION 'ETFIQ_TRANSPORT_NOT_FAILURE'; END IF;
    response:=investment_os_internal.br_bronze_etfiq_prepare_response_v1(e.etfiq_dispatch_key,e.request_id);
    terminal_reason:=response->>'status';
    IF terminal_reason='PREPARED' THEN
        -- A response may have arrived after the first page read. Never fabricate a failure.
        RETURN jsonb_build_object('status','NOT_FINALIZED','transport_status','RESPONSE_READY');
    END IF;
    IF terminal_reason IN ('PENDING','NO_ELIGIBLE_TARGETS') THEN
        RETURN jsonb_build_object('status','NOT_FINALIZED','transport_status',terminal_reason);
    END IF;
    IF terminal_reason NOT IN ('RESPONSE_EXPIRED','RESPONSE_INVALID','ADAPTER_REJECTED') OR terminal_reason IS NULL
        OR EXISTS(SELECT 1 FROM investment_os_internal.br_bronze_retrieval_event_v1 WHERE execution_id=p_execution_id)
    THEN RAISE EXCEPTION 'ETFIQ_TRANSPORT_NOT_FAILURE'; END IF;
    UPDATE investment_os_internal.br_control_execution_v1
    SET state='FAILED',finished_at=clock_timestamp(),reason=terminal_reason
    WHERE execution_id=p_execution_id;
    scope:=investment_os_internal.br_etfiq_failure_scope_v1(p_execution_id,clock_timestamp());
    SELECT j->>'url' INTO STRICT u FROM radar_runtime.etfiq_fetch_log l,
        LATERAL jsonb_array_elements(l.requests) j
    WHERE l.run_key=e.etfiq_dispatch_key AND (j->>'request_id')::bigint=e.request_id;
    FOR r IN SELECT j FROM jsonb_array_elements(scope) j WHERE j->>'disposition'='SELECTED_FAILURE' LOOP
        INSERT INTO public.decision_radar_ingestion_receipts(run_key,indicator_code,source_provider,source_url,
            observation_ids,scoped_fact_ids,status,notes)
        VALUES('AUTO-ETFIQ-PAGE-'||p_execution_id,r->>'indicator_code','ETFIQ computed metrics',u,
            '{}','{}','FAILED',jsonb_build_object('transport_failure_target',(r->>'occurrence_id')::bigint));
        n:=n+1;
    END LOOP;
    RETURN jsonb_build_object('status','FINALIZED_FAILURE','reason',terminal_reason,'receipts',n,'scope',scope);
END;
$function$;
REVOKE ALL ON FUNCTION investment_os_internal.br_control_finalize_etfiq_transport_failure_v1(uuid)
    FROM PUBLIC, anon, authenticated, service_role;
