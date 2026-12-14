-- Extend the pinned page fixture for isolated route composition.
-- Synthetic queue resolution models only bound successful receipts at the explicit cutoff.
ALTER TABLE pg_temp.etfiq_fetch_log ADD COLUMN receipt_finalized_at timestamptz,
    ADD COLUMN finished_at timestamptz, ADD COLUMN page_results jsonb, ADD COLUMN detail text;
DROP FUNCTION pg_temp.decision_radar_occurrence_queue_v1(timestamptz);
CREATE FUNCTION pg_temp.decision_radar_occurrence_queue_v1(p_as_of timestamptz)
RETURNS TABLE(occurrence_id bigint,status text,next_check_at timestamptz,
    indicator_code text,success_receipt_id uuid)
LANGUAGE sql STABLE SET search_path='' AS $fixture$
    SELECT q.occurrence_id,CASE WHEN r.receipt_id IS NULL THEN q.status ELSE 'RESOLVED' END,
        q.next_check_at,o.indicator_code,r.receipt_id
    FROM pg_temp.etfiq_queue q
    JOIN pg_temp.decision_radar_source_occurrences o USING(occurrence_id)
    LEFT JOIN LATERAL (
        SELECT x.receipt_id FROM pg_temp.decision_radar_ingestion_receipts x
        WHERE x.status IN ('SAVED_VERIFIED','NO_NEW_DATA') AND x.recorded_at<=p_as_of
            AND x.notes->>'provenance_kind'='AUTOMATED_WORKER_BOUND'
            AND x.notes->'target_occurrence_ids'=jsonb_build_array(q.occurrence_id)
        ORDER BY x.recorded_at DESC,x.receipt_id LIMIT 1
    ) r ON true
    WHERE q.next_check_at<=p_as_of
$fixture$;
