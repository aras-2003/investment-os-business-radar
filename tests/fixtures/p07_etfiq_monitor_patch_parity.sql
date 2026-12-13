-- After mixed batch route fixture, check actual patched worker audit and health ETFIQ arm.
DO $test$
DECLARE
    k text;
    proof jsonb;
    health record;
    rid uuid:=gen_random_uuid();
BEGIN
    SELECT run_key INTO STRICT k FROM etfiq_fetch_log WHERE mode='DUE';
    proof:=radar_runtime.worker_receipt_audit_v1();
    IF proof->>'status'<>'OBSERVED_INTERNAL_EVIDENCE' OR proof->>'receipts'<>'61'
        OR proof->>'valid_bindings'<>'61' OR proof->>'failed_receipts'<>'1'
        OR proof->>'source_finalization_evidence_gaps'<>'0'
        OR proof#>>'{runs,0,receipts}'<>'61' OR proof#>>'{runs,0,bound}'<>'61'
    THEN RAISE EXCEPTION 'P07_MONITOR_AUDIT %',proof; END IF;
    SELECT * INTO STRICT health FROM radar_runtime.etfiq_health_arm_fixture() WHERE run_key=k;
    IF health.fetch_status<>'PARTIAL' OR health.data_date IS NULL
    THEN RAISE EXCEPTION 'P07_MONITOR_HEALTH'; END IF;
    BEGIN
        UPDATE etfiq_fetch_log SET page_results=jsonb_set(page_results,
            '{dispositions,0,occurrence_id}','999999') WHERE run_key=k;
        proof:=radar_runtime.worker_receipt_audit_v1();
        SELECT * INTO STRICT health FROM radar_runtime.etfiq_health_arm_fixture() WHERE run_key=k;
        IF proof->>'status'<>'EVIDENCE_GAP' OR proof->>'receipts'<>'61'
            OR proof->>'valid_bindings'<>'0' OR proof->>'source_finalization_evidence_gaps'<>'1'
            OR health.fetch_status<>'EVIDENCE_GAP' OR health.data_date IS NOT NULL
        THEN RAISE EXCEPTION 'P07_MONITOR_CORRUPT_PROOF %',proof; END IF;
        RAISE EXCEPTION 'P07_MONITOR_CORRUPT_ROLLBACK';
    EXCEPTION WHEN raise_exception THEN
        IF SQLERRM<>'P07_MONITOR_CORRUPT_ROLLBACK' THEN RAISE; END IF;
    END;
    -- The prior legacy row and orphan receipt fixtures are seeded before current binding triggers.
    IF has_function_privilege('service_role',
        'investment_os_internal.br_etfiq_monitor_evidence_v1(text,timestamptz)','EXECUTE')
    THEN RAISE EXCEPTION 'P07_MONITOR_ACL'; END IF;
END;
$test$;
