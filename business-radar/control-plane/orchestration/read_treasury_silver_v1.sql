-- Bind a completed execution to private Silver evidence; no dispatch or publication.
CREATE FUNCTION investment_os_internal.br_control_read_treasury_silver_v1(
    p_execution_id uuid,
    p_as_of timestamptz
)
RETURNS jsonb
LANGUAGE plpgsql
STABLE
SECURITY INVOKER
SET search_path = ''
AS $function$
DECLARE
    binding record;
    facts jsonb;
    spreads jsonb;
BEGIN
    IF p_execution_id IS NULL OR p_as_of IS NULL OR NOT isfinite(p_as_of) THEN
        RAISE EXCEPTION 'TREASURY_SILVER_INPUT';
    END IF;
    SELECT e.result_ref,e.finished_at
    INTO binding
    FROM investment_os_internal.br_control_execution_v1 e
    WHERE e.execution_id=p_execution_id AND e.process_id='B.TREASURY.CAPTURE.001'
        AND e.transport_kind='EDGE_CLAIM' AND e.state='SUCCEEDED'
        AND e.claimed_at IS NOT NULL AND e.reason IS NULL AND e.finished_at<=p_as_of;
    IF NOT FOUND THEN RAISE EXCEPTION 'TREASURY_SILVER_EVIDENCE'; END IF;
    facts:=investment_os_internal.br_silver_treasury_facts_v1(binding.result_ref,p_as_of);
    IF (facts->>'recorded_at')::timestamptz>binding.finished_at THEN
        RAISE EXCEPTION 'TREASURY_SILVER_EVIDENCE';
    END IF;
    spreads:=investment_os_internal.br_silver_treasury_spreads_v1(binding.result_ref,p_as_of);
    RETURN (facts-'contract') || jsonb_build_object(
        'contract','treasury_bound_silver_v1','execution_bound',true,'execution_id',p_execution_id,
        'available_at',to_char(binding.finished_at AT TIME ZONE 'UTC','YYYY-MM-DD"T"HH24:MI:SS.US"Z"'),
        'spreads',spreads->'spreads');
END;
$function$;
REVOKE ALL ON FUNCTION investment_os_internal.br_control_read_treasury_silver_v1(uuid,timestamptz)
    FROM PUBLIC, anon, authenticated, service_role;
