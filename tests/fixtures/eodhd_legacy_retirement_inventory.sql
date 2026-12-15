-- Read-only pre-retirement inventory. It never authorizes or executes cleanup.
-- Catalog dependencies and routine text matches are lower bounds, not a complete consumer graph.
WITH target AS (
    SELECT name,to_regclass(name) AS oid
    FROM unnest(ARRAY[
        'investment_os_internal.eodhd_bonus_backfill_v1',
        'investment_os_internal.eodhd_vintage_receipts',
        'public.decision_radar_scoped_raw_facts',
        'investment_os_internal.eodhd_capture_transport_tickets_v1',
        'radar_runtime.eodhd_etf_refresh_log_v1'
    ]) AS t(name)
), routines AS MATERIALIZED (
    SELECT n.nspname,p.proname,p.prosrc
    FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace
    WHERE n.nspname IN ('public','investment_os_internal','radar_runtime') AND p.prokind IN ('f','p')
), inventory AS (
    SELECT t.name,t.oid IS NOT NULL AS present,pg_total_relation_size(t.oid) AS bytes,
        (SELECT count(*) FROM routines r WHERE position(split_part(t.name,'.',2) IN r.prosrc)>0)
            AS routine_text_matches,
        (SELECT count(DISTINCT r.ev_class) FROM pg_depend d JOIN pg_rewrite r ON r.oid=d.objid
            WHERE d.refclassid='pg_class'::regclass AND d.refobjid=t.oid
                AND d.classid='pg_rewrite'::regclass AND r.ev_class<>t.oid) AS dependent_views
    FROM target t
), jobs AS (
    SELECT count(*) FILTER(WHERE active AND command ILIKE '%price_sources_tick_v1%') AS legacy_price_jobs,
        count(*) FILTER(WHERE active AND command ILIKE '%br_control_tick_v1%') AS shared_control_jobs,
        count(*) FILTER(WHERE active AND (jobname ILIKE '%eodhd%' OR command ILIKE '%eodhd%')) AS named_eodhd_jobs
    FROM cron.job
), transport AS (
    SELECT count(*) FILTER(WHERE claimed_at IS NULL AND expires_at>statement_timestamp()) AS unclaimed_live,
        count(*) FILTER(WHERE claimed_at IS NOT NULL AND expires_at>statement_timestamp()) AS claimed_live
    FROM investment_os_internal.eodhd_capture_transport_tickets_v1
), log_state AS (
    SELECT count(*) FILTER(WHERE status='REQUESTED') AS pending,
        count(*) FILTER(WHERE status IN ('FAILED_HOLD','UNVERIFIED_HOLD')) AS holds
    FROM radar_runtime.eodhd_etf_refresh_log_v1
)
SELECT jsonb_build_object(
    'status','INVENTORY_ONLY_NO_RETIREMENT_AUTHORITY',
    'as_of',statement_timestamp(),
    'relations',(SELECT jsonb_agg(to_jsonb(i) ORDER BY i.name) FROM inventory i),
    'jobs',to_jsonb(j),'live_tickets',to_jsonb(t),'legacy_log',to_jsonb(l),
    'legacy_parent',jsonb_build_object(
        'references_eodhd',EXISTS(SELECT 1 FROM routines WHERE nspname='radar_runtime'
            AND proname='price_sources_tick_v1' AND position('eodhd_etf_refresh_tick_v1' IN prosrc)>0),
        'references_etfiq',EXISTS(SELECT 1 FROM routines WHERE nspname='radar_runtime'
            AND proname='price_sources_tick_v1' AND position('etfiq_tick_v1' IN prosrc)>0)),
    'p01_draft_objects',jsonb_build_object(
        'shared_retrieval',to_regclass('investment_os_internal.br_bronze_retrieval_event_v1') IS NOT NULL,
        'result',to_regclass('investment_os_internal.br_eodhd_current_result_v1') IS NOT NULL,
        'writer',to_regprocedure('investment_os_internal.br_silver_eodhd_publish_event_v1(uuid,jsonb)') IS NOT NULL),
    'database_bytes',pg_database_size(current_database()),
    'retirement_gate','REQUIRES_INDEPENDENT_ACCEPTANCE_AND_OWNER_APPROVAL'
) AS inventory
FROM jobs j CROSS JOIN transport t CROSS JOIN log_state l;
