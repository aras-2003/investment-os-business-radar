CREATE FUNCTION investment_os_internal.br_bronze_etfiq_response_evidence_v1(
    p_url text,
    p_request_id bigint,
    p_http_status integer,
    p_dispatched_at timestamptz,
    p_retrieved_at timestamptz,
    p_content text
)
RETURNS jsonb
LANGUAGE plpgsql
IMMUTABLE
SECURITY INVOKER
SET search_path = ''
AS $function$
BEGIN
    IF p_url IS NULL OR p_url NOT IN (
        'https://etfiq.com/markets/sectors/',
        'https://etfiq.com/markets/',
        'https://etfiq.com/funds/rsp/technical/',
        'https://etfiq.com/funds/spy/technical/'
    ) OR p_request_id IS NULL OR p_request_id <= 0
        OR p_http_status IS DISTINCT FROM 200
        OR p_dispatched_at IS NULL OR p_retrieved_at IS NULL
        OR NOT isfinite(p_dispatched_at) OR NOT isfinite(p_retrieved_at)
        OR p_retrieved_at < p_dispatched_at
        OR p_content IS NULL OR octet_length(p_content) NOT BETWEEN 1 AND 12000000
        OR char_length(p_content) > 3000000
    THEN RAISE EXCEPTION 'ETFIQ_RESPONSE_EVIDENCE_REJECTED'; END IF;
    RETURN jsonb_build_object(
        'source_url', p_url,
        'request_id', p_request_id,
        'http_status', p_http_status,
        'dispatched_at_utc', p_dispatched_at AT TIME ZONE 'UTC',
        'retrieved_at_utc', p_retrieved_at AT TIME ZONE 'UTC',
        'decoded_utf8_sha256', encode(sha256(convert_to(p_content, 'UTF8')), 'hex'),
        'hash_basis', 'DECODED_HTTP_TEXT_UTF8',
        'body_retained', false
    );
END;
$function$;

REVOKE ALL ON FUNCTION investment_os_internal.br_bronze_etfiq_response_evidence_v1(
    text, bigint, integer, timestamptz, timestamptz, text
) FROM PUBLIC, anon, authenticated, service_role;
