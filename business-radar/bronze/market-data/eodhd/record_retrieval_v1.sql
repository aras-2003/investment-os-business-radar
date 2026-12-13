-- Source validation adapter for the common event linker, after independently validating
-- response identity, reservation, original bytes and exact retrieval timestamp.
-- Execution state/metadata alone does not prove that the claimed transport occurred.
CREATE FUNCTION investment_os_internal.br_eodhd_record_retrieval_v1(
    p_execution_id uuid,
    p_symbol text,
    p_from date,
    p_to date,
    p_retrieved_at timestamptz,
    p_body_sha256 text
)
RETURNS integer
LANGUAGE plpgsql
VOLATILE
SECURITY INVOKER
SET search_path = ''
SET DateStyle = 'ISO, YMD'
SET TimeZone = 'UTC'
AS $function$
DECLARE
    e record;
BEGIN
    IF p_execution_id IS NULL OR p_symbol IS NULL OR p_symbol !~ '^[A-Z0-9]+[.](LSE|WAR)$'
        OR p_from IS NULL OR p_to IS NULL OR NOT isfinite(p_from) OR NOT isfinite(p_to)
        OR p_to-p_from<>364 OR p_retrieved_at IS NULL OR NOT isfinite(p_retrieved_at)
        OR p_to<>(p_retrieved_at AT TIME ZONE 'UTC')::date-1 OR p_body_sha256 IS NULL
        OR p_body_sha256 !~ '^[a-f0-9]{64}$' THEN RAISE EXCEPTION 'EODHD_RETRIEVAL_INPUT'; END IF;
    SELECT c.capture_id,x.request_id INTO STRICT e
    FROM investment_os_internal.br_control_execution_v1 x
    JOIN investment_os_internal.br_bronze_capture_v1 c ON c.capture_id=x.result_ref
    WHERE x.execution_id=p_execution_id AND x.state='SUCCEEDED' AND x.transport_kind='EDGE_CLAIM'
        AND x.request_id>0 AND x.claimed_at IS NOT NULL AND x.reason IS NULL AND x.finished_at<=clock_timestamp()
        AND p_retrieved_at BETWEEN x.claimed_at AND least(x.finished_at,x.expires_at)
        AND c.source_profile='EODHD_CURRENT_EOD_V1'
        AND c.source_url='https://eodhd.com/api/eod/'||p_symbol||'?from='||p_from::text
            ||'&to='||p_to::text||'&period=d&order=a&fmt=json'
        AND c.media_type='application/json' AND c.parser_version='1.0.0'
        AND c.retrieved_at<=p_retrieved_at AND c.recorded_at<=x.finished_at
        AND c.body_sha256=p_body_sha256 AND encode(sha256(c.body),'hex')=p_body_sha256;
    RETURN investment_os_internal.br_bronze_record_retrieval_event_v1(
        p_execution_id,e.request_id,e.capture_id,p_body_sha256,p_retrieved_at);
END;
$function$;
REVOKE ALL ON FUNCTION investment_os_internal.br_eodhd_record_retrieval_v1(
    uuid,text,date,date,timestamptz,text
) FROM PUBLIC, anon, authenticated, service_role;
