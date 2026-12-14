-- Exact synthetic relation shapes for the isolated read-only ETFIQ proof runner.
CREATE SCHEMA IF NOT EXISTS radar_runtime;
CREATE TABLE radar_runtime.etfiq_fetch_log(
    run_key text PRIMARY KEY,mode text NOT NULL,status text NOT NULL,slot_at timestamptz NOT NULL,
    dispatched_at timestamptz NOT NULL,requests jsonb NOT NULL,due_ids bigint[] NOT NULL,
    original_due_ids bigint[] NOT NULL
);
CREATE TABLE public.decision_radar_ingestion_receipts(
    receipt_id uuid PRIMARY KEY,run_key text NOT NULL,source_url text NOT NULL,
    status text NOT NULL,recorded_at timestamptz NOT NULL,notes jsonb NOT NULL
);
