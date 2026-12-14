-- Synthetic tables with deployed attempt PK, receipt/scope FKs and binding check.
ALTER TABLE public.decision_radar_ingestion_receipts
    ADD COLUMN observation_ids bigint[] NOT NULL DEFAULT '{}',
    ADD COLUMN scoped_fact_ids bigint[] NOT NULL DEFAULT '{}',
    ADD UNIQUE(receipt_id,run_key);
CREATE TABLE public.decision_radar_global_runs(run_key text PRIMARY KEY);
CREATE TABLE public.decision_radar_occurrence_attempts(
    occurrence_id bigint NOT NULL REFERENCES public.decision_radar_source_occurrences,
    slot_at timestamptz NOT NULL,run_key text NOT NULL,
    receipt_id uuid NOT NULL REFERENCES public.decision_radar_ingestion_receipts(receipt_id),
    checked_at timestamptz NOT NULL,reason text NOT NULL CHECK(length(reason)>0),
    recorded_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    archive_run_key text REFERENCES public.decision_radar_global_runs(run_key),binding_kind text NOT NULL,
    PRIMARY KEY(occurrence_id,slot_at),
    FOREIGN KEY(receipt_id,run_key) REFERENCES public.decision_radar_ingestion_receipts(receipt_id,run_key),
    CHECK((binding_kind='GLOBAL_ARCHIVE' AND archive_run_key IS NOT NULL AND archive_run_key=run_key)
        OR (binding_kind='BOUND_SOURCE_FAILURE' AND archive_run_key IS NULL))
);
CREATE TABLE radar_runtime.manual_ohlcv_failure_attempts(occurrence_id bigint,slot_at timestamptz);
