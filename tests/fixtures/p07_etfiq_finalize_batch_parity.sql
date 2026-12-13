-- After full or partial page composition; verify atomic marker and no duplicate attempts.
DO $test$
DECLARE
    k text;
    n int;
    outcome jsonb;
    expected_status text;
BEGIN
    SELECT run_key INTO STRICT k FROM etfiq_fetch_log;
    SELECT count(*) INTO n FROM decision_radar_ingestion_receipts WHERE status='FAILED';
    expected_status:=CASE WHEN n=0 THEN 'VERIFIED' ELSE 'PARTIAL' END;
    BEGIN
        PERFORM investment_os_internal.br_control_finalize_etfiq_batch_v1(k);
        RAISE EXCEPTION 'P07_BATCH_ROLLBACK';
    EXCEPTION WHEN raise_exception THEN
        IF SQLERRM<>'P07_BATCH_ROLLBACK' THEN RAISE; END IF;
    END;
    IF EXISTS(SELECT 1 FROM etfiq_fetch_log WHERE receipt_finalized_at IS NOT NULL)
        OR EXISTS(SELECT 1 FROM decision_radar_occurrence_attempts)
    THEN RAISE EXCEPTION 'P07_BATCH_ATOMIC'; END IF;
    outcome:=investment_os_internal.br_control_finalize_etfiq_batch_v1(k);
    IF outcome->>'status'<>'FINALIZED' OR outcome->>'batch_status'<>expected_status
        OR outcome->>'original_count'<>'61' OR outcome->>'receipts'<>'61'
        OR (outcome->>'failures')::int<>n
        OR (SELECT count(*) FROM decision_radar_occurrence_attempts)<>n
        OR NOT EXISTS(SELECT 1 FROM etfiq_fetch_log WHERE status=expected_status
            AND receipt_finalized_at=finished_at AND jsonb_array_length(page_results->'dispositions')=61)
        OR EXISTS(SELECT 1 FROM decision_radar_global_runs)
    THEN RAISE EXCEPTION 'P07_BATCH_PARITY %',outcome; END IF;
    IF investment_os_internal.br_control_finalize_etfiq_batch_v1(k)->>'status'<>'ALREADY_FINALIZED'
        OR (SELECT count(*) FROM decision_radar_occurrence_attempts)<>n
    THEN RAISE EXCEPTION 'P07_BATCH_REPLAY'; END IF;
END;
$test$;
