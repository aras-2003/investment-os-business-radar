-- Bronze processing only; caller must bind the bytes to an authorized execution.
CREATE FUNCTION investment_os_internal.br_bronze_treasury_capture_snapshot_v1(
    p_body bytea,
    p_media text,
    p_retrieved_at timestamptz
)
RETURNS uuid
LANGUAGE plpgsql
VOLATILE
SECURITY INVOKER
SET search_path = ''
AS $function$
DECLARE
    parsed jsonb;
    saved_id uuid;
    saved_at timestamptz;
BEGIN
    IF p_body IS NULL OR octet_length(p_body) NOT BETWEEN 1 AND 65536
       OR p_media IS NULL OR p_media NOT IN ('application/xml','text/xml')
       OR p_retrieved_at IS NULL OR p_retrieved_at > statement_timestamp() THEN
        RAISE EXCEPTION 'TREASURY_CAPTURE_INPUT';
    END IF;
    parsed := investment_os_internal.br_bronze_treasury_parse_snapshot_v1(
        convert_from(p_body,'UTF8'),(p_retrieved_at AT TIME ZONE 'UTC')::date);
    IF coalesce((parsed->>'row_count')::int,0) NOT BETWEEN 1 AND 63
       OR parsed->>'timestamp_basis' IS DISTINCT FROM 'CURRENT_SNAPSHOT_PUBLICATION_UNKNOWN' THEN
        RAISE EXCEPTION 'TREASURY_CAPTURE_PARSER';
    END IF;
    INSERT INTO investment_os_internal.br_bronze_capture_v1
        (source_profile,source_url,retrieved_at,media_type,parser_version,body)
    VALUES ('US_TREASURY_STATIC','https://home.treasury.gov/sites/default/files/interest-rates/yield.xml',
        p_retrieved_at,p_media,'1.0.0',p_body)
    ON CONFLICT (source_profile,body_sha256) DO NOTHING;
    SELECT capture_id,retrieved_at INTO STRICT saved_id,saved_at
    FROM investment_os_internal.br_bronze_capture_v1
    WHERE source_profile='US_TREASURY_STATIC'
      AND body_sha256=encode(sha256(p_body),'hex') AND body=p_body;
    IF saved_at > p_retrieved_at THEN RAISE EXCEPTION 'TREASURY_CAPTURE_OUT_OF_ORDER'; END IF;
    RETURN saved_id;
END;
$function$;
REVOKE ALL ON FUNCTION investment_os_internal.br_bronze_treasury_capture_snapshot_v1(bytea,text,timestamptz)
    FROM PUBLIC, anon, authenticated, service_role;
