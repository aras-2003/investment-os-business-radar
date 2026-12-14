-- Bind a completed Treasury execution to report-time Gold context, without publication.
CREATE FUNCTION investment_os_internal.br_control_treasury_report_context_v1(
    p_as_of timestamptz
)
RETURNS jsonb
LANGUAGE plpgsql
STABLE
SECURITY INVOKER
SET search_path = ''
AS $function$
DECLARE
    selected record;
    context jsonb;
    cutoff text;
BEGIN
    IF p_as_of IS NULL OR NOT isfinite(p_as_of) THEN
        RAISE EXCEPTION 'TREASURY_REPORT_CONTEXT_INPUT';
    END IF;
    cutoff:=to_char(p_as_of AT TIME ZONE 'UTC','YYYY-MM-DD"T"HH24:MI:SS.US"Z"');
    SELECT e.execution_id,e.result_ref,e.slot_at,e.finished_at
    INTO selected
    FROM investment_os_internal.br_control_execution_v1 e
    WHERE e.process_id='B.TREASURY.CAPTURE.001' AND e.transport_kind='EDGE_CLAIM'
        AND e.state='SUCCEEDED' AND e.claimed_at IS NOT NULL AND e.reason IS NULL
        AND e.slot_at<=p_as_of AND e.finished_at<=p_as_of
    ORDER BY e.finished_at DESC,e.execution_id DESC
    LIMIT 1;
    IF NOT FOUND THEN
        RETURN jsonb_build_object('contract','treasury_report_context_v1',
            'status','NO_ELIGIBLE_CAPTURE','as_of',cutoff,'execution_bound',false,
            'included_in_mss',false,'context',NULL);
    END IF;
    -- The latest completed execution must qualify; never hide invalid evidence
    -- by silently selecting an earlier capture.
    context:=investment_os_internal.br_gold_treasury_curve_context_v1(selected.result_ref,p_as_of);
    IF context->>'capture_id' IS DISTINCT FROM selected.result_ref::text
        OR context->>'as_of' IS DISTINCT FROM cutoff
        OR (context->>'available_at')::timestamptz IS NULL
        OR (context->>'available_at')::timestamptz>selected.finished_at
        OR context->'canonical_ingest_authorized' IS DISTINCT FROM 'false'::jsonb
        OR context->'included_in_mss' IS DISTINCT FROM 'false'::jsonb
        OR context->'automatic_signal_authorized' IS DISTINCT FROM 'false'::jsonb
    THEN RAISE EXCEPTION 'TREASURY_REPORT_CONTEXT_LINEAGE'; END IF;
    RETURN jsonb_build_object(
        'contract','treasury_report_context_v1','status','AVAILABLE_NONCANONICAL',
        'as_of',cutoff,'execution_bound',true,'execution_id',selected.execution_id,
        'slot_at',to_char(selected.slot_at AT TIME ZONE 'UTC','YYYY-MM-DD"T"HH24:MI:SS.US"Z"'),
        'available_at',to_char(selected.finished_at AT TIME ZONE 'UTC',
            'YYYY-MM-DD"T"HH24:MI:SS.US"Z"'),
        'included_in_mss',false,'context',context);
END;
$function$;
REVOKE ALL ON FUNCTION investment_os_internal.br_control_treasury_report_context_v1(timestamptz)
    FROM PUBLIC, anon, authenticated, service_role;
