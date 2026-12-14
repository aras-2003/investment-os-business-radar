DO $test$
DECLARE k text; dispatch timestamptz; last_page timestamptz; finish timestamptz; c timestamptz; v jsonb;
BEGIN
    SELECT run_key,dispatched_at,receipt_finalized_at INTO STRICT k,dispatch,finish FROM pg_temp.etfiq_fetch_log;
    SELECT max(finished_at) INTO last_page FROM pg_temp.br_control_execution_v1 WHERE etfiq_dispatch_key=k;
    FOREACH c IN ARRAY ARRAY[dispatch-interval '1 microsecond',NULL,'infinity'::timestamptz] LOOP
        BEGIN
            PERFORM pg_temp.br_etfiq_batch_audit_v1(k,c);
            RAISE EXCEPTION 'P02_CUTOFF_UNEXPECTED';
        EXCEPTION WHEN raise_exception THEN
            IF SQLERRM<>'ETFIQ_AUDIT_CUTOFF' THEN RAISE; END IF;
        END;
    END LOOP;
    IF last_page IS NOT NULL THEN
        BEGIN
            PERFORM pg_temp.br_etfiq_batch_audit_v1(k,last_page-interval '1 microsecond');
            RAISE EXCEPTION 'P02_FUTURE_PAGE_EXPOSED';
        EXCEPTION WHEN raise_exception THEN
            IF SQLERRM<>'ETFIQ_AUDIT_CUTOFF' THEN RAISE; END IF;
        END;
        v:=pg_temp.br_etfiq_monitor_evidence_v1(k,last_page-interval '1 microsecond');
        IF v->>'status' IS DISTINCT FROM 'EVIDENCE_GAP' OR v->'receipt_ids' IS DISTINCT FROM '[]'::jsonb
        THEN RAISE EXCEPTION 'P02_CUTOFF_MONITOR %',v; END IF;
    END IF;
    IF finish IS NULL THEN
        v:=pg_temp.br_etfiq_batch_audit_v1(k,coalesce(last_page,dispatch));
        IF v->>'status' IS DISTINCT FROM 'PENDING' THEN RAISE EXCEPTION 'P02_PENDING_BOUNDARY %',v; END IF;
    ELSE
        v:=pg_temp.br_etfiq_batch_audit_v1(k,finish);
        IF v->>'status' IS DISTINCT FROM 'OBSERVED_INTERNAL_EVIDENCE' OR v->>'valid_bindings'<>'61'
        THEN RAISE EXCEPTION 'P02_FINISH_BOUNDARY %',v; END IF;
    END IF;
END;
$test$;
