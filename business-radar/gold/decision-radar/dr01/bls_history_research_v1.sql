-- Historical research metrics; no current-vintage promotion or canonical scoring.
CREATE VIEW investment_os_internal.br_bls_history_gold_v1
WITH (security_invoker = true) AS
WITH s AS MATERIALIZED (
    SELECT indicator_code,observation_date,observed_value,capture_sha256,capture_ids
    FROM investment_os_internal.br_bls_history_silver_v1
    WHERE scope='BLS_LATEST_VINTAGE_RESEARCH_ONLY'
      AND NOT point_in_time_certified AND NOT canonical_ingest_authorized
), months AS (
    SELECT (m+interval '1 month - 1 day')::date AS observation_date
    FROM generate_series(timestamp '2000-01-01',timestamp '2026-11-01',interval '1 month') m
), metrics(metric_code,indicator_code,required,unit) AS (
    VALUES ('unemployment_rate','DR_RAW_UNEMP_RATE',1,'PERCENT'),
           ('payroll_ma3','DR_RAW_PAYROLL_CHANGE',3,'THOUSAND_PERSONS'),
           ('unemployment_3m_delta','DR_RAW_UNEMP_RATE',6,'PERCENTAGE_POINTS'),
           ('sahm_research','DR_RAW_UNEMP_RATE',15,'PERCENTAGE_POINTS')
), inputs AS (
    SELECT m.observation_date,k.metric_code,k.required,k.unit,
        count(s.observed_value)::integer AS available,
        array_agg(s.observed_value ORDER BY d.day) AS rates,
        jsonb_agg(jsonb_build_object('date',d.day,'value',s.observed_value,
            'capture_sha256',s.capture_sha256,'capture_ids',s.capture_ids)
            ORDER BY d.day) AS lineage,
        array_agg(d.day ORDER BY d.day) FILTER (WHERE s.observed_value IS NULL) AS missing_months
    FROM months m CROSS JOIN metrics k
    CROSS JOIN LATERAL generate_series(0,k.required-1) i
    CROSS JOIN LATERAL (
        SELECT (date_trunc('month',m.observation_date::timestamp)-i*interval '1 month'
            +interval '1 month - 1 day')::date AS day
    ) d
    LEFT JOIN s ON s.indicator_code=k.indicator_code AND s.observation_date=d.day
    GROUP BY m.observation_date,k.metric_code,k.required,k.unit
), calculated AS (
    SELECT *,CASE WHEN available<>required THEN NULL ELSE
        CASE metric_code
            WHEN 'unemployment_rate' THEN rates[1]
            WHEN 'payroll_ma3' THEN (rates[1]+rates[2]+rates[3])/3
            WHEN 'unemployment_3m_delta' THEN
                (rates[4]+rates[5]+rates[6]-rates[1]-rates[2]-rates[3])/3
            WHEN 'sahm_research' THEN (rates[13]+rates[14]+rates[15]
                -(SELECT min(rates[j]+rates[j+1]+rates[j+2])
                  FROM generate_series(1,12) j))/3
        END END AS raw_value
    FROM inputs
)
SELECT metric_code,observation_date,round(raw_value,4) AS value,unit,
    CASE WHEN available=required THEN 'AVAILABLE_RESEARCH_ONLY'
         WHEN observation_date < (date_trunc('month',DATE '2000-01-31')
             +(required-1)*interval '1 month'+interval '1 month - 1 day')::date
         THEN 'INSUFFICIENT_HISTORY' ELSE 'MISSING_MONTHS' END AS status,
    required,available,coalesce(missing_months,ARRAY[]::date[]) AS missing_months,lineage,
    CASE WHEN metric_code='sahm_research' AND raw_value IS NOT NULL
         THEN round(raw_value,4)>=0.5 ELSE NULL END AS sahm_threshold_reached,
    'BLS_LATEST_VINTAGE_RESEARCH_ONLY'::text AS scope,
    false AS point_in_time_certified,false AS included_in_mss
FROM calculated;
REVOKE ALL ON investment_os_internal.br_bls_history_gold_v1 FROM PUBLIC, anon, authenticated, service_role;
