-- Disposable CI dependencies only; no real HTTP calls, private credentials or data.
CREATE SCHEMA cron;
CREATE SCHEMA radar_runtime;
CREATE TABLE cron.job(active boolean,command text);
CREATE TABLE radar_runtime.nbp_fetch_log(status text,dispatched_at timestamptz);
CREATE TABLE public.market_indicators(indicator_code text PRIMARY KEY,is_enabled boolean);
CREATE TABLE public.market_source_candidates(
    indicator_code text,provider text,automation_status text,access_cost_pln numeric,restriction_note text);
CREATE TABLE public.ci_nbp_occurrence(
    occurrence_id bigint,source_group text,source_date date,indicator_code text,source_provider text,
    status text,next_check_at timestamptz,expected_dates date[]);
CREATE FUNCTION public.decision_radar_occurrence_queue_v1(timestamptz)
RETURNS SETOF public.ci_nbp_occurrence LANGUAGE sql AS $fixture$
    SELECT *
    FROM public.ci_nbp_occurrence
$fixture$;
CREATE FUNCTION public.decision_radar_warsaw_slot_v1(timestamptz,text)
RETURNS timestamptz LANGUAGE sql AS $fixture$
    SELECT date_trunc('day', $1, 'Europe/Warsaw')
$fixture$;
CREATE FUNCTION net.http_get(text,jsonb,jsonb,integer)
RETURNS bigint
LANGUAGE sql
VOLATILE
SECURITY INVOKER
SET search_path = ''
AS $mock$
    SELECT net.http_post($1, '{}', $2, $3, $4)
$mock$;
CREATE TABLE net._http_response (
    id bigint PRIMARY KEY,status_code int,content_type text,timed_out boolean,
    error_msg text,created timestamptz NOT NULL,content text
);
