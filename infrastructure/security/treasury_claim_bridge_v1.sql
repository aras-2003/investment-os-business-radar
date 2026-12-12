-- Approved narrow bridge; install only after target boundary qualification.
CREATE SCHEMA br_worker_private;
REVOKE ALL ON SCHEMA br_worker_private FROM PUBLIC, anon, authenticated, service_role;
CREATE FUNCTION br_worker_private.claim_treasury_v1(p_execution_id uuid,p_token text)
RETURNS boolean
LANGUAGE plpgsql
VOLATILE
SECURITY DEFINER
SET search_path = ''
AS $function$
DECLARE
    cfg jsonb;
BEGIN
    IF current_setting('role',true) IS DISTINCT FROM 'service_role'
       OR p_execution_id IS NULL OR p_token IS NULL
       OR octet_length(p_token) <> 64 OR p_token !~ '^[0-9a-f]{64}$' THEN
        RETURN false;
    END IF;
    BEGIN
        IF (current_setting('request.jwt.claims',true)::jsonb)->>'role'
            IS DISTINCT FROM 'service_role' THEN RETURN false; END IF;
        SELECT decrypted_secret::jsonb INTO STRICT cfg FROM vault.decrypted_secrets
        WHERE name='br_control_treasury_route_v1';
    EXCEPTION WHEN no_data_found OR too_many_rows OR data_exception THEN
        RETURN false;
    END;
    IF cfg->>'process_id' IS DISTINCT FROM 'B.TREASURY.CAPTURE.001'
       OR cfg->>'source_profile' IS DISTINCT FROM 'US_TREASURY_STATIC'
       OR cfg->'approved' IS DISTINCT FROM 'true'::jsonb THEN
        RETURN false;
    END IF;
    RETURN investment_os_internal.br_control_claim_execution_v1(
        p_execution_id,'B.TREASURY.CAPTURE.001',p_token);
END;
$function$;
REVOKE ALL ON FUNCTION br_worker_private.claim_treasury_v1(uuid,text)
    FROM PUBLIC, anon, authenticated, service_role;
CREATE FUNCTION public.br_worker_claim_treasury_v1(p_execution_id uuid,p_token text)
RETURNS boolean
LANGUAGE plpgsql
VOLATILE
SECURITY INVOKER
SET search_path = ''
AS $function$
BEGIN
    IF current_user <> 'service_role' THEN RETURN false; END IF;
    RETURN br_worker_private.claim_treasury_v1(p_execution_id,p_token);
END;
$function$;
REVOKE ALL ON FUNCTION public.br_worker_claim_treasury_v1(uuid,text)
    FROM PUBLIC, anon, authenticated, service_role;
GRANT USAGE ON SCHEMA br_worker_private TO service_role;
GRANT EXECUTE ON FUNCTION br_worker_private.claim_treasury_v1(uuid,text) TO service_role;
GRANT EXECUTE ON FUNCTION public.br_worker_claim_treasury_v1(uuid,text) TO service_role;
