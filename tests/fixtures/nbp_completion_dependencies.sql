-- Offline-only lifecycle dependencies; no HTTP extension, payload retention or production receipt.
-- Run after nbp_adapter_mock.sql and nbp_authority_mock.sql in a disposable database.
CREATE TABLE net._http_response (
    id bigint PRIMARY KEY,
    status_code integer,
    timed_out boolean,
    error_msg text,
    content text
);

ALTER TABLE radar_runtime.nbp_fetch_log
ADD COLUMN html_status integer,
ADD COLUMN api_status integer,
ADD COLUMN html_hash text,
ADD COLUMN api_hash text,
ADD COLUMN parsed jsonb,
ADD COLUMN detail text;

ALTER TABLE radar_runtime.mock_occurrence
ADD COLUMN expected_dates date[];

CREATE TABLE radar_runtime.ci_receipt (
    run_key text PRIMARY KEY,
    receipt_id uuid NOT NULL DEFAULT gen_random_uuid(),
    occurrence_id bigint NOT NULL,
    status text NOT NULL,
    fact jsonb,
    reason text,
    recorded_at timestamptz NOT NULL DEFAULT (
        current_setting('ci_adapter.as_of')::timestamptz + interval '601 seconds'
    )
);

-- Synthetic canonical receipt interface with a timestamp later than the initial as-of.
CREATE VIEW public.decision_radar_ingestion_receipts AS
SELECT run_key, 'DR_RAW_NBP_USDPLN_MID'::text AS indicator_code,
    'NBP official Table A HTML manual'::text AS source_provider,
    CASE WHEN status = 'VERIFIED' THEN 'SAVED_VERIFIED' ELSE status END AS status,
    recorded_at, receipt_id
FROM radar_runtime.ci_receipt;

DROP FUNCTION public.decision_radar_occurrence_queue_v1(timestamptz);
CREATE FUNCTION public.decision_radar_occurrence_queue_v1(p_as_of timestamptz)
RETURNS TABLE (
    occurrence_id bigint, source_group text, source_date date, status text,
    next_check_at timestamptz, expected_dates date[]
)
LANGUAGE sql
STABLE
SECURITY INVOKER
SET search_path = pg_catalog
AS $$
    SELECT o.occurrence_id, o.source_group, o.source_date,
        CASE WHEN o.status = 'RESOLVED' AND EXISTS (
            SELECT 1 FROM radar_runtime.ci_receipt r
            WHERE r.occurrence_id = o.occurrence_id AND r.status = 'VERIFIED' AND r.recorded_at > p_as_of
        ) THEN 'DUE' ELSE o.status END,
        o.next_check_at, o.expected_dates
    FROM radar_runtime.mock_occurrence o
$$;

-- The production parser's existing public-source algorithm, reformatted for the fixture.
-- Preserve the exact regex, value/date/reference checks and output.
CREATE FUNCTION radar_runtime.parse_nbp_usd_v1(p_html text, p_api text)
RETURNS jsonb
LANGUAGE plpgsql
IMMUTABLE
SECURITY INVOKER
SET search_path = pg_catalog
AS $$
DECLARE
    raw_date text;
    raw_val text;
    n int;
    api jsonb;
    rate jsonb;
    d date;
    val numeric;
    ref text;
BEGIN
    IF p_html IS NULL OR p_api IS NULL OR length(p_html) > 3000000 OR length(p_api) > 10000 THEN
        RAISE EXCEPTION 'Missing NBP response';
    END IF;
    SELECT count(*), max(a[1]), max(a[2]) INTO n, ref, raw_date
    FROM regexp_matches(
        p_html, '<h1[^>]*>Tabela nr ([0-9]{3}/A/NBP/[0-9]{4}) z dnia ([0-9]{4}-[0-9]{2}-[0-9]{2})</h1>', 'g'
    ) a;
    IF n <> 1 THEN
        RAISE EXCEPTION 'Ambiguous NBP release heading';
    END IF;
    d := raw_date::date;
    SELECT count(*), max(a[1]) INTO n, raw_val
    FROM regexp_matches(
        p_html,
        '<tr>[[:space:]]*<td>dolar amerykański</td>[[:space:]]*<td>1 USD</td>'
        '[[:space:]]*<td>([0-9]+,[0-9]{4})</td>[[:space:]]*</tr>',
        'g'
    ) a;
    IF n <> 1 THEN
        RAISE EXCEPTION 'Ambiguous NBP USD row';
    END IF;
    val := replace(raw_val, ',', '.')::numeric;
    api := p_api::jsonb;
    IF api ->> 'table' IS DISTINCT FROM 'A' OR api ->> 'code' IS DISTINCT FROM 'USD'
        OR jsonb_typeof(api -> 'rates') IS DISTINCT FROM 'array' OR jsonb_array_length(api -> 'rates') <> 1 THEN
        RAISE EXCEPTION 'Unexpected NBP API scope';
    END IF;
    rate := api -> 'rates' -> 0;
    IF rate ->> 'no' IS DISTINCT FROM ref OR rate ->> 'effectiveDate' IS DISTINCT FROM d::text
        OR jsonb_typeof(rate -> 'mid') IS DISTINCT FROM 'number'
        OR (rate ->> 'mid')::numeric IS DISTINCT FROM val
        OR val NOT BETWEEN 0.1 AND 20 OR right(ref, 4) <> extract(year FROM d)::text THEN
        RAISE EXCEPTION 'NBP HTML/API mismatch';
    END IF;
    RETURN jsonb_build_object(
        'code', 'DR_RAW_NBP_USDPLN_MID', 'date', d, 'value', val, 'release_reference', ref,
        'source_url', 'https://nbp.pl/statystyka-i-sprawozdawczosc/kursy/tabela-a/',
        'secondary_crosscheck', 'https://api.nbp.pl/api/exchangerates/rates/a/usd/?format=json',
        'capture_method', 'automated_nbp_html_api_exact_match_v1'
    );
