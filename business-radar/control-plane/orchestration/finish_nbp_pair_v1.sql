-- Private candidate: terminal success or failure with canonical retry accounting.
CREATE FUNCTION investment_os_internal.br_control_finish_nbp_pair_v1(p_execution_id uuid)
RETURNS jsonb
LANGUAGE plpgsql
VOLATILE
SECURITY INVOKER
SET search_path = ''
AS $function$
DECLARE
    e investment_os_internal.br_control_execution_v1%ROWTYPE;
    result jsonb;
    status_code text;
    reason_code text;
    terminal_reason text;
    receipt uuid;
    receipt_at timestamptz;
    bound_notes jsonb;
BEGIN
    SELECT * INTO e FROM investment_os_internal.br_control_execution_v1
    WHERE execution_id=p_execution_id FOR UPDATE;
    IF NOT FOUND THEN RETURN jsonb_build_object('status','UNKNOWN_EXECUTION'); END IF;
    IF e.process_id<>'B.NBP.CAPTURE.001' OR e.transport_kind<>'DIRECT_PAIR'
       OR e.response_role<>'API' OR e.secondary_response_role<>'HTML' THEN
        RETURN jsonb_build_object('status','WRONG_ROUTE');
    END IF;
    IF e.state<>'REQUESTED' THEN
        RETURN jsonb_build_object('status',e.state,'result_ref',e.result_ref,'reason',e.reason);
    END IF;
    result:=investment_os_internal.br_control_finalize_nbp_pair_v1(e.execution_id);
    status_code:=result->>'status';
    IF status_code IN ('SUCCEEDED','PENDING') THEN RETURN result; END IF;
    -- No retry receipt when authorization is gone or the occurrence is no longer due.
    -- The private execution retains the terminal reason without inventing a source failure.
    IF status_code IN ('AUTHORIZATION_REVOKED','OCCURRENCE_NOT_DUE') THEN
        terminal_reason:='AUTHORIZATION_REVOKED';
    ELSIF status_code IN ('RESPONSE_EXPIRED','RESPONSE_INVALID','ADAPTER_REJECTED') THEN
        terminal_reason:=status_code;
        reason_code:=CASE WHEN status_code='ADAPTER_REJECTED'
            THEN 'DEPENDENCY_UNAVAILABLE' ELSE 'SOURCE_UNAVAILABLE' END;
        IF NOT EXISTS (SELECT 1 FROM public.decision_radar_occurrence_queue_v1(clock_timestamp())
            WHERE occurrence_id=e.occurrence_id AND source_group='NBP_FX'
              AND status IN ('DUE','RETRY_DUE') AND expected_dates=ARRAY[e.expected_date]
              AND next_check_at<=clock_timestamp()) THEN
            terminal_reason:='AUTHORIZATION_REVOKED';
        ELSE
            INSERT INTO public.decision_radar_ingestion_receipts (
                run_key,indicator_code,source_provider,source_url,observation_ids,scoped_fact_ids,status,notes
            ) VALUES (
                'AUTO-NBP-PAIR-'||e.execution_id,'DR_RAW_NBP_USDPLN_MID',
                'NBP official Table A HTML manual',
                'https://nbp.pl/statystyka-i-sprawozdawczosc/kursy/tabela-a/',
                '{}'::bigint[],'{}'::bigint[],'FAILED',
                jsonb_build_object('reason',reason_code,'terminal_reason',terminal_reason,
                    'target_occurrence_ids',jsonb_build_array(e.occurrence_id))
            ) RETURNING receipt_id,recorded_at,notes INTO receipt,receipt_at,bound_notes;
            IF bound_notes->>'provenance_kind' IS DISTINCT FROM 'AUTOMATED_WORKER_BOUND'
               OR bound_notes#>>'{worker_evidence,execution_id}' IS DISTINCT FROM e.execution_id::text
               OR bound_notes->>'terminal_reason' IS DISTINCT FROM terminal_reason THEN
                RAISE EXCEPTION 'NBP_PAIR_FAILURE_NOT_BOUND';
            END IF;
            INSERT INTO public.decision_radar_occurrence_attempts (
                occurrence_id,slot_at,run_key,receipt_id,checked_at,reason,binding_kind
            ) VALUES (
                e.occurrence_id,e.slot_at,'AUTO-NBP-PAIR-'||e.execution_id,receipt,receipt_at,
                reason_code,'BOUND_SOURCE_FAILURE'
            );
        END IF;
    ELSE
        RAISE EXCEPTION 'NBP_PAIR_UNKNOWN_FINALIZATION';
    END IF;
    UPDATE investment_os_internal.br_control_execution_v1
    SET state='FAILED',finished_at=clock_timestamp(),reason=terminal_reason
    WHERE execution_id=e.execution_id AND state='REQUESTED';
    IF NOT FOUND THEN RAISE EXCEPTION 'NBP_PAIR_EXECUTION_CHANGED'; END IF;
    RETURN jsonb_build_object('status','FAILED','reason',terminal_reason,'failure_receipt_id',receipt);
END;
$function$;
REVOKE ALL ON FUNCTION investment_os_internal.br_control_finish_nbp_pair_v1(uuid)
    FROM PUBLIC, anon, authenticated, service_role;
