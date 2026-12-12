-- Read-only diagnostic, not an admitted Silver process.
-- Bind $1 = externally retrieved nominal Treasury XML (validated and <= 1 MB).
-- Bind $2 = explicit as-of timestamptz. No credential, payload or result persisted.
-- Caller must validate distinct dates, four nominal values and source provenance.
WITH parsed AS (
    SELECT to_date(date_text, 'DD-MON-YY') AS day, y3m, y2y, y10y, y30y
    FROM XMLTABLE(
        '/QR_BC_CM/LIST_G_WEEK_OF_MONTH/G_WEEK_OF_MONTH/LIST_G_NEW_DATE/G_NEW_DATE'
        PASSING XMLPARSE(DOCUMENT $1::text)
        COLUMNS date_text text PATH 'BID_CURVE_DATE',
            y3m numeric PATH 'LIST_G_BC_CAT/G_BC_CAT/BC_3MONTH',
            y2y numeric PATH 'LIST_G_BC_CAT/G_BC_CAT/BC_2YEAR',
            y10y numeric PATH 'LIST_G_BC_CAT/G_BC_CAT/BC_10YEAR',
            y30y numeric PATH 'LIST_G_BC_CAT/G_BC_CAT/BC_30YEAR'
    )
), nominal AS (
    SELECT day, v.code, v.yield
    FROM parsed
    CROSS JOIN LATERAL (
        VALUES ('DR_RAW_TSY_3M', y3m), ('DR_RAW_TSY_2Y', y2y),
            ('DR_RAW_TSY_10Y', y10y), ('DR_RAW_TSY_30Y', y30y)
    ) v(code, yield)
), h15 AS (
    SELECT DISTINCT ON (indicator_code, observation_date)
        indicator_code, observation_date, observed_value
    FROM public.market_observations
    WHERE indicator_code IN ('DR_RAW_TSY_3M', 'DR_RAW_TSY_2Y', 'DR_RAW_TSY_10Y', 'DR_RAW_TSY_30Y')
      AND quality_status = 'VERIFIED'
      AND source_provider = 'Federal Reserve Board H.15 HTML'
      AND retrieved_at <= $2::timestamptz
    ORDER BY indicator_code, observation_date, retrieved_at DESC, observation_id DESC
)
SELECT n.code,
    count(*) AS treasury_days,
    count(h.observed_value) AS overlap_days,
    count(*) FILTER (WHERE h.observed_value = n.yield) AS exact_matches,
    max(abs(h.observed_value - n.yield) * 100) AS max_absolute_diff_bp,
    max(n.day) AS treasury_latest,
    max(h.observation_date) AS overlap_latest
FROM nominal n
LEFT JOIN h15 h ON h.indicator_code = n.code AND h.observation_date = n.day
GROUP BY n.code
ORDER BY n.code;
