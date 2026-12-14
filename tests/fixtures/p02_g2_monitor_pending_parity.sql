DO $test$
DECLARE a jsonb; h jsonb; n int;
BEGIN
    SELECT count(*) INTO n FROM pg_temp.decision_radar_ingestion_receipts;
    a:=pg_temp.worker_receipt_audit_v1();
    SELECT s INTO STRICT h FROM jsonb_array_elements(pg_temp.runtime_health_v1()->'sources') s
    WHERE s->>'code'='ETFIQ_COMPUTED';
    IF a->>'status' IS DISTINCT FROM 'OBSERVED_INTERNAL_EVIDENCE'
        OR (a->>'receipts')::int<>n OR (a->>'valid_bindings')::int<>n
        OR a->>'pending_runs'<>'1' OR a->>'source_finalization_evidence_gaps'<>'0'
        OR h->>'fetch_status' IS DISTINCT FROM 'REQUESTED'
        OR h->>'last_fetch_data_date' IS NOT NULL OR h->>'source_finalized_runs'<>'0'
    THEN RAISE EXCEPTION 'P02_MONITOR_PENDING % %',a,h; END IF;
END;
$test$;
