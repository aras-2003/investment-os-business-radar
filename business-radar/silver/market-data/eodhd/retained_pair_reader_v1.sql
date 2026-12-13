-- P01 source-local retained-history reader candidate. P07 admission required.
CREATE FUNCTION investment_os_internal.br_silver_eodhd_retained_pair_reader_v1(
    p_as_of timestamptz,
    p_symbols text[]
)
RETURNS TABLE (
    request_id bigint,
    body_sha256 text,
    instrument_id uuid,
    provider_symbol text,
    currency text,
    session_date date,
    raw_close numeric,
    adjusted_close numeric,
    raw_sha256 text,
    adjusted_sha256 text,
    raw_revision integer,
    adjusted_revision integer,
    retrieved_at timestamptz,
    available_at timestamptz
)
LANGUAGE sql
STABLE
SECURITY INVOKER
SET search_path = ''
AS $function$
WITH gate AS (
    SELECT g.provider_symbol,g.instrument_id,g.currency,
        max(g.indicator_code) FILTER (WHERE g.indicator_code IN
            ('DR_SCOPE_ETF_DAILY_CLOSE_RAW','DR_SCOPE_PL_PRICE_CLOSE_RAW')) AS raw_code,
        max(g.indicator_code) FILTER (WHERE g.indicator_code IN
            ('DR_SCOPE_ETF_DAILY_CLOSE_ADJUSTED','DR_SCOPE_PL_PRICE_CLOSE_ADJ')) AS adj_code
    FROM investment_os_internal.eodhd_series_gate g
    JOIN public.market_source_candidates c ON c.candidate_id=g.candidate_id AND c.indicator_code=g.indicator_code
    JOIN public.market_indicators i ON i.indicator_code=g.indicator_code
    JOIN public.instruments ins ON ins.instrument_id=g.instrument_id
        AND (ins.currency IS NULL OR ins.currency=g.currency)
    WHERE p_as_of IS NOT NULL AND cardinality(p_symbols) BETWEEN 1 AND 8
        AND g.provider_symbol=ANY(p_symbols) AND g.status='APPROVED'
        AND g.evidence @> '{"production_approved":true}' AND c.automation_status='APPROVED' AND i.is_enabled
        AND ((g.provider_symbol LIKE '%.LSE' AND g.indicator_code IN
            ('DR_SCOPE_ETF_DAILY_CLOSE_RAW','DR_SCOPE_ETF_DAILY_CLOSE_ADJUSTED'))
            OR (g.provider_symbol LIKE '%.WAR' AND g.indicator_code IN
            ('DR_SCOPE_PL_PRICE_CLOSE_RAW','DR_SCOPE_PL_PRICE_CLOSE_ADJ')))
    GROUP BY g.provider_symbol,g.instrument_id,g.currency
    HAVING count(*)=2 AND count(DISTINCT g.indicator_code)=2
), unique_gate AS (
    SELECT g.* FROM gate g WHERE (SELECT count(*) FROM gate g2 WHERE g2.provider_symbol=g.provider_symbol)=1
), matched AS (
    SELECT g.*,b.request_id,b.retrieved_at,b.payload_text,b.payload_sha256,b.captured_rows,
        r.content_sha256 AS raw_sha,a.content_sha256 AS adj_sha,
        r.revision_number AS raw_rev,a.revision_number AS adj_rev,
        greatest(r.recorded_at,a.recorded_at) AS cut,r.session_count,
        count(*) OVER (PARTITION BY b.request_id) AS bindings
    FROM unique_gate g
    JOIN investment_os_internal.eodhd_bonus_backfill_v1 b ON b.symbol=g.provider_symbol
    JOIN investment_os_internal.eodhd_vintage_receipts r ON r.instrument_id=g.instrument_id
        AND r.provider_symbol=g.provider_symbol AND r.indicator_code=g.raw_code
        AND r.retrieved_at=b.retrieved_at AND r.window_start=b.from_date AND r.window_end=b.to_date
    JOIN investment_os_internal.eodhd_vintage_receipts a ON a.instrument_id=g.instrument_id
        AND a.provider_symbol=g.provider_symbol AND a.indicator_code=g.adj_code
        AND a.retrieved_at=b.retrieved_at AND a.window_start=b.from_date AND a.window_end=b.to_date
        AND a.session_count=r.session_count
    WHERE b.provider_status=200 AND b.payload_text IS NOT NULL AND b.claimed_at<=b.retrieved_at
        AND b.retrieved_at<=least(r.recorded_at,a.recorded_at)
        AND greatest(r.recorded_at,a.recorded_at)<=p_as_of
), windows AS (
    SELECT w.* FROM investment_os_internal.br_silver_eodhd_retained_windows_v1(
        p_as_of,ARRAY(SELECT g.provider_symbol FROM unique_gate g ORDER BY g.provider_symbol)) w
), qualified AS MATERIALIZED (
    SELECT m.*,w.expected,
        public.decision_radar_eodhd_read_vintage_v1(m.provider_symbol,m.raw_code,m.cut) AS raw,
        public.decision_radar_eodhd_read_vintage_v1(m.provider_symbol,m.adj_code,m.cut) AS adj
    FROM matched m JOIN windows w ON w.request_id=m.request_id AND w.symbol=m.provider_symbol
    WHERE m.bindings=1 AND w.math_ready AND w.hash_ok AND w.shape_ok
        AND m.captured_rows=m.session_count AND cardinality(w.expected)=m.session_count
)
SELECT q.request_id,q.payload_sha256,f.*
FROM qualified q
CROSS JOIN LATERAL investment_os_internal.br_silver_eodhd_close_pair_v1(
    q.instrument_id,q.provider_symbol,q.currency,q.cut,q.expected,q.raw,q.adj) f
WHERE investment_os_internal.br_silver_eodhd_retained_payload_matches_v1(
    q.payload_text,q.payload_sha256,q.expected,q.raw_sha,q.adj_sha)
    AND f.raw_sha256=q.raw_sha AND f.adjusted_sha256=q.adj_sha
    AND f.raw_revision=q.raw_rev AND f.adjusted_revision=q.adj_rev
ORDER BY f.instrument_id,f.session_date,f.raw_revision,f.adjusted_revision;
$function$;
REVOKE ALL ON FUNCTION investment_os_internal.br_silver_eodhd_retained_pair_reader_v1(
    timestamptz,text[]
) FROM PUBLIC, anon, authenticated, service_role;
