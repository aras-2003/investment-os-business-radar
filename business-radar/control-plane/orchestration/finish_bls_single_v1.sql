-- Terminalize BLS after atomic publication or three bound failure receipts and attempts.
CREATE FUNCTION investment_os_internal.br_control_finish_bls_single_v1(p_execution uuid)
RETURNS jsonb
LANGUAGE plpgsql
VOLATILE
SECURITY INVOKER
SET search_path = ''
AS $function$
DECLARE
    e investment_os_internal.br_control_execution_v1%ROWTYPE;
    result jsonb;
    terminal_reason text;
    reason_code text;
    current_scope jsonb;
    run_id text;
    saved integer:=0;
BEGIN
    SELECT * INTO e FROM investment_os_internal.br_control_execution_v1
    WHERE execution_id=p_execution FOR UPDATE;
    IF NOT FOUND THEN RETURN jsonb_build_object('status','UNKNOWN_EXECUTION'); END IF;
    IF e.process_id<>'B.BLS.CAPTURE.001' OR e.transport_kind<>'DIRECT_SINGLE'
       OR e.response_role<>'API' THEN RETURN jsonb_build_object('status','WRONG_ROUTE'); END IF;
    IF e.state<>'REQUESTED' THEN
        RETURN jsonb_build_object('status',e.state,'result_ref',e.result_ref,'reason',e.reason);
    END IF;
    result:=investment_os_internal.br_control_publish_bls_single_v1(e.execution_id);
    terminal_reason:=result->>'status';
    IF terminal_reason IN ('SUCCEEDED','PENDING') THEN RETURN result; END IF;
    IF terminal_reason IN ('AUTHORIZATION_REVOKED','OCCURRENCE_NOT_DUE') THEN
        terminal_reason:='AUTHORIZATION_REVOKED';
    ELSIF terminal_reason NOT IN ('RESPONSE_EXPIRED','RESPONSE_INVALID','ADAPTER_REJECTED')
       OR terminal_reason IS NULL THEN RAISE EXCEPTION 'BLS_FINISH_UNKNOWN_STATUS'; END IF;
    IF terminal_reason<>'AUTHORIZATION_REVOKED' THEN
        current_scope:=investment_os_internal.br_control_select_bls_scope_v1(clock_timestamp(),e.requested_at);
        IF current_scope->>'status' IS DISTINCT FROM 'DUE'
           OR current_scope->'occurrence_ids' IS DISTINCT FROM to_jsonb(e.occurrence_ids)
           OR current_scope->>'release_reference' IS DISTINCT FROM e.release_reference
           OR current_scope->>'release_date' IS DISTINCT FROM e.expected_date::text
           OR current_scope->>'expected_period' IS DISTINCT FROM e.expected_period::text
        THEN terminal_reason:='AUTHORIZATION_REVOKED'; END IF;
    END IF;
    IF terminal_reason<>'AUTHORIZATION_REVOKED' THEN
        reason_code:=CASE WHEN terminal_reason='ADAPTER_REJECTED'
            THEN 'DEPENDENCY_UNAVAILABLE' ELSE 'SOURCE_UNAVAILABLE' END;
        run_id:='AUTO-BLS-SINGLE-'||e.execution_id;
        INSERT INTO public.decision_radar_ingestion_receipts(run_key,indicator_code,source_provider,source_url,
            observation_ids,scoped_fact_ids,status,notes)
        SELECT run_id,o.indicator_code,o.source_provider,'https://api.bls.gov/publicAPI/v1/timeseries/data/',
            '{}'::bigint[],'{}'::bigint[],'FAILED',jsonb_build_object('reason',reason_code,
                'terminal_reason',terminal_reason,'target_occurrence_ids',jsonb_build_array(o.occurrence_id))
        FROM public.decision_radar_source_occurrences o WHERE o.occurrence_id=ANY(e.occurrence_ids);
        GET DIAGNOSTICS saved=ROW_COUNT;
        IF saved<>3 OR (SELECT count(*) FROM public.decision_radar_ingestion_receipts r
            WHERE r.run_key=run_id AND r.status='FAILED' AND r.notes->>'provenance_kind'='AUTOMATED_WORKER_BOUND'
              AND r.notes#>>'{worker_evidence,execution_id}'=e.execution_id::text
              AND r.notes->>'terminal_reason'=terminal_reason)<>3
        THEN RAISE EXCEPTION 'BLS_FINISH_FAILURE_NOT_BOUND'; END IF;
        INSERT INTO public.decision_radar_occurrence_attempts(
            occurrence_id,slot_at,run_key,receipt_id,checked_at,reason,binding_kind)
        SELECT o.occurrence_id,e.slot_at,r.run_key,r.receipt_id,r.recorded_at,reason_code,'BOUND_SOURCE_FAILURE'
        FROM public.decision_radar_source_occurrences o
        JOIN public.decision_radar_ingestion_receipts r ON r.run_key=run_id
            AND r.indicator_code=o.indicator_code AND r.source_provider=o.source_provider
            AND r.notes->'target_occurrence_ids'=jsonb_build_array(o.occurrence_id)
        WHERE o.occurrence_id=ANY(e.occurrence_ids);
        GET DIAGNOSTICS saved=ROW_COUNT;
        IF saved<>3 THEN RAISE EXCEPTION 'BLS_FINISH_ATTEMPT_COUNT'; END IF;
    END IF;
    UPDATE investment_os_internal.br_control_execution_v1
    SET state='FAILED',finished_at=clock_timestamp(),reason=terminal_reason
    WHERE execution_id=e.execution_id AND state='REQUESTED';
    IF NOT FOUND THEN RAISE EXCEPTION 'BLS_FINISH_EXECUTION_CHANGED'; END IF;
    RETURN jsonb_build_object('status','FAILED','reason',terminal_reason,'failure_receipts',saved);
END;
$function$;
REVOKE ALL ON FUNCTION investment_os_internal.br_control_finish_bls_single_v1(uuid)
    FROM PUBLIC, anon, authenticated, service_role;
