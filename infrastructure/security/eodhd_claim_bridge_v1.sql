-- Draft only. Requires explicit owner approval for target security boundary.
-- Existing Treasury bridge schema is a prerequisite. No schema or table access expansion.
CREATE FUNCTION br_worker_private.claim_eodhd_v1(p_execution_id uuid,p_token text)
RETURNS jsonb
LANGUAGE plpgsql
VOLATILE
SECURITY DEFINER
SET search_path = ''
AS $function$
BEGIN
    IF current_setting('role',true) IS DISTINCT FROM 'service_role'
        OR p_execution_id IS NULL OR p_token IS NULL
        OR octet_length(p_token)<>64 OR p_token !~ '^[0-9a-f]{64}$'
    THEN RETURN '{"allowed":false,"reason":"CLAIM_REJECTED"}'::jsonb; END IF;
    BEGIN
        IF (current_setting('request.jwt.claims',true)::jsonb)->>'role'
            IS DISTINCT FROM 'service_role'
        THEN RETURN '{"allowed":false,"reason":"CLAIM_REJECTED"}'::jsonb; END IF;
    EXCEPTION WHEN data_exception THEN
        RETURN '{"allowed":false,"reason":"CLAIM_REJECTED"}'::jsonb;
    END;
    -- The exact private atom binds route, process, token, deadline and quota.
    -- No caller-supplied route, no generic SQL, no second quota reservation.
    RETURN investment_os_internal.br_eodhd_claim_and_reserve_v1(p_execution_id,p_token);
END;
$function$;
REVOKE ALL ON FUNCTION br_worker_private.claim_eodhd_v1(uuid,text)
    FROM PUBLIC, anon, authenticated, service_role;
CREATE FUNCTION public.br_worker_claim_eodhd_v1(p_execution_id uuid,p_token text)
RETURNS jsonb
LANGUAGE plpgsql
VOLATILE
SECURITY INVOKER
SET search_path = ''
AS $function$
BEGIN
    IF current_user<>'service_role'
    THEN RETURN '{"allowed":false,"reason":"CLAIM_REJECTED"}'::jsonb; END IF;
    RETURN br_worker_private.claim_eodhd_v1(p_execution_id,p_token);
END;
$function$;
REVOKE ALL ON FUNCTION public.br_worker_claim_eodhd_v1(uuid,text)
    FROM PUBLIC, anon, authenticated, service_role;
GRANT EXECUTE ON FUNCTION br_worker_private.claim_eodhd_v1(uuid,text) TO service_role;
GRANT EXECUTE ON FUNCTION public.br_worker_claim_eodhd_v1(uuid,text) TO service_role;
