-- Synthetic local relation shapes for the audit cutoff regression; no source access.
CREATE TABLE radar_runtime.etfiq_fetch_log(
    run_key text PRIMARY KEY,mode text,status text,slot_at timestamptz,dispatched_at timestamptz,
    requests jsonb,due_ids bigint[],original_due_ids bigint[],receipt_finalized_at timestamptz,
    finished_at timestamptz,page_results jsonb
);
CREATE TABLE investment_os_internal.br_control_execution_v1(
    etfiq_dispatch_key text,process_id text,request_id bigint,transport_kind text,slot_at timestamptz,
    requested_at timestamptz,expires_at timestamptz,finished_at timestamptz,state text,etfiq_scope jsonb
);
-- Terminal receipt computation is outside this focused pending-state test.
CREATE FUNCTION investment_os_internal.br_etfiq_batch_receipts_v1(text,timestamptz)
RETURNS jsonb LANGUAGE sql STABLE SET search_path='' AS $fixture$
    SELECT '[]'::jsonb
$fixture$;
