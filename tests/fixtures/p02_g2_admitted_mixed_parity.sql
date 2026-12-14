-- After exact P07 mixed batch route fixture, with admitted main validators.
DO $test$
DECLARE
    a jsonb;
    h jsonb;
BEGIN
    a:=pg_temp.worker_receipt_audit_v1();
    SELECT s INTO STRICT h FROM jsonb_array_elements(pg_temp.runtime_health_v1()->'sources') s
    WHERE s->>'code'='ETFIQ_COMPUTED';
    IF a->>'status' IS DISTINCT FROM 'OBSERVED_INTERNAL_EVIDENCE'
        OR a->>'receipts'<>'61' OR a->>'valid_bindings'<>'61' OR a->>'failed_receipts'<>'1'
        OR a->>'source_finalization_evidence_gaps'<>'0'
        OR h->>'fetch_status' IS DISTINCT FROM 'PARTIAL' OR h->>'new_observation_receipts'<>'60'
        OR h->>'last_fetch_data_date' IS NULL
        OR pg_temp.decision_radar_sector_rotation_v1(clock_timestamp())->>'status' IS DISTINCT FROM 'FULL'
        OR EXISTS(SELECT 1 FROM pg_temp.market_observations WHERE indicator_code='DR_EQ_SPY_MA200_DISTANCE')
    THEN RAISE EXCEPTION 'P02_ADMITTED_MIXED % %',a,h; END IF;
END;
$test$;
