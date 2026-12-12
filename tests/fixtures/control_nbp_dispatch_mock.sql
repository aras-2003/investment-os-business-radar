-- Disposable CI dependencies only; no real HTTP calls, private credentials or data.
CREATE SCHEMA vault;
CREATE SCHEMA net;
CREATE SCHEMA cron;
CREATE SCHEMA radar_runtime;
CREATE TABLE vault.decrypted_secrets(name text,decrypted_secret text);
CREATE TABLE cron.job(active boolean,command text);
CREATE TABLE radar_runtime.nbp_fetch_log(status text,dispatched_at timestamptz);
CREATE TABLE public.market_indicators(indicator_code text PRIMARY KEY,is_enabled boolean);
CREATE TABLE public.market_source_candidates(
    indicator_code text,provider text,automation_status text,access_cost_pln numeric,restriction_note text);
CREATE TABLE public.ci_nbp_occurrence(
    occurrence_id bigint,source_group text,source_date date,indicator_code text,source_provider text,
    status text,next_check_at timestamptz,expected_dates date[]);
CREATE FUNCTION public.decision_radar_occurrence_queue_v1(timestamptz)
RETURNS SETOF public.ci_nbp_occurrence LANGUAGE sql AS 'SELECT * FROM public.ci_nbp_occurrence';
CREATE FUNCTION public.decision_radar_warsaw_slot_v1(timestamptz,text)
RETURNS timestamptz LANGUAGE sql AS 'SELECT date_trunc(''day'',$1,''Europe/Warsaw'')';
CREATE TABLE net.ci_requests(id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,url text);
CREATE FUNCTION net.http_get(text,jsonb,jsonb,integer)
RETURNS bigint LANGUAGE sql AS 'INSERT INTO net.ci_requests(url) VALUES($1) RETURNING id';