END
$$;

-- Test doubles for the existing receipt and occurrence handoff interfaces.
-- These do not simulate the real Silver ingest's full qualification or canonical archive.
CREATE FUNCTION public.decision_radar_ingest_qualified_global_v1(p_run_key text, p_group text, p_rows jsonb)
RETURNS jsonb
LANGUAGE plpgsql
VOLATILE
SECURITY INVOKER
SET search_path = pg_catalog
AS $$
DECLARE
    result jsonb;
BEGIN
    IF current_setting('ci_adapter.writer_conflict', TRUE) = 'true' THEN
        RAISE EXCEPTION 'Existing value or provenance conflict synthetic';
    END IF;
    IF current_setting('ci_adapter.writer_fault', TRUE) = 'true' THEN
        RAISE EXCEPTION 'Unexpected writer fault';
    END IF;
    WITH receipt AS (
        INSERT INTO radar_runtime.ci_receipt (run_key, occurrence_id, status, fact)
        SELECT p_run_key, l.occurrence_id, 'VERIFIED', p_rows -> 0
        FROM radar_runtime.nbp_fetch_log l
        WHERE l.run_key = p_run_key AND p_group = 'NBP_FX'
        RETURNING occurrence_id
    )
    UPDATE radar_runtime.mock_occurrence o
    SET status = 'RESOLVED'
    FROM receipt r WHERE o.occurrence_id = r.occurrence_id
    RETURNING jsonb_build_object('status', o.status) INTO result;
    RETURN result;
END
$$;

CREATE FUNCTION public.decision_radar_record_due_failure_v1(
    p_run_key text, p_occurrence_ids bigint[], p_source_url text, p_reason_code text, p_detail text
)
RETURNS jsonb
LANGUAGE sql
VOLATILE
SECURITY INVOKER
SET search_path = pg_catalog
AS $$
    INSERT INTO radar_runtime.ci_receipt (run_key, occurrence_id, status, reason)
    VALUES (p_run_key, p_occurrence_ids[1], 'FAILED', p_reason_code)
    RETURNING jsonb_build_object('status', status)
$$;

ALTER TABLE net._http_response ENABLE ROW LEVEL SECURITY;
ALTER TABLE radar_runtime.ci_receipt ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON net._http_response, radar_runtime.ci_receipt, public.decision_radar_ingestion_receipts
FROM PUBLIC, anon, authenticated, service_role;
REVOKE ALL ON FUNCTION radar_runtime.parse_nbp_usd_v1(text, text),
    public.decision_radar_occurrence_queue_v1(timestamptz),
    public.decision_radar_ingest_qualified_global_v1(text, text, jsonb),
    public.decision_radar_record_due_failure_v1(text, bigint[], text, text, text)
FROM PUBLIC, anon, authenticated, service_role;

-- Synthetic Gold/attempt interfaces only. The real calculation is not reproduced.
ALTER TABLE radar_runtime.nbp_fetch_log ADD COLUMN archive_error text;
CREATE TABLE public.decision_radar_global_runs (
    run_key text PRIMARY KEY,
    as_of timestamptz NOT NULL,
    results jsonb NOT NULL
);
CREATE TABLE radar_runtime.ci_attempt (
    occurrence_id bigint PRIMARY KEY,
    run_key text NOT NULL,
    receipt_id uuid NOT NULL
);
CREATE TABLE public.market_observations (
    indicator_code text,
    source_provider text,
    observation_date date,
    observed_value numeric,
    metadata jsonb,
    quality_status text
);

CREATE FUNCTION public.decision_radar_record_global_run_v1(p_run_key text, p_as_of timestamptz)
RETURNS boolean
LANGUAGE sql
VOLATILE
SECURITY INVOKER
SET search_path = pg_catalog
AS $$
    WITH archived AS (
        INSERT INTO public.decision_radar_global_runs (run_key, as_of, results)
        VALUES (
            p_run_key, p_as_of,
            CASE WHEN current_setting('ci_adapter.archive_fault', TRUE) = 'true'
                THEN '[]'::jsonb ELSE '[1,2,3,4,5,6,7,8,9,10]'::jsonb END
        )
        ON CONFLICT DO NOTHING
        RETURNING run_key
    )
    SELECT EXISTS (SELECT 1 FROM archived)
$$;

CREATE FUNCTION public.decision_radar_record_occurrence_attempt_v1(
    p_occurrence_id bigint, p_run_key text, p_receipt_id uuid, p_reason text
)
RETURNS jsonb
LANGUAGE sql
VOLATILE
SECURITY INVOKER
SET search_path = pg_catalog
AS $$
    INSERT INTO radar_runtime.ci_attempt VALUES (p_occurrence_id, p_run_key, p_receipt_id)
    RETURNING jsonb_build_object('status', 'RECORDED')
$$;

ALTER TABLE public.decision_radar_global_runs ENABLE ROW LEVEL SECURITY;
ALTER TABLE radar_runtime.ci_attempt ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.market_observations ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON public.decision_radar_global_runs, radar_runtime.ci_attempt, public.market_observations
FROM PUBLIC, anon, authenticated, service_role;
REVOKE ALL ON FUNCTION public.decision_radar_record_global_run_v1(text, timestamptz),
    public.decision_radar_record_occurrence_attempt_v1(bigint, text, uuid, text)
FROM PUBLIC, anon, authenticated, service_role;
