DO $test$
DECLARE
    a jsonb;
    h jsonb;
    k text;
    n int;
    failed int;
    d date;
    original jsonb;
BEGIN
    SELECT run_key,page_results INTO STRICT k,original FROM pg_temp.etfiq_fetch_log;
    SELECT count(*),max(observation_date) INTO n,d FROM pg_temp.market_observations;
    SELECT count(*) INTO failed FROM pg_temp.decision_radar_occurrence_attempts;
    a:=pg_temp.worker_receipt_audit_v1();
    SELECT s INTO STRICT h FROM jsonb_array_elements(pg_temp.runtime_health_v1()->'sources') s
    WHERE s->>'code'='ETFIQ_COMPUTED';
    IF a->>'status' IS DISTINCT FROM 'OBSERVED_INTERNAL_EVIDENCE'
        OR a->>'receipts'<>'61' OR a->>'valid_bindings'<>'61'
        OR (a->>'failed_receipts')::int<>failed
        OR a->>'source_finalization_evidence_gaps'<>'0'
        OR a->>'source_receipt_finalized'<>'1' OR a->>'archive_pending_or_failed'<>'0'
        OR h->>'fetch_status' IS DISTINCT FROM (CASE WHEN n=61 THEN 'VERIFIED' ELSE 'PARTIAL' END)
        OR (h->>'last_fetch_data_date')::date IS DISTINCT FROM d
        OR (h->>'new_observation_receipts')::int<>n OR h->>'source_finalized_runs'<>'1'
    THEN RAISE EXCEPTION 'P02_MONITOR_OUTPUT % %',a,h; END IF;
    BEGIN
        UPDATE pg_temp.etfiq_fetch_log SET page_results=jsonb_set(original,'{dispositions,0,occurrence_id}','999999')
        WHERE run_key=k;
        a:=pg_temp.worker_receipt_audit_v1();
        SELECT s INTO STRICT h FROM jsonb_array_elements(pg_temp.runtime_health_v1()->'sources') s
        WHERE s->>'code'='ETFIQ_COMPUTED';
        IF a->>'status' IS DISTINCT FROM 'EVIDENCE_GAP' OR a->>'receipts'<>'61'
            OR a->>'valid_bindings'<>'0' OR a->>'source_finalization_evidence_gaps'<>'1'
            OR h->>'fetch_status' IS DISTINCT FROM 'EVIDENCE_GAP'
            OR h->>'last_fetch_data_date' IS NOT NULL OR h->>'runtime_status' IS DISTINCT FROM 'DEGRADED'
        THEN RAISE EXCEPTION 'P02_MONITOR_CORRUPT % %',a,h; END IF;
        RAISE EXCEPTION 'P02_MONITOR_ROLLBACK';
    EXCEPTION WHEN raise_exception THEN
        IF SQLERRM<>'P02_MONITOR_ROLLBACK' THEN RAISE; END IF;
    END;
END;
$test$;
