-- Candidate low-level event linker. Only a source-qualified private finalizer
-- may call it after verifying the actual transport and authorization.
-- Proposed DIRECT_ETFIQ_PAGE transport is NOT currently admitted.
CREATE FUNCTION investment_os_internal.br_bronze_record_retrieval_event_v1(
    p_execution_id uuid,
    p_request_id bigint,
    p_capture_id uuid,
    p_response_sha256 text,
    p_retrieved_at timestamptz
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
    c record;
    prior record;
    basis text;
    stamp timestamptz;
BEGIN
    IF p_execution_id IS NULL OR p_request_id IS NULL OR p_request_id <= 0
        OR p_capture_id IS NULL OR p_response_sha256 IS NULL OR p_response_sha256 !~ '^[a-f0-9]{64}$'
        OR p_retrieved_at IS NULL OR NOT isfinite(p_retrieved_at)
    THEN RAISE EXCEPTION 'RETRIEVAL_EVENT_INPUT'; END IF;
    SELECT * INTO STRICT e FROM investment_os_internal.br_control_execution_v1
    WHERE execution_id=p_execution_id FOR UPDATE;
    stamp := clock_timestamp();
    SELECT * INTO STRICT c FROM investment_os_internal.br_bronze_capture_v1
    WHERE capture_id=p_capture_id;
    IF e.request_id IS DISTINCT FROM p_request_id OR e.reason IS NOT NULL
        OR e.state NOT IN ('REQUESTED','SUCCEEDED')
        OR p_retrieved_at NOT BETWEEN e.requested_at AND least(e.expires_at,stamp)
        OR c.retrieved_at > p_retrieved_at OR c.recorded_at > stamp
        OR c.body_sha256 IS DISTINCT FROM encode(sha256(c.body),'hex')
    THEN RAISE EXCEPTION 'RETRIEVAL_EVENT_IDENTITY'; END IF;
    IF c.source_profile='EODHD_CURRENT_EOD_V1'
        AND c.media_type='application/json' AND c.parser_version='1.0.0'
        AND e.transport_kind='EDGE_CLAIM' AND e.state='SUCCEEDED'
        AND e.result_ref=p_capture_id AND e.claimed_at IS NOT NULL
        AND p_retrieved_at BETWEEN e.claimed_at AND e.finished_at
        AND c.recorded_at<=e.finished_at AND e.finished_at<=stamp
        AND c.body_sha256=p_response_sha256
    THEN basis:='ORIGINAL_HTTP_BYTES';
    ELSIF c.source_profile='ETFIQ_COMPUTED_PAGE_V1'
        AND c.media_type='application/vnd.br.etfiq-computed+json' AND c.parser_version='1.0.0'
        AND e.transport_kind='DIRECT_ETFIQ_PAGE'
        AND c.source_url=(CASE e.process_id
            WHEN 'B.ETFIQ.SECTOR.001' THEN 'https://etfiq.com/markets/sectors/'
            WHEN 'B.ETFIQ.VOO.001' THEN 'https://etfiq.com/markets/'
            WHEN 'B.ETFIQ.RSP_IVV.001' THEN 'https://etfiq.com/funds/rsp/technical/'
            WHEN 'B.ETFIQ.SPY.001' THEN 'https://etfiq.com/funds/spy/technical/'
            ELSE NULL END)
        AND (e.state='REQUESTED' OR (e.result_ref=p_capture_id
            AND p_retrieved_at<=e.finished_at AND c.recorded_at<=e.finished_at
            AND e.finished_at<=stamp))
    THEN basis:='DECODED_HTTP_TEXT_UTF8';
    ELSE RAISE EXCEPTION 'RETRIEVAL_EVENT_PROFILE'; END IF;

    SELECT * INTO prior FROM investment_os_internal.br_bronze_retrieval_event_v1
    WHERE execution_id=p_execution_id;
    IF FOUND THEN
        IF prior.control_request_id IS DISTINCT FROM p_request_id
            OR prior.capture_id IS DISTINCT FROM p_capture_id
            OR prior.response_sha256 IS DISTINCT FROM p_response_sha256
            OR prior.response_hash_basis IS DISTINCT FROM basis
            OR prior.retrieved_at IS DISTINCT FROM p_retrieved_at
        THEN RAISE EXCEPTION 'RETRIEVAL_EVENT_CONFLICT'; END IF;
        IF basis='DECODED_HTTP_TEXT_UTF8' AND e.state='SUCCEEDED' AND prior.recorded_at>e.finished_at
        THEN RAISE EXCEPTION 'RETRIEVAL_EVENT_TERMINAL_TIME'; END IF;
        RETURN 0;
    END IF;
    IF basis='DECODED_HTTP_TEXT_UTF8' AND e.state<>'REQUESTED'
    THEN RAISE EXCEPTION 'RETRIEVAL_EVENT_TERMINAL'; END IF;
    INSERT INTO investment_os_internal.br_bronze_retrieval_event_v1(
        execution_id,control_request_id,capture_id,response_sha256,response_hash_basis,retrieved_at,recorded_at
    ) VALUES(p_execution_id,p_request_id,p_capture_id,p_response_sha256,basis,p_retrieved_at,stamp);
    RETURN 1;
END;
$function$;
REVOKE ALL ON FUNCTION investment_os_internal.br_bronze_record_retrieval_event_v1(
    uuid,bigint,uuid,text,timestamptz
) FROM PUBLIC, anon, authenticated, service_role;
