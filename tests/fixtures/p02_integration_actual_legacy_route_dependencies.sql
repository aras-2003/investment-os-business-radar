-- Empty unrelated-source branches for exact legacy worker_dispatch SQL compilation.
ALTER TABLE pg_temp.etfiq_fetch_log ADD COLUMN parsed jsonb;
CREATE TEMP TABLE nbp_fetch_log(run_key text,mode text,status text,slot_at timestamptz,dispatched_at timestamptz,
    occurrence_id bigint,html_request_id bigint,api_request_id bigint) ON COMMIT DROP;
CREATE TEMP TABLE h41_fetch_log(run_key text,mode text,status text,slot_at timestamptz,dispatched_at timestamptz,
    occurrence_id bigint,current_request_id bigint,comparator_request_id bigint) ON COMMIT DROP;
CREATE TEMP TABLE h15_fetch_log(run_key text,mode text,status text,slot_at timestamptz,dispatched_at timestamptz,
    due_ids bigint[],request_id bigint,parsed jsonb) ON COMMIT DROP;
CREATE TEMP TABLE macro_html_fetch_log(run_key text,mode text,status text,source_group text,slot_at timestamptz,
    dispatched_at timestamptz,release_dispatched_at timestamptz,due_ids bigint[],discovery_request_id bigint,
    release_request_id bigint,discovery_http int,discovery_hash text,parsed jsonb,release_date date,period_end date)
ON COMMIT DROP;
CREATE TEMP TABLE fetch_log(run_key text,mode text,status text,slot_at timestamptz,dispatched_at timestamptz,
    occurrence_id bigint,request_id bigint) ON COMMIT DROP;
