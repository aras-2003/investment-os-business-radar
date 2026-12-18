-- Dedicated direct submission only. NULL receipt is reserved for the private expiry path.
CREATE FUNCTION br_worker_private.submit_eodhd_receipt_v1 (p_execution_id uuid, p_token text, p_receipt jsonb)
    RETURNS jsonb
    LANGUAGE plpgsql
    VOLATILE
    SECURITY DEFINER
    SET search_path = ''
    AS $function$
BEGIN
    IF current_setting('role', TRUE) IS DISTINCT FROM 'service_role'
        OR p_execution_id IS NULL
        OR p_token IS NULL
        OR p_token !~ '^[0-9a-f]{64}$'
        OR p_receipt IS NULL
        OR jsonb_typeof(p_receipt) IS DISTINCT FROM 'object'
        OR octet_length(p_receipt::text) > 1600000 THEN
        RETURN jsonb_build_object('status', 'CLAIM_REJECTED');
    END IF;
    BEGIN
        IF (current_setting('request.jwt.claims', TRUE)::jsonb) ->> 'role' IS DISTINCT FROM 'service_role' THEN
            RETURN jsonb_build_object('status', 'CLAIM_REJECTED');
        END IF;
    EXCEPTION
        WHEN data_exception THEN
            RETURN jsonb_build_object('status', 'CLAIM_REJECTED');
    END;
    RETURN investment_os_internal.br_eodhd_finalize_direct_v1 (p_execution_id, p_token, p_receipt);
END;
$function$;
REVOKE ALL ON FUNCTION br_worker_private.submit_eodhd_receipt_v1 (
    uuid,
    text,
    jsonb
)
FROM PUBLIC, anon, authenticated, service_role;
CREATE FUNCTION public.br_worker_submit_eodhd_receipt_v1 (p_execution_id uuid, p_token text, p_receipt jsonb)
    RETURNS jsonb
    LANGUAGE plpgsql
    VOLATILE
    SECURITY INVOKER
    SET search_path = ''
    AS $function$
BEGIN
    IF CURRENT_USER <> 'service_role' THEN
        RETURN jsonb_build_object('status', 'CLAIM_REJECTED');
    END IF;
    RETURN br_worker_private.submit_eodhd_receipt_v1 (p_execution_id, p_token, p_receipt);
END;
$function$;
REVOKE ALL ON FUNCTION public.br_worker_submit_eodhd_receipt_v1 (
    uuid,
    text,
    jsonb
)
FROM PUBLIC, anon, authenticated, service_role;
GRANT EXECUTE ON FUNCTION br_worker_private.submit_eodhd_receipt_v1 (uuid, text, jsonb) TO service_role;
GRANT EXECUTE ON FUNCTION public.br_worker_submit_eodhd_receipt_v1 (uuid, text, jsonb) TO service_role;
