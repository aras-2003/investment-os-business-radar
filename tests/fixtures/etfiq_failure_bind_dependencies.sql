-- Synthetic receipt columns needed by the private failure binder.
ALTER TABLE public.decision_radar_ingestion_receipts
    ADD COLUMN observation_ids bigint[] NOT NULL DEFAULT '{}',
    ADD COLUMN scoped_fact_ids bigint[] NOT NULL DEFAULT '{}';
