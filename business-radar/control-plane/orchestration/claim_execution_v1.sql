-- Consume a single pre-reserved execution claim; no source or caller authorization grant.
CREATE FUNCTION investment_os_internal.br_control_claim_execution_v1(
    p_execution_id uuid,
    p_process_id text,
    p_token text
)
RETURNS boolean
LANGUAGE plpgsql
VOLATILE
SECURITY INVOKER
SET search_path = ''
AS $function$
DECLARE
    reserved_at timestamptz;
    deadline timestamptz;
    claim_time timestamptz;
BEGIN
    IF p_execution_id IS NULL OR p_process_id IS NULL OR p_token IS NULL
       OR octet_length(p_process_id) > 128 OR octet_length(p_token) <> 64 THEN
        RETURN false;
    END IF;
    IF p_token !~ '^[0-9a-f]{64}$' THEN
        RETURN false;
    END IF;
    SELECT requested_at, expires_at INTO reserved_at, deadline
    FROM investment_os_internal.br_control_execution_v1
    WHERE execution_id = p_execution_id AND process_id = p_process_id
      AND state = 'REQUESTED' AND claimed_at IS NULL
      AND claim_sha256 = encode(sha256(convert_to(p_token,'UTF8')),'hex')
    FOR UPDATE;
    IF NOT FOUND THEN
        RETURN false;
    END IF;
    claim_time := clock_timestamp();
    IF claim_time < reserved_at OR claim_time >= deadline THEN
        RETURN false;
    END IF;
    UPDATE investment_os_internal.br_control_execution_v1
    SET claimed_at = claim_time
    WHERE execution_id = p_execution_id;
    RETURN FOUND;
END;
$function$;
REVOKE ALL ON FUNCTION investment_os_internal.br_control_claim_execution_v1(uuid, text, text)
    FROM PUBLIC, anon, authenticated, service_role;
