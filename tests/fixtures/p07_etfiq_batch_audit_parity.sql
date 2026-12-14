-- After any completed exact batch scenario, check receipt proof and date without copying metric payloads.
DO $test$
DECLARE
    k text;
    s text;
    n int;
    failed int;
    saved int;
    stamp timestamptz:=clock_timestamp();
    dispatched timestamptz;
    result jsonb;
BEGIN
    SELECT run_key,status,dispatched_at INTO STRICT k,s,dispatched FROM etfiq_fetch_log;
    SELECT count(*),count(*) FILTER(WHERE status='FAILED'),count(*) FILTER(WHERE status='SAVED_VERIFIED')
    INTO n,failed,saved FROM decision_radar_ingestion_receipts;
    result:=investment_os_internal.br_etfiq_batch_audit_v1(k,stamp);
    IF result->>'status'<>'OBSERVED_INTERNAL_EVIDENCE' OR result->>'batch_status'<>s
        OR (result->>'receipts')::int<>n OR (result->>'valid_bindings')::int<>n
        OR (result->>'failed')::int<>failed OR (result->>'saved')::int<>saved
        OR result->>'original_count'<>'61' OR jsonb_array_length(result->'receipt_ids')<>n
        OR (saved>0 AND result->>'data_date' IS NULL)
        OR (saved=0 AND result->>'data_date' IS NOT NULL)
    THEN RAISE EXCEPTION 'P07_AUDIT_PARITY %',result; END IF;
    BEGIN
        UPDATE etfiq_fetch_log SET page_results=jsonb_set(page_results,
            '{dispositions,0,occurrence_id}','999999') WHERE run_key=k;
        PERFORM investment_os_internal.br_etfiq_batch_audit_v1(k,stamp);
        RAISE EXCEPTION 'P07_AUDIT_FORGED_SCOPE';
    EXCEPTION WHEN raise_exception THEN
        IF SQLERRM<>'ETFIQ_AUDIT_DISPOSITIONS' THEN RAISE; END IF;
    END;
    BEGIN
        PERFORM investment_os_internal.br_etfiq_batch_audit_v1(k,dispatched-interval '1 microsecond');
        RAISE EXCEPTION 'P07_AUDIT_EARLY_CUTOFF';
    EXCEPTION WHEN raise_exception THEN
        IF SQLERRM<>'ETFIQ_AUDIT_CUTOFF' THEN RAISE; END IF;
    END;
    IF has_function_privilege('service_role',
        'investment_os_internal.br_etfiq_batch_audit_v1(text,timestamptz)','EXECUTE')
    THEN RAISE EXCEPTION 'P07_AUDIT_ACL'; END IF;
END;
$test$;
