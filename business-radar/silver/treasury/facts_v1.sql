-- Read-only Treasury Silver evidence, bound to one successful execution.
CREATE FUNCTION investment_os_internal.br_silver_treasury_facts_v1(
    p_execution_id uuid,
    p_as_of timestamptz
)
RETURNS jsonb
LANGUAGE plpgsql
STABLE
SECURITY INVOKER
SET search_path = ''
AS $function$
DECLARE
    capture record;
    parsed jsonb;
    facts jsonb;
BEGIN
    IF p_execution_id IS NULL OR p_as_of IS NULL OR NOT isfinite(p_as_of) THEN
        RAISE EXCEPTION 'TREASURY_SILVER_INPUT';
    END IF;
    SELECT c.capture_id,c.source_profile,c.source_url,c.parser_version,c.body,c.body_sha256,
        c.retrieved_at,c.recorded_at,e.finished_at
    INTO capture
    FROM investment_os_internal.br_control_execution_v1 e
    JOIN investment_os_internal.br_bronze_capture_v1 c ON c.capture_id=e.result_ref
    WHERE e.execution_id=p_execution_id AND e.process_id='B.TREASURY.CAPTURE.001'
        AND e.transport_kind='EDGE_CLAIM' AND e.state='SUCCEEDED'
        AND e.claimed_at IS NOT NULL AND e.reason IS NULL AND e.finished_at<=p_as_of
        AND c.source_profile='US_TREASURY_STATIC'
        AND c.source_url='https://home.treasury.gov/sites/default/files/interest-rates/yield.xml'
        AND c.parser_version='1.0.0' AND c.media_type IN ('application/xml','text/xml')
        AND octet_length(c.body) BETWEEN 1 AND 65536
        AND c.retrieved_at<=c.recorded_at AND c.recorded_at<=p_as_of
        AND c.retrieved_at<=e.finished_at
        AND c.body_sha256=encode(sha256(c.body),'hex');
    IF NOT FOUND THEN RAISE EXCEPTION 'TREASURY_SILVER_EVIDENCE'; END IF;
    parsed:=investment_os_internal.br_bronze_treasury_parse_snapshot_v1(
        convert_from(capture.body,'UTF8'),(capture.retrieved_at AT TIME ZONE 'UTC')::date);
    SELECT jsonb_agg(jsonb_build_object(
        'observation_date',(j->>'date')::date,
        'source_series_code',v.field,'comparison_code',v.code,
        'observed_value',(j->>v.field)::numeric,'unit','PERCENT')
        ORDER BY (j->>'date')::date,v.ord)
    INTO facts
    FROM jsonb_array_elements(parsed->'rows') j
    CROSS JOIN (VALUES
        (1,'BC_3MONTH','DR_RAW_TSY_3M'),(2,'BC_2YEAR','DR_RAW_TSY_2Y'),
        (3,'BC_10YEAR','DR_RAW_TSY_10Y'),(4,'BC_30YEAR','DR_RAW_TSY_30Y')
    ) v(ord,field,code);
    RETURN jsonb_build_object(
        'contract','treasury_silver_facts_v1','execution_id',p_execution_id,
        'capture_id',capture.capture_id,'capture_sha256',capture.body_sha256,
        'source_profile',capture.source_profile,'source_url',capture.source_url,
        'parser_version',capture.parser_version,
        'retrieved_at',to_char(capture.retrieved_at AT TIME ZONE 'UTC','YYYY-MM-DD"T"HH24:MI:SS.US"Z"'),
        'recorded_at',to_char(capture.recorded_at AT TIME ZONE 'UTC','YYYY-MM-DD"T"HH24:MI:SS.US"Z"'),
        'available_at',to_char(greatest(capture.recorded_at,capture.finished_at) AT TIME ZONE 'UTC',
            'YYYY-MM-DD"T"HH24:MI:SS.US"Z"'),
        'published_at',NULL,'timestamp_basis','CURRENT_SNAPSHOT_PUBLICATION_UNKNOWN',
        'point_in_time_certified',false,'canonical_ingest_authorized',false,'facts',facts);
END;
$function$;
REVOKE ALL ON FUNCTION investment_os_internal.br_silver_treasury_facts_v1(uuid,timestamptz)
    FROM PUBLIC, anon, authenticated, service_role;
