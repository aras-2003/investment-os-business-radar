-- TEST-only fail-closed monitoring projection, explicit observation cutoff.
CREATE OR REPLACE FUNCTION investment_os_internal.br_etfiq_monitor_evidence_v1(p_run_key text,p_as_of timestamptz)
RETURNS jsonb LANGUAGE plpgsql STABLE SECURITY INVOKER SET search_path=''
SET DateStyle='ISO, YMD' SET TimeZone='UTC'
AS $function$
DECLARE
    proof jsonb;
    receipts jsonb;
    l record;
BEGIN
    proof:=investment_os_internal.br_etfiq_batch_audit_v1(p_run_key,p_as_of);
    SELECT dispatched_at,receipt_finalized_at INTO STRICT l FROM radar_runtime.etfiq_fetch_log
    WHERE run_key=p_run_key AND mode='DUE';
    IF (l.receipt_finalized_at IS NULL AND p_as_of>=l.dispatched_at+interval '10 minutes')
        OR l.receipt_finalized_at>l.dispatched_at+interval '10 minutes' THEN
        RETURN jsonb_build_object('status','EVIDENCE_GAP','reason','DEADLINE_BREACH',
            'run_key',p_run_key,'receipt_ids','[]'::jsonb,'binding_status',proof->>'status',
            'deadline_at',l.dispatched_at+interval '10 minutes');
    END IF;
    IF proof->>'status'='PENDING' THEN
        receipts:=investment_os_internal.br_etfiq_batch_receipts_v1(p_run_key,p_as_of);
        RETURN proof||jsonb_build_object('receipt_ids',coalesce(
            (SELECT jsonb_agg(r->'receipt_id' ORDER BY r->>'receipt_id')
                FROM jsonb_array_elements(receipts) r),'[]'::jsonb));
    END IF;
    IF proof->>'status' IS DISTINCT FROM 'OBSERVED_INTERNAL_EVIDENCE'
    THEN RAISE EXCEPTION 'ETFIQ_MONITOR_CONTRACT'; END IF;
    RETURN proof;
EXCEPTION WHEN OTHERS THEN
    -- A bad or unavailable proof is evidence gap, not an empty successful result.
    RETURN jsonb_build_object('status','EVIDENCE_GAP','run_key',p_run_key,
        'receipt_ids','[]'::jsonb,'sqlstate',SQLSTATE);
END;
$function$;
REVOKE ALL ON FUNCTION investment_os_internal.br_etfiq_monitor_evidence_v1(text,timestamptz)
    FROM PUBLIC, anon, authenticated, service_role;
