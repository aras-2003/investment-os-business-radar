-- Private candidate: event identity and hash must be loaded from trusted runtime.
CREATE FUNCTION investment_os_internal.br_bronze_etfiq_read_computed_v1(
    p_capture_id uuid,
    p_response_sha256 text,
    p_event_retrieved_at timestamptz,
    p_as_of timestamptz
)
RETURNS jsonb
LANGUAGE plpgsql
STABLE
SECURITY INVOKER
SET search_path = ''
SET DateStyle = 'ISO, YMD'
SET TimeZone = 'UTC'
AS $function$
DECLARE
    capture record;
    content jsonb;
    envelope jsonb;
BEGIN
    IF p_capture_id IS NULL OR p_response_sha256 IS NULL OR p_response_sha256 !~ '^[a-f0-9]{64}$'
        OR p_event_retrieved_at IS NULL OR p_as_of IS NULL
        OR NOT isfinite(p_event_retrieved_at) OR NOT isfinite(p_as_of)
        OR p_event_retrieved_at > p_as_of
    THEN RAISE EXCEPTION 'ETFIQ_READ_INPUT'; END IF;
    SELECT b.source_url,b.retrieved_at,b.recorded_at,b.body,b.body_sha256
    INTO STRICT capture
    FROM investment_os_internal.br_bronze_capture_v1 b
    WHERE b.capture_id=p_capture_id AND b.source_profile='ETFIQ_COMPUTED_PAGE_V1'
        AND b.media_type='application/vnd.br.etfiq-computed+json' AND b.parser_version='1.0.0';
    IF capture.retrieved_at > p_event_retrieved_at OR capture.recorded_at > p_as_of
        OR capture.body_sha256 IS DISTINCT FROM encode(sha256(capture.body),'hex')
        OR octet_length(capture.body) NOT BETWEEN 1 AND 65536
    THEN RAISE EXCEPTION 'ETFIQ_READ_CAPTURE'; END IF;
    content := convert_from(capture.body,'UTF8')::jsonb;
    envelope := investment_os_internal.br_bronze_etfiq_computed_capture_v1(
        capture.source_url,p_response_sha256,content->'rows'
    );
    IF convert_to((envelope - ARRAY['response_sha256','response_hash_basis'])::text,'UTF8')
        IS DISTINCT FROM capture.body
    THEN RAISE EXCEPTION 'ETFIQ_READ_CONTENT'; END IF;
    RETURN envelope;
END;
$function$;
REVOKE ALL ON FUNCTION investment_os_internal.br_bronze_etfiq_read_computed_v1(uuid,text,timestamptz,timestamptz)
    FROM PUBLIC, anon, authenticated, service_role;
