-- Private candidate for the trusted P07 finalizer only, after independently validating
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
    existing record;
    inserted integer;
BEGIN
    IF p_execution_id IS NULL OR p_symbol IS NULL OR p_symbol !~ '^[A-Z0-9]+[.](LSE|WAR)$'
        OR p_from IS NULL OR p_to IS NULL OR p_to-p_from<>364 OR p_retrieved_at IS NULL
        OR p_to<>(p_retrieved_at AT TIME ZONE 'UTC')::date-1 OR p_body_sha256 IS NULL
        OR p_body_sha256 !~ '^[a-f0-9]{64}$' THEN RAISE EXCEPTION 'EODHD_RETRIEVAL_INPUT'; END IF;
    PERFORM pg_advisory_xact_lock(hashtextextended('br_eodhd_retrieval:'||p_execution_id::text,0));
    SELECT c.capture_id INTO STRICT e
    FROM investment_os_internal.br_control_execution_v1 x
    JOIN investment_os_internal.br_bronze_capture_v1 c ON c.capture_id=x.result_ref
    WHERE x.execution_id=p_execution_id AND x.state='SUCCEEDED' AND x.transport_kind='EDGE_CLAIM'
        AND x.claimed_at IS NOT NULL AND x.reason IS NULL AND x.finished_at<=clock_timestamp()
        AND p_retrieved_at BETWEEN x.claimed_at AND least(x.finished_at,x.expires_at)
        AND c.source_profile='EODHD_CURRENT_EOD_V1'
        AND c.source_url='https://eodhd.com/api/eod/'||p_symbol||'?from='||p_from::text
            ||'&to='||p_to::text||'&period=d&order=a&fmt=json'
        AND c.media_type='application/json' AND c.parser_version='1.0.0'
        AND c.retrieved_at<=p_retrieved_at AND c.recorded_at<=x.finished_at
        AND c.body_sha256=p_body_sha256 AND encode(sha256(c.body),'hex')=p_body_sha256;
    INSERT INTO investment_os_internal.br_eodhd_current_retrieval_v1(
        execution_id,capture_id,provider_symbol,window_start,window_end,retrieved_at,body_sha256
    ) VALUES(p_execution_id,e.capture_id,p_symbol,p_from,p_to,p_retrieved_at,p_body_sha256)
    ON CONFLICT(execution_id) DO NOTHING;
    GET DIAGNOSTICS inserted=ROW_COUNT;
    SELECT * INTO STRICT existing FROM investment_os_internal.br_eodhd_current_retrieval_v1
    WHERE execution_id=p_execution_id;
    IF existing.capture_id IS DISTINCT FROM e.capture_id
        OR existing.provider_symbol IS DISTINCT FROM p_symbol
        OR existing.window_start IS DISTINCT FROM p_from OR existing.window_end IS DISTINCT FROM p_to
        OR existing.retrieved_at IS DISTINCT FROM p_retrieved_at
        OR existing.body_sha256 IS DISTINCT FROM p_body_sha256 THEN RAISE EXCEPTION 'EODHD_RETRIEVAL_CONFLICT'; END IF;
    RETURN inserted;
END;
$function$;
REVOKE ALL ON FUNCTION investment_os_internal.br_eodhd_record_retrieval_v1(
    uuid,text,date,date,timestamptz,text
) FROM PUBLIC, anon, authenticated, service_role;
