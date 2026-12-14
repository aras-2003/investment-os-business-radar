-- Isolated synthetic monitor dependencies; no access to real cron or vault.
ALTER TABLE pg_temp.br_control_execution_v1 ADD COLUMN expected_date date, ADD COLUMN expected_period date;
CREATE TEMP TABLE h15_fetch_log(
    run_key text,mode text,status text,slot_at timestamptz,dispatched_at timestamptz,
    finished_at timestamptz,archive_error text,archived_at timestamptz,receipt_finalized_at timestamptz,
    observation_date date,parsed jsonb,expected_dates date[],source_group text,period_end date
) ON COMMIT DROP;
CREATE TEMP TABLE h41_fetch_log (LIKE h15_fetch_log) ON COMMIT DROP;
CREATE TEMP TABLE nbp_fetch_log (LIKE h15_fetch_log) ON COMMIT DROP;
CREATE TEMP TABLE macro_html_fetch_log (LIKE h15_fetch_log) ON COMMIT DROP;
CREATE TEMP TABLE fetch_log (LIKE h15_fetch_log) ON COMMIT DROP;
CREATE TEMP TABLE sec_index_fetch_log(
    dispatched_at timestamptz,finished_at timestamptz,status text,capture_batch text,index_date date
) ON COMMIT DROP;
CREATE TEMP TABLE decision_radar_sec_daily_index_checks(
    index_date date,source_row_count int,parsed_row_count int
) ON COMMIT DROP;
CREATE TEMP TABLE sec_runtime_config(enabled boolean) ON COMMIT DROP;
CREATE TEMP TABLE job(jobid bigint,jobname text,active boolean,schedule text) ON COMMIT DROP;
CREATE TEMP TABLE job_run_details(
    jobid bigint,runid bigint,status text,start_time timestamptz,end_time timestamptz
) ON COMMIT DROP;
CREATE TEMP TABLE decrypted_secrets(name text,decrypted_secret text) ON COMMIT DROP;
CREATE TEMP TABLE secrets(name text) ON COMMIT DROP;
CREATE TEMP TABLE fed_calendar_fetch_log(
    calendar_month date,finished_at timestamptz,status text,detail text,dispatched_at timestamptz
) ON COMMIT DROP;
CREATE TEMP TABLE report_slots(
    slot_at timestamptz,run_key text,status text,attempts int,as_of timestamptz,archived_at timestamptz,last_error text
) ON COMMIT DROP;
CREATE FUNCTION pg_temp.macro_structured_readiness_v1() RETURNS jsonb
LANGUAGE sql STABLE AS $$SELECT '{}'::jsonb$$;
CREATE FUNCTION pg_temp.price_qualification_readiness_v1() RETURNS jsonb
LANGUAGE sql STABLE AS $$SELECT '{}'::jsonb$$;
INSERT INTO job VALUES(1,'business-radar-etfiq-price-autonomous',true,'*/5 * * * *');
INSERT INTO job_run_details VALUES(1,1,'succeeded',now()-interval '2 minutes',now()-interval '1 minute');
