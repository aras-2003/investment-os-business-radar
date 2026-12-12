-- Read-only, aggregate audit of retained authorized facts, not raw parser replay.
WITH successful AS (
    SELECT *
    FROM radar_runtime.nbp_fetch_log
    WHERE status IN ('VERIFIED', 'SMOKE_PASS')
),
qualified AS (
    SELECT CASE WHEN jsonb_typeof(parsed) = 'object' THEN COALESCE(
        html_request_id > 0 AND api_request_id > 0 AND html_request_id <> api_request_id
        AND dispatched_at IS NOT NULL AND finished_at >= dispatched_at
        AND html_status = 200 AND api_status = 200
        AND html_hash ~ '^[0-9a-f]{32}$' AND api_hash ~ '^[0-9a-f]{32}$'
        AND jsonb_typeof(parsed) = 'object'
        AND parsed ?& ARRAY[
            'capture_method', 'code', 'date', 'release_reference',
            'secondary_crosscheck', 'source_url', 'value'
        ]
        AND parsed - ARRAY[
            'capture_method', 'code', 'date', 'release_reference',
            'secondary_crosscheck', 'source_url', 'value'
        ] = '{}'::jsonb
        AND parsed->>'code' = 'DR_RAW_NBP_USDPLN_MID'
        AND parsed->>'capture_method' = 'automated_nbp_html_api_exact_match_v1'
        AND parsed->>'source_url' = 'https://nbp.pl/statystyka-i-sprawozdawczosc/kursy/tabela-a/'
        AND parsed->>'secondary_crosscheck' = 'https://api.nbp.pl/api/exchangerates/rates/a/usd/?format=json'
        AND jsonb_typeof(parsed->'date') = 'string'
        AND parsed->>'date' ~ '^[0-9]{4}-[0-9]{2}-[0-9]{2}$'
        AND pg_input_is_valid(parsed->>'date', 'date')
        AND jsonb_typeof(parsed->'release_reference') = 'string'
        AND NULLIF(BTRIM(parsed->>'release_reference'), '') IS NOT NULL
        AND CASE WHEN jsonb_typeof(parsed->'value') = 'number'
            THEN (parsed->>'value')::numeric > 0 ELSE FALSE END,
        FALSE
    ) ELSE FALSE END AS complete
    FROM successful
)
SELECT CASE
        WHEN COUNT(*) = 0 THEN 'UNVERIFIED'
        WHEN COUNT(*) FILTER (WHERE NOT complete) > 0 THEN 'BLOCKED'
        ELSE 'PASS'
    END AS status,
    COUNT(*) AS successful_attempts,
    COUNT(*) FILTER (WHERE complete) AS complete_evidence,
    COUNT(*) FILTER (WHERE NOT complete) AS incomplete_evidence,
    'NOT_PROVEN' AS raw_parser_replay
FROM qualified;
