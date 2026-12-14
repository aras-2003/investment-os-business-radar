-- Extend the already qualified ETFIQ read and settlement fixtures, synthetic only.
ALTER TABLE radar_runtime.etfiq_fetch_log ADD COLUMN receipt_finalized_at timestamptz,
    ADD COLUMN finished_at timestamptz, ADD COLUMN page_results jsonb;
