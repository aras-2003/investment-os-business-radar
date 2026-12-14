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
    SELECT * INTO STRICT health FROM radar_runtime.etfiq_health_arm_fixture()
    WHERE run_key=concat('SMOKE-','P07-LEGACY');
    IF health.fetch_status<>'SMOKE_PASS' OR health.data_date<>DATE '2024-01-12'
    THEN RAISE EXCEPTION 'P07_MONITOR_LEGACY_HEALTH'; END IF;
    INSERT INTO h15_fetch_log(run_key,mode,status,slot_at,dispatched_at,finished_at)
    VALUES('AUTO-H15-P07-LEGACY','DUE','VERIFIED',now()-interval '2 hours',
        now()-interval '2 hours',now()-interval '1 hour');
    INSERT INTO market_indicators VALUES('P07_SYNTH_LEGACY',true,'PERCENT');
    INSERT INTO decision_radar_ingestion_receipts(receipt_id,run_key,indicator_code,source_provider,
        source_url,recorded_at,observation_ids,scoped_fact_ids,status,notes)
    VALUES(rid,'AUTO-H15-P07-LEGACY','P07_SYNTH_LEGACY','Synthetic legacy provider',
        'https://legacy.invalid',now()-interval '90 minutes','{}','{}','NO_NEW_DATA',
        jsonb_build_object('provenance_kind','AUTOMATED_WORKER_BOUND',
            'worker_evidence',jsonb_build_object('contract','worker_receipt_provenance_v1',
                'run_key','AUTO-H15-P07-LEGACY','worker','H15','slot_at',now()-interval '2 hours',
                'requests','[{"request_id":1}]'::jsonb)));
    proof:=radar_runtime.worker_receipt_audit_v1();
    IF proof->>'status'<>'OBSERVED_INTERNAL_EVIDENCE' OR proof->>'receipts'<>'62'
        OR proof->>'valid_bindings'<>'62' OR proof->>'worker_runs'<>'2'
    THEN RAISE EXCEPTION 'P07_MONITOR_LEGACY_AUDIT %',proof; END IF;
    BEGIN
        UPDATE decision_radar_ingestion_receipts SET run_key='AUTO-ETFIQ-PAGE-'||gen_random_uuid()
        WHERE receipt_id=rid;
        proof:=radar_runtime.worker_receipt_audit_v1();
        IF proof->>'status'<>'EVIDENCE_GAP' OR proof->>'receipts'<>'62'
            OR proof->>'valid_bindings'<>'61'
        THEN RAISE EXCEPTION 'P07_MONITOR_ORPHAN_HIDDEN %',proof; END IF;
        RAISE EXCEPTION 'P07_MONITOR_ORPHAN_ROLLBACK';
    EXCEPTION WHEN raise_exception THEN
        IF SQLERRM<>'P07_MONITOR_ORPHAN_ROLLBACK' THEN RAISE; END IF;
    END;
    IF has_function_privilege('service_role',
        'investment_os_internal.br_etfiq_monitor_evidence_v1(text,timestamptz)','EXECUTE')
    THEN RAISE EXCEPTION 'P07_MONITOR_ACL'; END IF;
END;
$test$;
