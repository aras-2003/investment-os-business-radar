-- Dated DOL Gold context. No canonical ingestion, scoring or PIT certification.
CREATE FUNCTION investment_os_internal.br_gold_dol_history_context_v1(
    p_as_of timestamptz
)
RETURNS TABLE (
    observation_date date,
    metric_code text,
    value numeric,
    unit text,
    status text,
    current_ma4 integer,
    previous_ma4 integer,
    lineage jsonb,
    as_of timestamptz,
    point_in_time_certified boolean,
    included_in_mss boolean
)
LANGUAGE sql STABLE SECURITY INVOKER
SET search_path = ''
AS $function$
    WITH eligible AS MATERIALIZED (
        SELECT s.observation_date, s.observed_value, s.capture_id,
            s.published_at, b.retrieved_at, b.body_sha256
        FROM investment_os_internal.br_dol_history_silver_v1 AS s
        JOIN investment_os_internal.br_bronze_capture_v1 AS b
            USING (capture_id)
        WHERE pg_catalog.isfinite(p_as_of)
            AND s.indicator_code = 'DR_RAW_CLAIMS_MA4'
            AND s.scope = 'DOL_DATED_HISTORY_RESEARCH_ONLY'
            AND s.unit = 'PERSONS'
            AND NOT s.point_in_time_certified
            AND NOT s.canonical_ingest_authorized
            AND b.source_profile = 'DOL_CLAIMS_HISTORY_PDF_V1'
            AND s.published_at <= p_as_of
            AND b.retrieved_at <= p_as_of
    ), ranked AS (
        SELECT *, dense_rank() OVER (
            PARTITION BY observation_date ORDER BY published_at DESC
        ) AS edition_rank
        FROM eligible
    ), latest AS (
        SELECT *, count(*) OVER (
            PARTITION BY observation_date
        ) AS edition_count
        FROM ranked
        WHERE edition_rank = 1
    ), unique_editions AS (
        SELECT * FROM latest WHERE edition_count = 1
    )
    SELECT d.observation_date, 'claims_ma4_change4w'::text,
        100 * (a.observed_value::numeric / nullif(b.observed_value, 0) - 1),
        'PERCENT'::text,
        CASE WHEN a.capture_id IS NULL THEN 'AMBIGUOUS_CURRENT_EDITION'
            WHEN b.capture_id IS NOT NULL THEN 'AVAILABLE_HISTORY_NONCANONICAL'
            ELSE 'NO_UNIQUE_EXACT_28_DAY_COMPARATOR' END,
        a.observed_value, b.observed_value,
        pg_catalog.jsonb_build_object(
            'current', CASE WHEN a.capture_id IS NOT NULL THEN pg_catalog.jsonb_build_object(
                'date', a.observation_date, 'value', a.observed_value,
                'capture_id', a.capture_id, 'sha256', a.body_sha256,
                'published_at', a.published_at, 'retrieved_at', a.retrieved_at
            ) ELSE NULL END,
            'previous', CASE WHEN b.capture_id IS NOT NULL THEN
                pg_catalog.jsonb_build_object(
                    'date', b.observation_date, 'value', b.observed_value,
                    'capture_id', b.capture_id, 'sha256', b.body_sha256,
                    'published_at', b.published_at, 'retrieved_at', b.retrieved_at
                ) ELSE NULL END
        ),
        p_as_of, false, false
    FROM (SELECT DISTINCT observation_date FROM eligible) AS d
    LEFT JOIN unique_editions AS a ON a.observation_date = d.observation_date
    LEFT JOIN unique_editions AS b ON b.observation_date = d.observation_date - 28
    ORDER BY d.observation_date;
$function$;
REVOKE ALL ON FUNCTION investment_os_internal.br_gold_dol_history_context_v1(timestamptz)
    FROM PUBLIC, anon, authenticated, service_role;
