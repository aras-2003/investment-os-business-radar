-- After exact partial page finalization, using existing attempt FK and real queue logic.
DO $test$
DECLARE
    r record;
    outcome jsonb;
    n int:=0;
    sample_id uuid;
BEGIN
    FOR r IN SELECT * FROM decision_radar_ingestion_receipts WHERE status='FAILED' ORDER BY indicator_code LOOP
        outcome:=investment_os_internal.br_etfiq_record_page_failure_attempt_v1(r.receipt_id);
        IF outcome->>'status'<>'RECORDED' THEN RAISE EXCEPTION 'P07_ATTEMPT_WRITE'; END IF;
        n:=n+1; sample_id:=r.receipt_id;
        IF investment_os_internal.br_etfiq_record_page_failure_attempt_v1(r.receipt_id)->>'status'
            <>'ALREADY_RECORDED' THEN RAISE EXCEPTION 'P07_ATTEMPT_REPLAY'; END IF;
    END LOOP;
    IF n<>23 OR (SELECT count(*) FROM decision_radar_occurrence_attempts)<>23
        OR EXISTS(SELECT 1 FROM decision_radar_occurrence_attempts a
            JOIN decision_radar_ingestion_receipts rr USING(receipt_id,run_key)
            WHERE a.archive_run_key IS NOT NULL OR a.binding_kind<>'BOUND_SOURCE_FAILURE' OR rr.status<>'FAILED')
        OR (SELECT count(*) FROM public.decision_radar_occurrence_queue_v1(clock_timestamp())
            WHERE status='RESOLVED')<>38
        OR (SELECT count(*) FROM public.decision_radar_occurrence_queue_v1(clock_timestamp())
            WHERE status='RETRY_WAIT' AND attempt_count=1)<>23
    THEN RAISE EXCEPTION 'P07_ATTEMPT_PARITY'; END IF;
    BEGIN
        UPDATE decision_radar_ingestion_receipts SET notes=jsonb_set(notes,'{worker_evidence,response_sha256}',
            to_jsonb(repeat('0',64))) WHERE receipt_id=sample_id;
        PERFORM investment_os_internal.br_etfiq_record_page_failure_attempt_v1(sample_id);
        RAISE EXCEPTION 'P07_ATTEMPT_FORGED_ACCEPTED';
    EXCEPTION WHEN raise_exception THEN
        IF SQLERRM<>'ETFIQ_ATTEMPT_BINDING' THEN RAISE; END IF;
    END;
    SELECT receipt_id INTO STRICT sample_id FROM decision_radar_ingestion_receipts
    WHERE status='SAVED_VERIFIED' LIMIT 1;
    BEGIN
        PERFORM investment_os_internal.br_etfiq_record_page_failure_attempt_v1(sample_id);
        RAISE EXCEPTION 'P07_ATTEMPT_SUCCESS_ACCEPTED';
    EXCEPTION WHEN raise_exception THEN
        IF SQLERRM<>'ETFIQ_ATTEMPT_RECEIPT' THEN RAISE; END IF;
    END;
END;
$test$;
