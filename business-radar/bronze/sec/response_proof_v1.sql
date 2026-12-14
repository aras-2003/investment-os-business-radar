-- P03 candidate: pure response identity classification, not authorization.
CREATE FUNCTION investment_os_internal.br_bronze_sec_response_proof_v1(
    p_index_date date, p_attempt integer, p_request_id bigint, p_source_url text,
    p_dispatched_at timestamptz, p_as_of timestamptz, p_response_id bigint,
    p_response_at timestamptz, p_http_status integer, p_timed_out boolean,
    p_transport_error boolean, p_content text
)
RETURNS jsonb
LANGUAGE plpgsql
IMMUTABLE
SECURITY INVOKER
SET search_path = ''
AS $$
DECLARE
    expected_url text;
    response_bytes bytea;
    dispatch_date date;
BEGIN
    IF p_index_date IS NULL OR NOT isfinite(p_index_date)
        OR p_attempt IS NULL OR p_attempt NOT BETWEEN 1 AND 3
        OR p_request_id IS NULL OR p_request_id <= 0
        OR p_dispatched_at IS NULL OR NOT isfinite(p_dispatched_at)
        OR p_as_of IS NULL OR NOT isfinite(p_as_of) OR p_as_of < p_dispatched_at THEN
        RAISE EXCEPTION 'Invalid SEC reservation identity';
    END IF;
    dispatch_date := (p_dispatched_at AT TIME ZONE 'America/New_York')::date;
    expected_url := 'https://www.sec.gov/Archives/edgar/daily-index/'
        || extract(year FROM p_index_date)::int || '/QTR'
        || extract(quarter FROM p_index_date)::int || '/master.'
        || to_char(p_index_date,'YYYYMMDD') || '.idx';
    IF p_source_url IS DISTINCT FROM expected_url
        OR p_index_date NOT BETWEEN dispatch_date - 7 AND dispatch_date - 1
        OR extract(isodow FROM p_index_date) > 5
        OR (p_dispatched_at AT TIME ZONE 'America/New_York')::time < TIME '04:00' THEN
        RAISE EXCEPTION 'Invalid SEC reservation scope';
    END IF;
    IF p_response_id IS NULL THEN
        IF p_response_at IS NOT NULL OR p_http_status IS NOT NULL
            OR p_timed_out IS NOT NULL OR p_transport_error IS NOT NULL
            OR p_content IS NOT NULL THEN
            RAISE EXCEPTION 'Response fields without matching request';
        END IF;
        RETURN jsonb_build_object('status', CASE
            WHEN p_as_of-p_dispatched_at < interval '10 minutes' THEN 'PENDING_HTTP'
            ELSE 'RESPONSE_EXPIRED' END);
    END IF;
    IF p_response_id <> p_request_id OR p_response_at IS NULL
        OR NOT isfinite(p_response_at) OR p_response_at < p_dispatched_at
        OR p_response_at > p_as_of OR p_transport_error IS NULL THEN
        RAISE EXCEPTION 'Unbound SEC response identity or timestamp';
    END IF;
    IF p_http_status IS DISTINCT FROM 200 OR coalesce(p_timed_out,false)
        OR p_transport_error OR p_content IS NULL THEN
        RETURN jsonb_build_object('status','RESPONSE_INVALID');
    END IF;
    IF octet_length(p_content) NOT BETWEEN 1000 AND 15000000 THEN
        RETURN jsonb_build_object('status','RESPONSE_INVALID');
    END IF;
    response_bytes := convert_to(p_content,'UTF8');
    IF octet_length(response_bytes) NOT BETWEEN 1000 AND 15000000 THEN
        RETURN jsonb_build_object('status','RESPONSE_INVALID');
    END IF;
    RETURN jsonb_build_object('status','RESPONSE_READY',
        'request_id',p_request_id,'index_date',to_char(p_index_date,'YYYY-MM-DD'),
        'source_url',expected_url,
        'retrieved_at',to_char(p_response_at AT TIME ZONE 'UTC','YYYY-MM-DD"T"HH24:MI:SS.US"Z"'),
        'response_hash_basis','DECODED_HTTP_TEXT_UTF8',
        'response_sha256',encode(sha256(response_bytes),'hex'),
        'response_bytes',octet_length(response_bytes));
END
$$;
REVOKE ALL ON FUNCTION investment_os_internal.br_bronze_sec_response_proof_v1(
    date,integer,bigint,text,timestamptz,timestamptz,bigint,timestamptz,integer,
    boolean,boolean,text
) FROM PUBLIC, anon, authenticated, service_role;
