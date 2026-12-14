-- No actual vault, cron, network or legacy writes in this rehearsal.
ALTER TABLE pg_temp.etfiq_fetch_log ADD COLUMN archived_at timestamptz, ADD COLUMN archive_error text,
    ADD COLUMN archive_attempts int NOT NULL DEFAULT 0, ADD COLUMN target_date date;
ALTER TABLE pg_temp.decision_radar_global_runs ADD COLUMN results jsonb;
ALTER TABLE pg_temp.h15_fetch_log ADD COLUMN finished_at timestamptz, ADD COLUMN archived_at timestamptz,
    ADD COLUMN archive_error text, ADD COLUMN receipt_finalized_at timestamptz, ADD COLUMN observation_date date;
ALTER TABLE pg_temp.h41_fetch_log ADD COLUMN finished_at timestamptz, ADD COLUMN archived_at timestamptz,
    ADD COLUMN archive_error text, ADD COLUMN receipt_finalized_at timestamptz, ADD COLUMN expected_dates date[];
ALTER TABLE pg_temp.nbp_fetch_log ADD COLUMN finished_at timestamptz, ADD COLUMN archived_at timestamptz,
    ADD COLUMN archive_error text, ADD COLUMN receipt_finalized_at timestamptz, ADD COLUMN parsed jsonb;
ALTER TABLE pg_temp.macro_html_fetch_log ADD COLUMN finished_at timestamptz, ADD COLUMN archived_at timestamptz,
    ADD COLUMN archive_error text, ADD COLUMN receipt_finalized_at timestamptz;
ALTER TABLE pg_temp.fetch_log ADD COLUMN finished_at timestamptz, ADD COLUMN archived_at timestamptz,
    ADD COLUMN archive_error text, ADD COLUMN receipt_finalized_at timestamptz, ADD COLUMN period_end date;
CREATE TEMP TABLE health_job(jobid bigint,jobname text,active boolean,schedule text) ON COMMIT DROP;
CREATE TEMP TABLE health_job_runs(jobid bigint,runid bigint,status text,start_time timestamptz,end_time timestamptz)
ON COMMIT DROP;
CREATE TEMP TABLE health_vault_config(name text,decrypted_secret text) ON COMMIT DROP;
CREATE TEMP TABLE health_vault_names(name text) ON COMMIT DROP;
CREATE TEMP TABLE sec_index_fetch_log(dispatched_at timestamptz,finished_at timestamptz,status text,
    capture_batch text,index_date date) ON COMMIT DROP;
CREATE TEMP TABLE decision_radar_sec_daily_index_checks(index_date date,source_row_count int,parsed_row_count int)
ON COMMIT DROP;
CREATE TEMP TABLE sec_runtime_config(enabled boolean) ON COMMIT DROP;
CREATE TEMP TABLE fed_calendar_fetch_log(calendar_month date,finished_at timestamptz,status text,detail text,
    dispatched_at timestamptz) ON COMMIT DROP;
CREATE TEMP TABLE report_slots(slot_at timestamptz,run_key text,status text,attempts int,as_of timestamptz,
    archived_at timestamptz,last_error text) ON COMMIT DROP;
CREATE FUNCTION pg_temp.macro_structured_readiness_v1() RETURNS jsonb LANGUAGE sql IMMUTABLE AS $$SELECT '{}'::jsonb$$;
CREATE FUNCTION pg_temp.price_qualification_readiness_v1() RETURNS jsonb LANGUAGE sql IMMUTABLE AS $$SELECT '{}'::jsonb$$;
CREATE FUNCTION pg_temp.http_get(url text,timeout_milliseconds int) RETURNS bigint LANGUAGE plpgsql AS $$
BEGIN RAISE EXCEPTION 'NETWORK_FORBIDDEN_IN_REHEARSAL'; END $$;
CREATE FUNCTION pg_temp.decision_radar_record_global_run_v1(text,timestamptz) RETURNS boolean LANGUAGE plpgsql AS $$
BEGIN RAISE EXCEPTION 'LEGACY_ARCHIVE_WRITE_FORBIDDEN_IN_REHEARSAL'; END $$;
INSERT INTO health_job SELECT ord,name,true,'*/5 * * * *' FROM unnest(ARRAY[
    'business-radar-h15-autonomous','business-radar-nbp-autonomous','business-radar-h41-autonomous',
    'business-radar-etfiq-price-autonomous','business-radar-macro-html-autonomous',
    'business-radar-control-plane','business-radar-census-autonomous','business-radar-sec-index-autonomous',
    'business-radar-fed-calendar','business-radar-canonical-report']) WITH ORDINALITY AS x(name,ord);
INSERT INTO health_job_runs SELECT jobid,jobid,'succeeded',now()-interval '2 minutes',now()-interval '1 minute'
FROM health_job;
INSERT INTO health_vault_names VALUES('br_dol_edge_signing_v1'),('br_dol_edge_gateway_jwt_v1'),('br_dol_edge_url_v1');
INSERT INTO health_vault_config VALUES('br_control_bls_current_route_v1',
    '{"process_id":"B.BLS.CAPTURE.001","transport_kind":"DIRECT_SINGLE","approved":true,"enabled":true}');
INSERT INTO sec_runtime_config VALUES(true);
