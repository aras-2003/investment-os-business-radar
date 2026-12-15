-- Read-only current pilot monitoring. Existing source authority and MED04 reader only.
-- Scope is explicit so a revoked/disappeared gate is counted, not silently omitted.
-- No data publication, provider calls, quota reservations or scheduler effects.
WITH clock AS MATERIALIZED (
    SELECT statement_timestamp() AS as_of
), expected_scope AS (
    SELECT symbol,CASE WHEN symbol LIKE '%.LSE' THEN 'ETF' ELSE 'GPW' END AS venue
    FROM unnest(ARRAY['EIMI.LSE','IUIT.LSE','IWDA.LSE','SMH.LSE',
        'WSML.LSE','XDWT.LSE','CLD.WAR','DIG.WAR']) AS s(symbol)
), authority AS (
    SELECT e.symbol,count(g.indicator_code) AS approved_series,
        count(DISTINCT g.indicator_code) AS distinct_series,
        count(DISTINCT g.instrument_id) AS identities,count(DISTINCT g.currency) AS currencies
    FROM expected_scope e
    LEFT JOIN (
        SELECT g.provider_symbol,g.indicator_code,g.instrument_id,g.currency
        FROM investment_os_internal.eodhd_series_gate g
        JOIN public.market_source_candidates c
            ON c.candidate_id=g.candidate_id AND c.indicator_code=g.indicator_code
        JOIN public.market_indicators i ON i.indicator_code=g.indicator_code
        WHERE g.status='APPROVED' AND g.evidence @> '{"production_approved":true}'
            AND c.automation_status='APPROVED' AND c.access_cost_pln=0 AND i.is_enabled
            AND ((g.provider_symbol LIKE '%.LSE' AND g.currency='USD'
                AND g.indicator_code IN ('DR_SCOPE_ETF_DAILY_CLOSE_RAW','DR_SCOPE_ETF_DAILY_CLOSE_ADJUSTED'))
                OR (g.provider_symbol LIKE '%.WAR' AND g.currency='PLN'
                AND g.indicator_code IN ('DR_SCOPE_PL_PRICE_CLOSE_RAW','DR_SCOPE_PL_PRICE_CLOSE_ADJ')))
    ) g ON g.provider_symbol=e.symbol
    GROUP BY e.symbol
), pair_rows AS MATERIALIZED (
    SELECT a.symbol,a.status,a.price_date,cardinality(a.dates) AS sessions,
        count(*) OVER(PARTITION BY a.symbol) AS pair_count,
        row_number() OVER(PARTITION BY a.symbol ORDER BY a.status,a.price_date) AS rn
    FROM clock c CROSS JOIN LATERAL investment_os_internal.br_silver_eodhd_approved_pair_v1(c.as_of) a
), pairs AS (
    SELECT symbol,status,price_date,sessions,pair_count FROM pair_rows WHERE rn=1
), calendar AS (
    SELECT e.symbol,d.days[cardinality(d.days)] AS target_session
    FROM expected_scope e CROSS JOIN clock c
    CROSS JOIN LATERAL (
        SELECT investment_os_internal.eodhd_expected_sessions_v1(e.symbol,
            (c.as_of AT TIME ZONE 'UTC')::date-365,(c.as_of AT TIME ZONE 'UTC')::date-1) AS days
    ) d
), per_symbol AS (
    SELECT e.symbol,e.venue,k.target_session,(p.price_date#>>'{}')::date AS latest_session,
        p.sessions,a.approved_series,
        CASE
            WHEN a.approved_series<>2 OR a.distinct_series<>2 OR a.identities<>1 OR a.currencies<>1
                THEN 'SOURCE_AUTHORITY_HOLD'
            WHEN p.pair_count>1 THEN 'PAIR_IDENTITY_HOLD'
            WHEN k.target_session IS NULL THEN 'CALENDAR_HOLD'
            WHEN p.status='QUALIFIED_AT_READER_TARGET'
                AND (p.price_date#>>'{}')::date=k.target_session
                AND p.sessions BETWEEN 200 AND 260 THEN 'CURRENT'
            WHEN p.status='QUALIFIED_DATED_REFRESH_DUE'
                AND (p.price_date#>>'{}')::date<k.target_session
                AND p.sessions BETWEEN 200 AND 260 THEN 'REFRESH_DUE'
            ELSE 'PAIR_QUALITY_HOLD'
        END AS data_state
    FROM expected_scope e JOIN authority a USING(symbol) JOIN calendar k USING(symbol)
    LEFT JOIN pairs p USING(symbol)
), legacy_ops AS (
    SELECT count(*) FILTER(WHERE l.status='REQUESTED') AS pending,
        count(*) FILTER(WHERE l.status='REQUESTED'
            AND l.dispatched_at<c.as_of-interval '10 minutes') AS overdue,
        count(*) FILTER(WHERE l.status IN ('FAILED_HOLD','UNVERIFIED_HOLD')) AS holds,
        count(*) FILTER(WHERE l.status='VERIFIED') AS verified,
        max(l.finished_at) FILTER(WHERE l.status='VERIFIED') AS last_verified
    FROM clock c LEFT JOIN radar_runtime.eodhd_etf_refresh_log_v1 l ON l.dispatched_at<=c.as_of
), quota AS (
    SELECT public.decision_radar_eodhd_quota_status_v1() AS local_quota
), gpw AS (
    SELECT radar_runtime.eodhd_gpw_refresh_plan_v1() AS plan
)
SELECT jsonb_build_object(
    'as_of',c.as_of,'scope','EXPLICIT_EODHD_CLOSE_PAIR_PILOT',
    'data_state',CASE
        WHEN EXISTS(SELECT 1 FROM per_symbol WHERE data_state NOT IN ('CURRENT','REFRESH_DUE'))
            THEN 'HOLD'
        WHEN EXISTS(SELECT 1 FROM per_symbol WHERE data_state='REFRESH_DUE') THEN 'REFRESH_DUE'
        ELSE 'CURRENT' END,
    'expected_pairs',8,
    'current_pairs',(SELECT count(*) FROM per_symbol WHERE data_state='CURRENT'),
    'due_pairs',(SELECT count(*) FROM per_symbol WHERE data_state='REFRESH_DUE'),
    'held_pairs',(SELECT count(*) FROM per_symbol WHERE data_state NOT IN ('CURRENT','REFRESH_DUE')),
    'symbols',(SELECT jsonb_agg(to_jsonb(s) ORDER BY s.venue,s.symbol) FROM per_symbol s),
    'legacy_transport',to_jsonb(o)||jsonb_build_object('state',CASE
        WHEN o.holds>0 OR o.overdue>0 THEN 'HOLD' WHEN o.pending>0 THEN 'PENDING' ELSE 'NO_OPEN_HOLD' END),
    'local_quota',q.local_quota,
    'gpw_plan',jsonb_build_object('status',g.plan->>'status',
        'dispatch_enabled',g.plan->'dispatch_enabled',
        'proposed_calls',g.plan->'proposed_max_watchlist_calls'),
    'new_route_acceptance','NOT_ASSESSED_BY_LEGACY_MONITOR',
    'database_bytes',pg_database_size(current_database())
) AS monitoring
FROM clock c CROSS JOIN legacy_ops o CROSS JOIN quota q CROSS JOIN gpw g;
