"""Managed pg_cron binding candidate; no automatic deployment or route activation."""

EXTENSION = "CREATE EXTENSION pg_cron WITH SCHEMA pg_catalog;\n"
JOB = "business-radar-control-plane"
CADENCE = "*/5 * * * *"
COMMAND = "SELECT investment_os_internal.br_control_tick_v1();"

REGISTER_DISABLED = f"""DO $register$
DECLARE
    new_id bigint;
BEGIN
    IF current_user <> 'postgres' OR current_database() <> 'postgres'
       OR NOT EXISTS (SELECT 1 FROM pg_extension WHERE extname='pg_cron')
       OR to_regprocedure('investment_os_internal.br_control_tick_v1()') IS NULL
       OR NOT pg_try_advisory_xact_lock(hashtextextended('br.shared.scheduler',0))
    THEN RAISE EXCEPTION 'SCHEDULER_PRECONDITION'; END IF;
    LOCK TABLE cron.job IN SHARE ROW EXCLUSIVE MODE;
    IF EXISTS (SELECT 1 FROM cron.job
        WHERE jobname='{JOB}' OR command LIKE '%br_control_tick_v1%')
    THEN RAISE EXCEPTION 'SCHEDULER_IDENTITY_EXISTS'; END IF;
    new_id := cron.schedule('{JOB}','{CADENCE}','{COMMAND}');
    PERFORM cron.alter_job(new_id,active=>false);
    IF NOT EXISTS (SELECT 1 FROM cron.job WHERE jobid=new_id AND jobname='{JOB}'
        AND schedule='{CADENCE}' AND command='{COMMAND}'
        AND username='postgres' AND database='postgres' AND NOT active)
    THEN RAISE EXCEPTION 'SCHEDULER_POSTCONDITION'; END IF;
END
$register$;
"""

# Test-only, non-network smoke. The route must already be disabled.
# Restore canonical cadence and deactivate before concluding qualification.
SMOKE_START = f"""DO $smoke$
DECLARE
    existing_id bigint;
BEGIN
    IF current_user <> 'postgres' OR current_database() <> 'postgres'
       OR NOT pg_try_advisory_xact_lock(hashtextextended('br.shared.scheduler',0))
    THEN RAISE EXCEPTION 'SCHEDULER_SMOKE_PRECONDITION'; END IF;
    LOCK TABLE cron.job IN SHARE ROW EXCLUSIVE MODE;
    SELECT jobid INTO STRICT existing_id FROM cron.job
    WHERE jobname='{JOB}' AND schedule='{CADENCE}' AND command='{COMMAND}'
      AND username='postgres' AND database='postgres' AND NOT active;
    IF EXISTS (SELECT 1 FROM investment_os_internal.br_control_execution_v1 WHERE state='REQUESTED')
       OR (SELECT count(*) FROM vault.secrets WHERE name='br_control_treasury_route_v1') <> 1
       OR NOT coalesce((SELECT decrypted_secret::jsonb->'enabled'='false'::jsonb
            FROM vault.decrypted_secrets WHERE name='br_control_treasury_route_v1'),false)
    THEN RAISE EXCEPTION 'SCHEDULER_SMOKE_ROUTE_NOT_DISABLED'; END IF;
    PERFORM cron.alter_job(existing_id,schedule=>'10 seconds',active=>true);
END
$smoke$;
"""

SMOKE_STOP = f"""DO $stop$
DECLARE
    existing_id bigint;
BEGIN
    IF current_user <> 'postgres' OR current_database() <> 'postgres'
       OR NOT pg_try_advisory_xact_lock(hashtextextended('br.shared.scheduler',0))
    THEN RAISE EXCEPTION 'SCHEDULER_STOP_PRECONDITION'; END IF;
    LOCK TABLE cron.job IN SHARE ROW EXCLUSIVE MODE;
    SELECT jobid INTO STRICT existing_id FROM cron.job
    WHERE jobname='{JOB}' AND schedule IN ('{CADENCE}','10 seconds')
      AND command='{COMMAND}' AND username='postgres' AND database='postgres';
    PERFORM cron.alter_job(existing_id,schedule=>'{CADENCE}',active=>false);
    IF NOT EXISTS (SELECT 1 FROM cron.job WHERE jobid=existing_id
        AND schedule='{CADENCE}' AND NOT active AND command='{COMMAND}')
    THEN RAISE EXCEPTION 'SCHEDULER_STOP_POSTCONDITION'; END IF;
END
$stop$;
"""
