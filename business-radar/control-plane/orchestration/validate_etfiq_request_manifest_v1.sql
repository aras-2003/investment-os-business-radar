-- Pure validation of a reserved ETFIQ dispatch manifest and request identity.
CREATE FUNCTION investment_os_internal.br_etfiq_validate_request_manifest_v1(
    p_dispatched_at timestamptz,p_slot_at timestamptz,p_as_of timestamptz,
    p_requests jsonb,p_due_ids bigint[],p_original_due_ids bigint[],p_request_id bigint
) RETURNS jsonb
LANGUAGE plpgsql IMMUTABLE SECURITY INVOKER SET search_path=''
SET DateStyle='ISO, YMD' SET TimeZone='UTC'
AS $function$
DECLARE
    req jsonb;
BEGIN
    IF p_as_of IS NULL OR NOT isfinite(p_as_of) OR p_request_id IS NULL OR p_request_id<=0
    THEN RAISE EXCEPTION 'ETFIQ_TRANSPORT_INPUT'; END IF;
    IF p_dispatched_at IS NULL OR p_slot_at>p_dispatched_at OR p_dispatched_at>p_as_of
        OR jsonb_typeof(p_requests) IS DISTINCT FROM 'array'
        OR jsonb_array_length(p_requests) NOT BETWEEN 1 AND 4
        OR coalesce(cardinality(p_due_ids),0) NOT BETWEEN 1 AND 512
        OR array_position(p_due_ids,NULL) IS NOT NULL
        OR (SELECT count(DISTINCT id) FROM unnest(p_due_ids) id)<>cardinality(p_due_ids)
        OR (p_original_due_ids IS NOT NULL AND p_original_due_ids IS DISTINCT FROM p_due_ids)
    THEN RAISE EXCEPTION 'ETFIQ_TRANSPORT_DISPATCH'; END IF;
    IF EXISTS (
        SELECT 1 FROM jsonb_array_elements(p_requests) j
        WHERE jsonb_typeof(j) IS DISTINCT FROM 'object'
            OR coalesce(j->>'request_id','') !~ '^[1-9][0-9]*$'
            OR j->>'url' IS DISTINCT FROM CASE j->>'kind'
                WHEN 'SECTOR' THEN 'https://etfiq.com/markets/sectors/'
                WHEN 'VOO' THEN 'https://etfiq.com/markets/'
                WHEN 'RSP' THEN 'https://etfiq.com/funds/rsp/technical/'
                WHEN 'SPY' THEN 'https://etfiq.com/funds/spy/technical/' END
            OR j->>'kind' IS NULL OR j->>'kind' NOT IN ('SECTOR','VOO','RSP','SPY')
    ) OR (SELECT count(DISTINCT j->>'kind') FROM jsonb_array_elements(p_requests) j)
        <>jsonb_array_length(p_requests)
        OR (SELECT count(DISTINCT j->>'request_id') FROM jsonb_array_elements(p_requests) j)
        <>jsonb_array_length(p_requests)
    THEN RAISE EXCEPTION 'ETFIQ_TRANSPORT_REQUESTS'; END IF;
    SELECT j INTO STRICT req FROM jsonb_array_elements(p_requests) j
    WHERE (j->>'request_id')::bigint=p_request_id;
    RETURN req;
END;
$function$;
REVOKE ALL ON FUNCTION investment_os_internal.br_etfiq_validate_request_manifest_v1(
    timestamptz,timestamptz,timestamptz,jsonb,bigint[],bigint[],bigint)
    FROM PUBLIC, anon, authenticated, service_role;
