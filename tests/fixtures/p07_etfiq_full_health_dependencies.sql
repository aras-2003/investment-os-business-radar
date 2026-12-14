-- Isolated full health consumer test; all upstream inputs are synthetic.
CREATE TEMP TABLE health_job(jobid bigint,jobname text,active boolean,schedule text);
CREATE TEMP TABLE health_job_runs(jobid bigint,runid bigint,status text,start_time timestamptz,end_time timestamptz);
CREATE TEMP TABLE health_vault_config(name text,decrypted_secret text);
CREATE TEMP TABLE health_vault_names(name text);
CREATE TEMP TABLE etfiq_fetch_log(run_key text,dispatched_at timestamptz,finished_at timestamptz,
    status text,mode text,archive_error text,archived_at timestamptz,receipt_finalized_at timestamptz,
    parsed jsonb,page_results jsonb,observation_date date,expected_dates date[],period_end date,source_group text);
CREATE TEMP TABLE h15_fetch_log (LIKE etfiq_fetch_log);
CREATE TEMP TABLE h41_fetch_log (LIKE etfiq_fetch_log);
CREATE TEMP TABLE nbp_fetch_log (LIKE etfiq_fetch_log);
CREATE TEMP TABLE macro_html_fetch_log (LIKE etfiq_fetch_log);
CREATE TEMP TABLE census_fetch_log (LIKE etfiq_fetch_log);
CREATE TEMP TABLE sec_index_fetch_log(dispatched_at timestamptz,finished_at timestamptz,status text,
    capture_batch text,index_date date);
CREATE TEMP TABLE br_control_execution_v1(process_id text,transport_kind text,etfiq_dispatch_key text,
    requested_at timestamptz,finished_at timestamptz,state text,execution_id uuid,
    expected_date date,expected_period date);
CREATE TEMP TABLE decision_radar_ingestion_receipts(run_key text,status text,indicator_code text);
CREATE TEMP TABLE decision_radar_sec_daily_index_checks(index_date date,source_row_count int,parsed_row_count int);
CREATE TEMP TABLE sec_runtime_config(enabled boolean);
CREATE TEMP TABLE fed_calendar_fetch_log(calendar_month date,finished_at timestamptz,status text,detail text,
    dispatched_at timestamptz);
CREATE TEMP TABLE report_slots(slot_at timestamptz,run_key text,status text,attempts int,as_of timestamptz,
    archived_at timestamptz,last_error text);
CREATE TEMP TABLE market_observations(observation_date date,source_provider text,
    indicator_code text,quality_status text);
CREATE TEMP TABLE health_queue(source_group text,indicator_code text,status text,
    next_check_at timestamptz,source_date date);
CREATE TEMP TABLE health_proofs(run_key text PRIMARY KEY,proof jsonb);
CREATE FUNCTION pg_temp.decision_radar_occurrence_queue_v1(timestamptz)
RETURNS SETOF pg_temp.health_queue LANGUAGE sql STABLE AS $$SELECT * FROM pg_temp.health_queue$$;
CREATE FUNCTION pg_temp.etfiq_scope_kind_v1(text) RETURNS text LANGUAGE sql IMMUTABLE AS $$SELECT 'PRICE'::text$$;
CREATE FUNCTION pg_temp.etfiq_price_kind_v1(text) RETURNS text LANGUAGE sql IMMUTABLE AS $$SELECT 'VOO'::text$$;
CREATE FUNCTION pg_temp.macro_structured_readiness_v1() RETURNS jsonb LANGUAGE sql IMMUTABLE AS $$SELECT '{}'::jsonb$$;
CREATE FUNCTION pg_temp.price_qualification_readiness_v1() RETURNS jsonb
LANGUAGE sql IMMUTABLE AS $$SELECT '{}'::jsonb$$;
CREATE FUNCTION pg_temp.br_etfiq_monitor_evidence_v1(text,timestamptz) RETURNS jsonb
LANGUAGE sql STABLE AS $$SELECT proof FROM pg_temp.health_proofs WHERE run_key=$1$$;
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
INSERT INTO health_queue SELECT g,'SYNTH_PRICE','NOT_DUE',now()+interval '10 days',current_date+10
FROM unnest(ARRAY['UST_10Y_3M','UST_REAL_10Y','NBP_FX','FED_H41','ETFIQ_COMPUTED','BEA_GDP','BEA_PCE',
    'FED_G17','FED_SLOOS','BLS_EMP','DOL_CLAIMS','CENSUS_M3']) AS g;
INSERT INTO etfiq_fetch_log(run_key,dispatched_at,finished_at,status,mode,parsed)
VALUES('fixture-legacy',now()-interval '2 hours',now()-interval '1 hour','VERIFIED','DUE','[{"date":"2024-01-12"}]');
