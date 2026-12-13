CREATE FUNCTION investment_os_internal.br_silver_etfiq_bind_capture_v1(
    p_capture_id uuid,
    p_request_id bigint,
    p_retrieved_at timestamptz,
    p_as_of timestamptz,
    p_envelope jsonb,
    p_targets jsonb
)
RETURNS jsonb
LANGUAGE plpgsql
IMMUTABLE
SECURITY INVOKER
SET search_path = ''
AS $function$
DECLARE
    verified jsonb;
    projections jsonb;
    result jsonb;
BEGIN
    IF p_capture_id IS NULL OR p_request_id IS NULL OR p_request_id <= 0
        OR p_retrieved_at IS NULL OR p_as_of IS NULL
        OR NOT isfinite(p_retrieved_at) OR NOT isfinite(p_as_of)
        OR p_retrieved_at > p_as_of
        OR jsonb_typeof(p_envelope) IS DISTINCT FROM 'object'
        OR jsonb_typeof(p_targets) IS DISTINCT FROM 'array'
    THEN RAISE EXCEPTION 'ETFIQ_BIND_INPUT'; END IF;
    IF jsonb_array_length(p_targets) > 512
        OR octet_length(p_targets::text) > 262144
    THEN RAISE EXCEPTION 'ETFIQ_BIND_TARGET_BUDGET'; END IF;

    verified := investment_os_internal.br_bronze_etfiq_computed_capture_v1(
        p_envelope->>'source_url', p_envelope->>'response_sha256', p_envelope->'rows'
    );
    IF verified IS DISTINCT FROM p_envelope
    THEN RAISE EXCEPTION 'ETFIQ_BIND_ENVELOPE_MISMATCH'; END IF;

    IF EXISTS (
        SELECT 1
        FROM jsonb_array_elements(p_targets) AS t(j)
        WHERE jsonb_typeof(j) IS DISTINCT FROM 'object'
            OR coalesce(j->>'occurrence_id', '') !~ '^[1-9][0-9]*$'
            OR coalesce(j->>'indicator_code', '') = ''
            OR coalesce(j->>'source_date', '') !~ '^[0-9]{4}-[0-9]{2}-[0-9]{2}$'
            OR j->>'source_group' IS DISTINCT FROM 'ETFIQ_COMPUTED'
            OR j->>'source_provider' IS DISTINCT FROM 'ETFIQ computed metrics'
            OR j->>'status' IS NULL OR j->>'status' NOT IN ('DUE', 'RETRY_DUE')
            OR coalesce(j->>'next_check_at', '') !~ (
                '^[0-9]{4}-[0-9]{2}-[0-9]{2}[ T][0-9]{2}:[0-9]{2}:[0-9]{2}'
                || '([.][0-9]{1,6})?(Z|[+-][0-9]{2}(:[0-9]{2})?)$'
            )
            OR NOT isfinite((j->>'next_check_at')::timestamptz)
            OR (j->>'next_check_at')::timestamptz > p_as_of
            OR (j->>'source_date')::date > (p_as_of AT TIME ZONE 'America/New_York')::date
            OR j->'expected_dates' IS DISTINCT FROM jsonb_build_array(j->>'source_date')
    ) OR (
        SELECT count(DISTINCT (j->>'occurrence_id')::bigint)
        FROM jsonb_array_elements(p_targets) AS t(j)
    ) <> jsonb_array_length(p_targets) OR (
        SELECT count(DISTINCT (j->>'indicator_code', j->>'source_date'))
        FROM jsonb_array_elements(p_targets) AS t(j)
    ) <> jsonb_array_length(p_targets)
    THEN RAISE EXCEPTION 'ETFIQ_BIND_TARGET_INVALID'; END IF;

    projections := investment_os_internal.br_silver_etfiq_project_v1(
        verified->'rows', (p_retrieved_at AT TIME ZONE 'America/New_York')::date
    );
    WITH observed AS (
        SELECT j, j->>'indicator_code' AS code, j->>'observation_date' AS vintage
        FROM jsonb_array_elements(projections) AS t(j)
    ), target AS (
        SELECT j, j->>'indicator_code' AS code, j->>'source_date' AS vintage
        FROM jsonb_array_elements(p_targets) AS t(j)
    ), bound AS (
        SELECT DISTINCT ON (o.code) o.j AS projection, t.j AS target
        FROM observed o JOIN target t ON t.code = o.code
        ORDER BY o.code, (o.vintage = t.vintage) DESC, t.vintage DESC
    )
    SELECT coalesce(jsonb_agg(jsonb_build_object(
        'indicator_code', projection->>'indicator_code',
        'occurrence_id', (target->>'occurrence_id')::bigint,
        'expected_date', target->>'source_date',
        'observed_date', projection->>'observation_date',
        'status', CASE
            WHEN target->>'source_date' <> projection->>'observation_date' THEN 'STALE_VINTAGE'
            WHEN projection->>'status' = 'PERCENT_NOT_PUBLISHED' THEN 'PERCENT_NOT_PUBLISHED'
            ELSE 'EXACT_VINTAGE'
        END,
        'projection', CASE
            WHEN target->>'source_date' = projection->>'observation_date'
                AND projection->>'status' = 'PROJECTED' THEN projection
        END,
        'lineage', jsonb_build_object(
            'capture_id', p_capture_id,
            'request_id', p_request_id,
            'retrieved_at_utc', p_retrieved_at AT TIME ZONE 'UTC',
            'response_sha256', verified->>'response_sha256',
            'projection_sha256', verified->>'projection_sha256',
            'source_url', verified->>'source_url',
            'capture_contract', verified->>'contract'
        )
    ) ORDER BY projection->>'indicator_code'), '[]'::jsonb) INTO result
    FROM bound;
    RETURN result;
END;
$function$;

REVOKE ALL ON FUNCTION investment_os_internal.br_silver_etfiq_bind_capture_v1(
    uuid, bigint, timestamptz, timestamptz, jsonb, jsonb
) FROM PUBLIC, anon, authenticated, service_role;
