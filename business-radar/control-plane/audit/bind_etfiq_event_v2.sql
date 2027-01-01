-- Non-admitted source-local candidate. Trusted finalizer owns target authority.
-- Read actual event metadata, not caller-supplied response digest/retrieval time.
CREATE OR REPLACE FUNCTION investment_os_internal.br_silver_etfiq_bind_event_v1(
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
    bound jsonb;
    missing jsonb;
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
    bound := investment_os_internal.br_silver_etfiq_bind_capture_v1(
        e.capture_id,e.control_request_id,e.retrieved_at,p_as_of,envelope-'family_errors',p_targets
    );
    -- Only the sector contract permits a wholly missing family (33 price or 22 flow).
    -- The validated capture itself proves absence; do not trust caller error labels.
    IF envelope->>'source_url'='https://etfiq.com/markets/sectors/'
        AND jsonb_array_length(envelope->'rows') IN (22,33) THEN
        WITH candidates AS (
            SELECT DISTINCT ON (t->>'indicator_code') t
            FROM jsonb_array_elements(p_targets) t
            WHERE (t->>'indicator_code') ~ (
                '^DR_EQ_SECTOR_(COMMUNICATIONS|CONSUMER_CYCLICAL|CONSUMER_DEFENSIVE|ENERGY|'
                || 'FINANCIALS|HEALTH_CARE|INDUSTRIALS|MATERIALS|REAL_ESTATE|TECHNOLOGY|UTILITIES)'
                || CASE WHEN jsonb_array_length(envelope->'rows')=33
                    THEN '_(FLOW1M|FLOW3M)$' ELSE '_(TR1W|TR1M|TR3M)$' END
            )
            ORDER BY t->>'indicator_code',t->>'source_date' DESC
        )
        SELECT coalesce(jsonb_agg(jsonb_build_object(
            'indicator_code',t->>'indicator_code','occurrence_id',(t->>'occurrence_id')::bigint,
            'expected_date',t->>'source_date','observed_date',NULL,'status',coalesce(
                envelope#>>ARRAY['family_errors',CASE WHEN jsonb_array_length(envelope->'rows')=33
                    THEN 'FLOW' ELSE 'PRICE' END],'INVALID_SCHEMA'),
            'projection',NULL,'lineage',jsonb_build_object(
                'capture_id',e.capture_id,'request_id',e.control_request_id,
                'retrieved_at_utc',e.retrieved_at AT TIME ZONE 'UTC',
                'response_sha256',envelope->>'response_sha256','projection_sha256',envelope->>'projection_sha256',
                'source_url',envelope->>'source_url','capture_contract',envelope->>'contract'))
            ORDER BY t->>'indicator_code'),'[]'::jsonb) INTO missing FROM candidates;
        bound:=bound||missing;
    END IF;
    RETURN bound;
END;
$function$;
REVOKE ALL ON FUNCTION investment_os_internal.br_silver_etfiq_bind_event_v1(uuid,timestamptz,jsonb)
    FROM PUBLIC, anon, authenticated, service_role;
