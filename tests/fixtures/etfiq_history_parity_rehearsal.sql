-- Isolated parity rehearsal; not a deployable migration or a production writer.
-- Before loading, create a temporary etfiq_hist_input table:
--   rows jsonb, expected jsonb, retrieved timestamptz, ON COMMIT DROP.
-- Insert one privately retained legacy computed batch and canonical projections
-- (metadata excluding capture_batch/capture_method; no status field).
-- Install the exact capture/project candidates in pg_temp in the same session.
-- Original response digests are NOT available; the fixture hash is synthetic.
CREATE TEMP TABLE etfiq_hist_result (result jsonb) ON COMMIT DROP;

WITH pages AS (
    SELECT r->>'source_url' AS url, jsonb_agg(r) AS rows
    FROM etfiq_hist_input i
    CROSS JOIN LATERAL jsonb_array_elements(i.rows) AS t(r)
    GROUP BY 1
), envelopes AS MATERIALIZED (
    SELECT pg_temp.br_bronze_etfiq_computed_capture_v1(url, repeat('a',64), rows) AS env
    FROM pages
), observed AS MATERIALIZED (
    SELECT j - 'status' AS j
    FROM envelopes e CROSS JOIN etfiq_hist_input i
    CROSS JOIN LATERAL jsonb_array_elements(pg_temp.br_silver_etfiq_project_v1(
        e.env->'rows', (i.retrieved AT TIME ZONE 'America/New_York')::date
    )) AS t(j)
), expected AS (
    SELECT j FROM etfiq_hist_input i
    CROSS JOIN LATERAL jsonb_array_elements(i.expected) AS t(j)
)
INSERT INTO etfiq_hist_result
SELECT jsonb_build_object(
    'pages', (SELECT count(*) FROM envelopes),
    'envelope_bytes', (SELECT sum(octet_length(env::text)) FROM envelopes),
    'actual', (SELECT count(*) FROM observed),
    'expected', (SELECT count(*) FROM expected),
    'match', (SELECT count(*) FROM observed o JOIN expected e ON o.j = e.j),
    'extra', (SELECT count(*) FROM (SELECT j FROM observed EXCEPT SELECT j FROM expected) x),
    'missing', (SELECT count(*) FROM (SELECT j FROM expected EXCEPT SELECT j FROM observed) x),
    'keys', (SELECT count(DISTINCT (j->>'indicator_code', j->>'observation_date')) FROM observed)
);

DO $test$
DECLARE
    r jsonb;
BEGIN
    SELECT result INTO STRICT r FROM etfiq_hist_result;
    IF (r->>'expected')::integer NOT BETWEEN 1 AND 61
        OR r->>'actual' IS DISTINCT FROM r->>'expected'
        OR r->>'match' IS DISTINCT FROM r->>'expected'
        OR r->>'keys' IS DISTINCT FROM r->>'expected'
        OR r->>'extra' IS DISTINCT FROM '0'
        OR r->>'missing' IS DISTINCT FROM '0'
    THEN RAISE EXCEPTION 'ETFIQ_HISTORY_PARITY_FAILED'; END IF;
END;
$test$;

SELECT result FROM etfiq_hist_result;
