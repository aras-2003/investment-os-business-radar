-- Capture v2: preserve actual observation time inside the current transaction.
CREATE OR REPLACE FUNCTION investment_os_internal.br_bronze_bls_capture_current_v1(
    p_body bytea, p_media text, p_retrieved_at timestamptz, p_period date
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
    IF p_body IS NULL OR octet_length(p_body) NOT BETWEEN 100 AND 200000
       OR p_media IS DISTINCT FROM 'application/json'
       OR p_retrieved_at IS NULL OR p_retrieved_at > clock_timestamp()
       OR p_period IS NULL OR p_period > (p_retrieved_at AT TIME ZONE 'UTC')::date THEN
        RAISE EXCEPTION 'BLS_CAPTURE_INPUT';
    END IF;
    parsed := investment_os_internal.br_bronze_bls_parse_current_v1(
        convert_from(p_body,'UTF8'),p_period);
    IF jsonb_array_length(parsed) IS DISTINCT FROM 7 THEN
        RAISE EXCEPTION 'BLS_CAPTURE_PARSER';
    END IF;
    INSERT INTO investment_os_internal.br_bronze_capture_v1
        (source_profile,source_url,retrieved_at,recorded_at,media_type,parser_version,body)
    VALUES ('BLS_EMP_CURRENT_V1','https://api.bls.gov/publicAPI/v1/timeseries/data/',
        p_retrieved_at,clock_timestamp(),p_media,'1.0.0',p_body)
    ON CONFLICT (source_profile,body_sha256) DO NOTHING;
    SELECT capture_id,retrieved_at INTO STRICT saved_id,saved_at
    FROM investment_os_internal.br_bronze_capture_v1
    WHERE source_profile='BLS_EMP_CURRENT_V1'
      AND body_sha256=encode(sha256(p_body),'hex') AND body=p_body;
    IF saved_at > p_retrieved_at THEN RAISE EXCEPTION 'BLS_CAPTURE_OUT_OF_ORDER'; END IF;
    RETURN saved_id;
END;
$function$;
REVOKE ALL ON FUNCTION investment_os_internal.br_bronze_bls_capture_current_v1(bytea,text,timestamptz,date)
    FROM PUBLIC, anon, authenticated, service_role;
