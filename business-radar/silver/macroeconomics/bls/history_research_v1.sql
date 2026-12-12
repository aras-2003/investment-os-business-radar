-- BLS latest-vintage research only; no canonical observations or runtime grants.
CREATE VIEW investment_os_internal.br_bls_history_silver_v1
WITH (security_invoker = true) AS
WITH captures AS (
    SELECT capture_id,body_sha256,retrieved_at,convert_from(body,'UTF8')::jsonb AS j
    FROM investment_os_internal.br_bronze_capture_v1
    WHERE source_profile='BLS_EMP_HISTORY_V1' AND body_sha256 IN (__HASHES__)
), raw AS (
    SELECT s->>'seriesID' AS series,
        (make_date((d->>'year')::int,substring(d->>'period' FROM 2)::int,1)
         +interval '1 month - 1 day')::date AS period,
        (d->>'value')::numeric AS val,body_sha256,capture_id,retrieved_at
    FROM captures
    CROSS JOIN LATERAL jsonb_array_elements(j->'Results'->'series') s
    CROSS JOIN LATERAL jsonb_array_elements(s->'data') d
    WHERE d->>'period' ~ '^M(0[1-9]|1[0-2])$'
      AND d->>'value' ~ '^[0-9]+([.][0-9]+)?$'
), unified AS (
    SELECT series,period,min(val) AS val,
        array_agg(DISTINCT body_sha256 ORDER BY body_sha256) AS hashes,
        array_agg(DISTINCT capture_id ORDER BY capture_id) AS ids,
        max(retrieved_at) AS retrieved_at
    FROM raw GROUP BY series,period HAVING count(DISTINCT val)=1
), pay AS (
    SELECT period,val,val-lag(val) OVER (ORDER BY period) AS change,hashes,ids,retrieved_at,
        lag(hashes) OVER (ORDER BY period) AS prior_hashes,
        lag(ids) OVER (ORDER BY period) AS prior_ids,
        lag(period) OVER (ORDER BY period) AS prior_period
    FROM unified WHERE series='CES0000000001'
), facts AS (
    SELECT 'DR_RAW_PAYROLL_LEVEL' AS indicator_code,period AS observation_date,
        val AS observed_value,'THOUSAND_PERSONS' AS unit,'CES0000000001' AS source_series_code,
        hashes,ids,retrieved_at FROM pay
    UNION ALL SELECT 'DR_RAW_PAYROLL_CHANGE',period,change,'THOUSAND_PERSONS','CES0000000001',
        ARRAY(SELECT DISTINCT x FROM unnest(hashes||prior_hashes) x ORDER BY x),
        ARRAY(SELECT DISTINCT x FROM unnest(ids||prior_ids) x ORDER BY x),retrieved_at
        FROM pay WHERE prior_period=(date_trunc('month',period::timestamp)-interval '1 day')::date
    UNION ALL SELECT 'DR_RAW_UNEMP_RATE',period,val,'PERCENT','LNS14000000',
        hashes,ids,retrieved_at FROM unified WHERE series='LNS14000000'
)
SELECT indicator_code,observation_date,observed_value,unit,source_series_code,
    'BLS public API v1'::text AS source_provider,
    'https://api.bls.gov/publicAPI/v1/timeseries/data/'::text AS source_url,
    NULL::timestamptz AS published_at,retrieved_at,hashes AS capture_sha256,ids AS capture_ids,
    'BLS_LATEST_VINTAGE_RESEARCH_ONLY'::text AS scope,
    false AS point_in_time_certified,false AS canonical_ingest_authorized
FROM facts WHERE observation_date BETWEEN DATE '2000-01-31' AND DATE '2026-11-30';
REVOKE ALL ON investment_os_internal.br_bls_history_silver_v1 FROM PUBLIC, anon, authenticated, service_role;
