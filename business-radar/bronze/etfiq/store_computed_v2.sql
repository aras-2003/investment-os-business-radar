-- Private candidate: trusted finalizer supplies verified response evidence.
CREATE OR REPLACE FUNCTION investment_os_internal.br_bronze_etfiq_store_computed_v1(
    p_envelope jsonb,
    p_retrieved_at timestamptz
)
RETURNS jsonb
LANGUAGE plpgsql
VOLATILE
SECURITY INVOKER
SET search_path = ''
SET DateStyle = 'ISO, YMD'
SET TimeZone = 'UTC'
AS $function$
DECLARE
    verified jsonb;
    content bytea;
    digest text;
    capture record;
    inserted integer;
    stamp timestamptz := clock_timestamp();
    profile constant text := 'ETFIQ_COMPUTED_PAGE_V1';
    media constant text := 'application/vnd.br.etfiq-computed+json';
BEGIN
    IF p_retrieved_at IS NULL OR NOT isfinite(p_retrieved_at)
        OR p_retrieved_at > stamp OR jsonb_typeof(p_envelope) IS DISTINCT FROM 'object'
        OR octet_length(p_envelope::text) > 66560
    THEN RAISE EXCEPTION 'ETFIQ_STORE_INPUT'; END IF;
    verified := investment_os_internal.br_bronze_etfiq_computed_capture_v1(
        p_envelope->>'source_url', p_envelope->>'response_sha256', p_envelope->'rows'
    );
    IF p_envelope ? 'family_errors' THEN
        IF (CASE WHEN verified->>'source_url'='https://etfiq.com/markets/sectors/'
            AND jsonb_array_length(verified->'rows') IN (22,33) THEN p_envelope->'family_errors' IN (
                jsonb_build_object(CASE jsonb_array_length(verified->'rows') WHEN 33 THEN 'FLOW'
                    WHEN 22 THEN 'PRICE' END,'STALE_VINTAGE'),
                jsonb_build_object(CASE jsonb_array_length(verified->'rows') WHEN 33 THEN 'FLOW'
                    WHEN 22 THEN 'PRICE' END,'INVALID_SCHEMA')) ELSE false END) IS NOT TRUE
        THEN RAISE EXCEPTION 'ETFIQ_FAMILY_DIAGNOSTIC'; END IF;
        verified:=verified||jsonb_build_object('family_errors',p_envelope->'family_errors');
    END IF;
    IF verified IS DISTINCT FROM p_envelope
    THEN RAISE EXCEPTION 'ETFIQ_STORE_ENVELOPE'; END IF;

    -- Store only the computed projection, not the response digest or HTTP body.
    content := convert_to((verified - ARRAY['response_sha256','response_hash_basis'])::text,'UTF8');
    IF octet_length(content) NOT BETWEEN 1 AND 65536
    THEN RAISE EXCEPTION 'ETFIQ_STORE_SIZE'; END IF;
    digest := encode(sha256(content),'hex');
    INSERT INTO investment_os_internal.br_bronze_capture_v1(
        source_profile,source_url,retrieved_at,recorded_at,media_type,parser_version,body
    ) VALUES(profile,verified->>'source_url',p_retrieved_at,stamp,media,'1.0.0',content)
    ON CONFLICT(source_profile,body_sha256) DO NOTHING;
    GET DIAGNOSTICS inserted = ROW_COUNT;
    SELECT b.capture_id,b.source_url,b.retrieved_at,b.recorded_at,b.media_type,b.parser_version,b.body
    INTO STRICT capture
    FROM investment_os_internal.br_bronze_capture_v1 b
    WHERE b.source_profile=profile AND b.body_sha256=digest;
    IF capture.source_url IS DISTINCT FROM verified->>'source_url'
        OR capture.media_type IS DISTINCT FROM media OR capture.parser_version IS DISTINCT FROM '1.0.0'
        OR capture.body IS DISTINCT FROM content OR capture.retrieved_at > p_retrieved_at
        OR capture.recorded_at > clock_timestamp()
    THEN RAISE EXCEPTION 'ETFIQ_STORE_CONTENT_CONFLICT'; END IF;
    RETURN jsonb_build_object(
        'capture_id',capture.capture_id,'body_sha256',digest,
        'projection_sha256',verified->>'projection_sha256',
        'response_sha256',verified->>'response_sha256',
        'retrieved_at_utc',p_retrieved_at AT TIME ZONE 'UTC',
        'capture_retrieved_at_utc',capture.retrieved_at AT TIME ZONE 'UTC',
        'inserted',inserted
    );
END;
$function$;
REVOKE ALL ON FUNCTION investment_os_internal.br_bronze_etfiq_store_computed_v1(jsonb,timestamptz)
    FROM PUBLIC, anon, authenticated, service_role;
