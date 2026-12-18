-- Validate one already locked, authorized direct receipt. No writes or transport.
CREATE FUNCTION investment_os_internal.br_eodhd_validate_direct_v1 (
    a investment_os_internal.br_control_execution_v1,
    route jsonb,
    receipt jsonb,
    received_at timestamptz
)
    RETURNS TABLE (
        proof_body bytea,
        proof_acquired timestamptz)
    LANGUAGE plpgsql
    VOLATILE
    SECURITY INVOKER
    SET search_path = ''
    SET DateStyle = 'ISO, YMD'
    SET TimeZone = 'UTC'
    AS $function$
DECLARE
    bytes bytea;
    acquired timestamptz;
    sym text := route ->> 'symbol';
    target date := (a.slot_at AT TIME ZONE 'UTC')::date - 1;
    url text := 'https://eodhd.com/api/eod/' || sym || '?from=' || (target - 364)::text
        || '&to=' || target::text || '&period=d&order=a&fmt=json';
    decoded jsonb;
    selected jsonb;
BEGIN
    IF receipt ->> 'contract' IS DISTINCT FROM 'BR_EODHD_CLAIMED_RECEIPT_V1'
        OR receipt ->> 'status' IS DISTINCT FROM 'PASS'
        OR receipt ->> 'execution_id' IS DISTINCT FROM a.execution_id::text
        OR receipt ->> 'process_id' IS DISTINCT FROM a.process_id
        OR receipt ->> 'symbol' IS DISTINCT FROM sym
        OR receipt ->> 'ticker' IS DISTINCT FROM route ->> 'ticker'
        OR receipt ->> 'currency' IS DISTINCT FROM route ->> 'currency'
        OR receipt ->> 'source_url' IS DISTINCT FROM url
        OR receipt ->> 'media_type' IS DISTINCT FROM 'application/json'
        OR receipt -> 'http_status' IS DISTINCT FROM '200'::jsonb
        OR receipt -> 'identity_verified' IS DISTINCT FROM 'true'::jsonb
        OR receipt -> 'provider_requests' IS DISTINCT FROM '2'::jsonb
        OR receipt ->> 'qualification' IS DISTINCT FROM 'APPROVED_SERIES_ONLY'
        OR coalesce(receipt ->> 'body_sha256', '') !~ '^[0-9a-f]{64}$'
        OR jsonb_typeof(receipt -> 'body_bytes') IS DISTINCT FROM 'number'
        OR coalesce(receipt ->> 'body_bytes', '') !~ '^[1-9][0-9]{0,6}$'
        OR coalesce(length(receipt ->> 'body_base64'), 0)
        NOT BETWEEN 4 AND 1398104
        OR coalesce(receipt ->> 'retrieved_at', '')
            !~ '^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}([.][0-9]{1,6})?Z$' THEN
        RAISE EXCEPTION 'EODHD_RECEIPT_CONTRACT';
    END IF;
    bytes := decode(receipt ->> 'body_base64', 'base64');
    acquired := (receipt ->> 'retrieved_at')::timestamptz;
    IF octet_length(bytes)
        NOT BETWEEN 1 AND 1048576
        OR octet_length(bytes) IS DISTINCT FROM (receipt ->> 'body_bytes')::int
        OR replace(encode(bytes, 'base64'), chr(10), '') IS DISTINCT FROM receipt ->> 'body_base64'
        OR encode(sha256 (bytes), 'hex') IS DISTINCT FROM receipt ->> 'body_sha256'
        OR acquired NOT BETWEEN a.claimed_at AND least (a.expires_at, clock_timestamp())
        OR (acquired AT TIME ZONE 'UTC')::date <> target + 1
        OR abs(extract(epoch FROM acquired - received_at)) > 180
        OR NOT EXISTS (
SELECT
    1
FROM
    investment_os_internal.eodhd_capture_transport_tickets_v1 q
    JOIN investment_os_internal.eodhd_quota_daily d ON d.quota_date = target + 1
WHERE
    q.token_hash = a.claim_sha256 AND q.ticker = route ->> 'ticker'
    AND q.issued_at = a.claimed_at AND q.claimed_at = a.claimed_at
    AND acquired BETWEEN q.claimed_at AND q.expires_at AND d.reserved_calls BETWEEN 2 AND 20) THEN
        RAISE EXCEPTION 'EODHD_BYTES_TIME_OR_RESERVATION';
    END IF;
    decoded := investment_os_internal.br_bronze_eodhd_decode_close_v1 (
        bytes, receipt ->> 'body_sha256',
        investment_os_internal.eodhd_expected_sessions_v1 (sym, target - 364, target));
    IF decoded ->> 'status' IS DISTINCT FROM 'DECODED_NOT_QUALIFIED' THEN
        RAISE EXCEPTION 'EODHD_DECODE';
    END IF;
    selected := jsonb_build_object(
        route #>> '{codes,0}', decoded -> 'raw_rows',
        route #>> '{codes,1}', decoded -> 'adjusted_rows');
    IF receipt -> 'selected' IS DISTINCT FROM selected THEN
        RAISE EXCEPTION 'EODHD_SELECTED_PAIR';
    END IF;
    RETURN QUERY
    SELECT
        bytes,
        acquired;
END;
$function$;
REVOKE ALL ON FUNCTION investment_os_internal.br_eodhd_validate_direct_v1 (
    investment_os_internal.br_control_execution_v1,
    jsonb,
    jsonb,
    timestamptz
)
FROM PUBLIC, anon, authenticated, service_role;
