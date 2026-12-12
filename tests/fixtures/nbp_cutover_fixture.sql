-- Disposable only: scheduler contract and legacy worker, no real cron or network.
CREATE SCHEMA cron;
CREATE TABLE cron.job (
    command text,
    username text,
    database text,
    active boolean
);
INSERT INTO cron.job VALUES ('select radar_runtime.nbp_tick_v1(false);', current_user, current_database(), TRUE);
INSERT INTO public.market_source_candidates
VALUES ('DR_RAW_NBP_USDPLN_MID', 'NBP official Table A HTML manual', 'APPROVED', 0, 'NBP_AUTO_DUAL_V1');

DO $fixture$
BEGIN
    EXECUTE $legacy$CREATE FUNCTION radar_runtime.nbp_tick_v1(p_smoke boolean DEFAULT FALSE)
        RETURNS jsonb LANGUAGE sql VOLATILE SECURITY INVOKER SET search_path = pg_catalog
        AS $$ SELECT jsonb_build_object('status', 'LEGACY') $$ $legacy$;
    EXECUTE $metrics$CREATE FUNCTION public.decision_radar_global_metrics_v1(timestamptz)
        RETURNS TABLE(metric_code text) LANGUAGE sql STABLE SET search_path = pg_catalog
        AS $$ SELECT 'SYNTHETIC'::text $$ $metrics$;
    EXECUTE $snapshot$CREATE FUNCTION public.decision_radar_business_snapshot_v1(timestamptz)
        RETURNS TABLE(model_code text) LANGUAGE sql STABLE SET search_path = pg_catalog
        AS $$ SELECT 'DR'||lpad(i::text,2,'0') FROM generate_series(1,10) i $$ $snapshot$;
END
$fixture$;
REVOKE ALL ON FUNCTION radar_runtime.nbp_tick_v1(boolean) FROM PUBLIC, anon, authenticated, service_role;
