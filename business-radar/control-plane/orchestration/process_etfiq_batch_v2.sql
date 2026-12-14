-- TEST-only event-bound DUE batch entrypoint for the existing ETFIQ tick.
CREATE OR REPLACE FUNCTION investment_os_internal.br_control_process_etfiq_batch_v1(p_run_key text)
RETURNS jsonb LANGUAGE plpgsql VOLATILE SECURITY INVOKER SET search_path=''
SET DateStyle='ISO, YMD' SET TimeZone='UTC'
AS $function$
DECLARE
    l record;
    e record;
    scope jsonb;
    result jsonb;
    proof jsonb;
    processed int:=0;
BEGIN
    IF current_user<>'postgres' OR p_run_key IS NULL THEN RAISE EXCEPTION 'ETFIQ_ROUTE_AUTHORITY'; END IF;
    IF NOT pg_try_advisory_xact_lock(hashtextextended('radar_runtime.etfiq_tick_v1',0))
    THEN RETURN jsonb_build_object('status','BUSY'); END IF;
    SELECT * INTO STRICT l FROM radar_runtime.etfiq_fetch_log
    WHERE run_key=p_run_key AND mode='DUE' FOR UPDATE;
    scope:=investment_os_internal.br_etfiq_batch_scope_v1(p_run_key);
    IF l.receipt_finalized_at IS NOT NULL THEN
        proof:=investment_os_internal.br_etfiq_batch_audit_v1(p_run_key,clock_timestamp());
        IF proof->>'status' IS DISTINCT FROM 'OBSERVED_INTERNAL_EVIDENCE'
        THEN RAISE EXCEPTION 'ETFIQ_ROUTE_REPLAY_EVIDENCE'; END IF;
        RETURN jsonb_build_object('status','FINALIZED','run_key',p_run_key,
            'batch_status',l.status,'replay',true,'archive_created',false);
    END IF;
    IF l.status<>'REQUESTED' THEN RAISE EXCEPTION 'ETFIQ_ROUTE_STATE'; END IF;
    FOR e IN SELECT execution_id FROM investment_os_internal.br_control_execution_v1
        WHERE etfiq_dispatch_key=p_run_key AND state='REQUESTED' ORDER BY request_id
    LOOP
        result:=investment_os_internal.br_control_finalize_etfiq_page_v1(e.execution_id);
        IF result->>'status'='NOT_FINALIZED' AND result->>'transport_status' IN
            ('RESPONSE_EXPIRED','RESPONSE_INVALID','ADAPTER_REJECTED') THEN
            result:=investment_os_internal.br_control_finalize_etfiq_transport_failure_v1(e.execution_id);
        END IF;
        IF result->>'transport_status'='RESPONSE_READY' THEN
            -- At most one local re-read, never another HTTP request.
            result:=investment_os_internal.br_control_finalize_etfiq_page_v1(e.execution_id);
            IF result->>'status'='NOT_FINALIZED' AND result->>'transport_status' IN
                ('RESPONSE_EXPIRED','RESPONSE_INVALID','ADAPTER_REJECTED') THEN
                result:=investment_os_internal.br_control_finalize_etfiq_transport_failure_v1(e.execution_id);
            END IF;
        END IF;
        IF result->>'status' IN ('FINALIZED','FINALIZED_FAILURE') THEN
            processed:=processed+1;
        ELSIF result->>'status' IS DISTINCT FROM 'NOT_FINALIZED'
            OR coalesce(result->>'transport_status','') NOT IN ('PENDING','NO_ELIGIBLE_TARGETS','RESPONSE_READY')
        THEN RAISE EXCEPTION 'ETFIQ_ROUTE_PAGE_OUTCOME'; END IF;
    END LOOP;
    result:=investment_os_internal.br_control_finalize_etfiq_batch_v1(p_run_key);
    IF result->>'status'='NOT_FINALIZED' THEN
        RETURN jsonb_build_object('status','PENDING_HTTP','run_key',p_run_key,
            'processed_pages',processed,'scope',result->'scope',
            'detail','Awaiting terminal page dispositions');
    END IF;
    IF result->>'status' IS DISTINCT FROM 'FINALIZED' THEN RAISE EXCEPTION 'ETFIQ_ROUTE_BATCH_OUTCOME'; END IF;
    proof:=investment_os_internal.br_etfiq_batch_audit_v1(p_run_key,clock_timestamp());
    IF proof->>'status' IS DISTINCT FROM 'OBSERVED_INTERNAL_EVIDENCE'
    THEN RAISE EXCEPTION 'ETFIQ_ROUTE_FINAL_EVIDENCE'; END IF;
    RETURN result||jsonb_build_object('status',result->>'batch_status',
        'settlement_status','FINALIZED','processed_pages',processed,'archive_created',false);
END;
$function$;
REVOKE ALL ON FUNCTION investment_os_internal.br_control_process_etfiq_batch_v1(text)
    FROM PUBLIC, anon, authenticated, service_role;
