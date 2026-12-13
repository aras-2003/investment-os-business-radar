-- Non-admitted source-local candidate. Trusted finalizer owns target authority.
-- Read actual event metadata, not caller-supplied response digest/retrieval time.
CREATE FUNCTION investment_os_internal.br_silver_etfiq_bind_event_v1(
    p_execution_id uuid,
    p_as_of timestamptz,
    p_targets jsonb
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
    e record;
    envelope jsonb;
BEGIN
    IF p_execution_id IS NULL OR p_as_of IS NULL OR NOT isfinite(p_as_of)
    THEN RAISE EXCEPTION 'ETFIQ_EVENT_INPUT'; END IF;
    SELECT r.capture_id,r.control_request_id,r.response_sha256,r.retrieved_at
    INTO STRICT e
    FROM investment_os_internal.br_bronze_retrieval_event_v1 r
    JOIN investment_os_internal.br_control_execution_v1 x USING(execution_id)
    JOIN investment_os_internal.br_bronze_capture_v1 b USING(capture_id)
    WHERE r.execution_id=p_execution_id
        AND r.control_request_id=x.request_id
        AND r.response_hash_basis='DECODED_HTTP_TEXT_UTF8'
        AND b.source_profile='ETFIQ_COMPUTED_PAGE_V1'
        AND x.transport_kind='DIRECT_ETFIQ_PAGE'
        AND x.state IN ('REQUESTED','SUCCEEDED') AND x.reason IS NULL
        AND r.retrieved_at BETWEEN x.requested_at AND x.expires_at
        AND r.recorded_at<=p_as_of
        AND (x.state='REQUESTED' OR x.finished_at<=p_as_of);
    envelope := investment_os_internal.br_bronze_etfiq_read_computed_v1(
        e.capture_id,e.response_sha256,e.retrieved_at,p_as_of
    );
    RETURN investment_os_internal.br_silver_etfiq_bind_capture_v1(
        e.capture_id,e.control_request_id,e.retrieved_at,p_as_of,envelope,p_targets
    );
END;
$function$;
REVOKE ALL ON FUNCTION investment_os_internal.br_silver_etfiq_bind_event_v1(uuid,timestamptz,jsonb)
    FROM PUBLIC, anon, authenticated, service_role;
