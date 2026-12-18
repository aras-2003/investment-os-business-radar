-- Verify previously committed terminal evidence without writing or claiming freshness.
CREATE FUNCTION investment_os_internal.br_eodhd_terminal_proof_v1 (
    a investment_os_internal.br_control_execution_v1,
    sym text,
    target date
)
    RETURNS boolean
    LANGUAGE plpgsql
    STABLE
    SECURITY INVOKER
    SET search_path = ''
    SET DateStyle = 'ISO, YMD'
    SET TimeZone = 'UTC'
    AS $function$
BEGIN
    RETURN EXISTS (
        SELECT
            1
        FROM
            investment_os_internal.br_bronze_retrieval_event_v1 e
            JOIN investment_os_internal.br_bronze_capture_v1 b ON b.capture_id = e.capture_id
        WHERE
            e.execution_id = a.execution_id
            AND e.control_request_id = a.request_id
            AND e.capture_id = a.result_ref
            AND e.response_hash_basis = 'ORIGINAL_HTTP_BYTES'
            AND b.source_profile = 'EODHD_CURRENT_EOD_V1'
            AND b.source_url = 'https://eodhd.com/api/eod/' || sym || '?from='
                || to_char((b.retrieved_at AT TIME ZONE 'UTC')::date - 365, 'YYYY-MM-DD') || '&to='
                || to_char((b.retrieved_at AT TIME ZONE 'UTC')::date - 1, 'YYYY-MM-DD') || '&period=d&order=a&fmt=json'
            AND b.media_type = 'application/json'
            AND b.parser_version = '1.0.0'
            AND (e.retrieved_at AT TIME ZONE 'UTC')::date = target + 1
            AND e.response_sha256 = b.body_sha256
            AND b.body_sha256 = encode(sha256 (b.body), 'hex')
            AND e.retrieved_at BETWEEN a.claimed_at AND least (a.expires_at, a.finished_at)
            AND b.retrieved_at <= e.retrieved_at
            AND b.recorded_at <= e.recorded_at
            AND e.recorded_at <= a.finished_at);
END;
$function$;
REVOKE ALL ON FUNCTION investment_os_internal.br_eodhd_terminal_proof_v1 (
    investment_os_internal.br_control_execution_v1,
    text,
    date
)
FROM PUBLIC, anon, authenticated, service_role;
