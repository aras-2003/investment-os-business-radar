-- Disposable fixture extends the previously qualified offline adapter mock.
TRUNCATE radar_runtime.nbp_fetch_log, net.mock_queue RESTART IDENTITY;

ALTER TABLE radar_runtime.nbp_fetch_log
DROP CONSTRAINT nbp_fetch_log_status_check,
ADD COLUMN finished_at timestamptz,
ADD COLUMN archived_at timestamptz,
ADD COLUMN archive_attempts integer NOT NULL DEFAULT 0;

CREATE TABLE public.market_source_candidates (
    indicator_code text,
    provider text,
    automation_status text,
    access_cost_pln numeric,
    restriction_note text
);

CREATE TABLE radar_runtime.mock_occurrence (
    occurrence_id bigint PRIMARY KEY,
    source_group text,
    source_date date,
    status text,
    next_check_at timestamptz
);

CREATE FUNCTION public.decision_radar_occurrence_queue_v1(p_as_of timestamptz)
RETURNS TABLE (
    occurrence_id bigint, source_group text, source_date date, status text, next_check_at timestamptz
)
LANGUAGE sql
STABLE
SECURITY INVOKER
SET search_path = pg_catalog
AS $$
    SELECT occurrence_id, source_group, source_date, status, next_check_at
    FROM radar_runtime.mock_occurrence
$$;

CREATE FUNCTION public.decision_radar_warsaw_slot_v1(p_time timestamptz, p_direction text)
RETURNS timestamptz
LANGUAGE sql
STABLE
SECURITY INVOKER
SET search_path = pg_catalog
AS $$
    WITH x AS (SELECT p_time AT TIME ZONE 'Europe/Warsaw' AS t)
    SELECT (
        CASE WHEN p_direction = 'CEIL' THEN
            CASE WHEN t::time <= time '08:00' THEN t::date + time '08:00'
                 WHEN t::time <= time '20:00' THEN t::date + time '20:00'
                 ELSE (t::date + 1) + time '08:00' END
        WHEN p_direction = 'FLOOR' THEN
            CASE WHEN t::time >= time '20:00' THEN t::date + time '20:00'
                 WHEN t::time >= time '08:00' THEN t::date + time '08:00'
                 ELSE (t::date - 1) + time '20:00' END
        END
    ) AT TIME ZONE 'Europe/Warsaw'
    FROM x
$$;

ALTER TABLE public.market_source_candidates ENABLE ROW LEVEL SECURITY;
ALTER TABLE radar_runtime.mock_occurrence ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON public.market_source_candidates, radar_runtime.mock_occurrence
FROM PUBLIC, anon, authenticated, service_role;
REVOKE ALL ON FUNCTION public.decision_radar_occurrence_queue_v1(timestamptz),
    public.decision_radar_warsaw_slot_v1(timestamptz, text)
FROM PUBLIC, anon, authenticated, service_role;
