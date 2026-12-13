DO $test$
DECLARE
    e1 uuid := '00000000-0000-0000-0000-000000000010';
    e2 uuid := '00000000-0000-0000-0000-000000000011';
    f date := DATE '2025-01-01';
    t date := DATE '2025-12-31';
    ts1 timestamptz := TIMESTAMPTZ '2026-01-01 08:00+00';
    ts2 timestamptz := TIMESTAMPTZ '2026-01-01 10:00+00';
    sha text;
    selected jsonb;
    a jsonb;
    b jsonb;
    recorded timestamptz;
    rejected boolean;
    n int;
BEGIN
    SELECT body_sha256 INTO sha FROM investment_os_internal.br_bronze_capture_v1;
    n := investment_os_internal.br_eodhd_record_retrieval_v1(e1,'SYNTH.LSE',f,t,ts1,sha);
    IF n<>1 THEN RAISE EXCEPTION 'first write'; END IF;
    SELECT recorded_at INTO recorded FROM investment_os_internal.br_bronze_retrieval_event_v1
        WHERE execution_id=e1;
    n := investment_os_internal.br_eodhd_record_retrieval_v1(e1,'SYNTH.LSE',f,t,ts1,sha);
    IF n<>0 OR (SELECT recorded_at FROM investment_os_internal.br_bronze_retrieval_event_v1
        WHERE execution_id=e1)<>recorded THEN RAISE EXCEPTION 'same execution replay'; END IF;
    n := investment_os_internal.br_eodhd_record_retrieval_v1(e2,'SYNTH.LSE',f,t,ts2,sha);
    IF n<>1 OR (SELECT count(*) FROM investment_os_internal.br_bronze_capture_v1)<>1
        OR (SELECT count(*) FROM investment_os_internal.br_bronze_retrieval_event_v1)<>2
        THEN RAISE EXCEPTION 'distinct event dedup'; END IF;
    rejected := false;
    BEGIN
        PERFORM investment_os_internal.br_eodhd_record_retrieval_v1(e2,'SYNTH.LSE',f,t,
            ts2+interval '1 second',sha);
    EXCEPTION WHEN raise_exception THEN
        IF SQLERRM<>'RETRIEVAL_EVENT_CONFLICT' THEN RAISE; END IF;
        rejected := true;
    END;
    IF NOT rejected THEN RAISE EXCEPTION 'conflicting replay'; END IF;
    rejected := false;
    BEGIN
        PERFORM investment_os_internal.br_eodhd_record_retrieval_v1(e2,'SYNTH.LSE',f,t,ts1,sha);
    EXCEPTION WHEN no_data_found THEN rejected := true; END;
    IF NOT rejected THEN RAISE EXCEPTION 'borrowed old retrieval'; END IF;
    SELECT jsonb_build_object('DR_SCOPE_ETF_DAILY_CLOSE_RAW',
        jsonb_agg(jsonb_build_object('date',f+i,'value',11) ORDER BY i),
        'DR_SCOPE_ETF_DAILY_CLOSE_ADJUSTED',
        jsonb_agg(jsonb_build_object('date',f+i,'value',10) ORDER BY i))
    INTO selected FROM generate_series(0,199) i;
    -- Test clock within this transaction: move only synthetic event recorded_at to a
    -- fixed time later than execution finish. Never backdate a real stored event.
    UPDATE investment_os_internal.br_bronze_retrieval_event_v1
        SET recorded_at=TIMESTAMPTZ '2026-01-01 10:03+00';
    a := investment_os_internal.br_silver_eodhd_prepare_event_v1(e1,statement_timestamp(),selected);
    b := investment_os_internal.br_silver_eodhd_prepare_event_v1(e2,statement_timestamp(),selected);
    IF a->>'status' IS DISTINCT FROM 'READY_FOR_EXISTING_QUALIFICATION_NOT_PUBLISHED'
        OR b->>'status' IS DISTINCT FROM a->>'status' OR a->>'capture_id' IS DISTINCT FROM b->>'capture_id'
        OR (a->>'retrieved_at')::timestamptz IS DISTINCT FROM ts1
        OR (b->>'retrieved_at')::timestamptz IS DISTINCT FROM ts2
        OR a->'series' IS DISTINCT FROM b->'series' THEN RAISE EXCEPTION 'event preparation'; END IF;
    IF investment_os_internal.br_silver_eodhd_prepare_event_v1(e2,ts2,selected) IS NOT NULL
        OR investment_os_internal.br_silver_eodhd_prepare_event_v1(e2,statement_timestamp(),
            selected-'DR_SCOPE_ETF_DAILY_CLOSE_ADJUSTED') IS NOT NULL THEN RAISE EXCEPTION 'PIT or pair'; END IF;
    UPDATE investment_os_internal.br_bronze_retrieval_event_v1 SET response_hash_basis='DECODED_HTTP_TEXT_UTF8'
        WHERE execution_id=e2;
    IF investment_os_internal.br_silver_eodhd_prepare_event_v1(e2,statement_timestamp(),selected) IS NOT NULL
        THEN RAISE EXCEPTION 'wrong response hash basis'; END IF;
    UPDATE investment_os_internal.br_bronze_retrieval_event_v1 SET response_hash_basis='ORIGINAL_HTTP_BYTES'
        WHERE execution_id=e2;
    UPDATE investment_os_internal.br_control_execution_v1 SET request_id=3 WHERE execution_id=e2;
    IF investment_os_internal.br_silver_eodhd_prepare_event_v1(e2,statement_timestamp(),selected) IS NOT NULL
        THEN RAISE EXCEPTION 'wrong request binding'; END IF;
    UPDATE investment_os_internal.br_control_execution_v1 SET request_id=2 WHERE execution_id=e2;
    UPDATE investment_os_internal.eodhd_event_test_gate SET allowed=false;
    IF investment_os_internal.br_silver_eodhd_prepare_event_v1(e2,statement_timestamp(),selected) IS NOT NULL
        THEN RAISE EXCEPTION 'revoked gate'; END IF;
    UPDATE investment_os_internal.eodhd_event_test_gate SET allowed=true;
    UPDATE investment_os_internal.br_bronze_capture_v1 SET body=body||decode('00','hex');
    IF investment_os_internal.br_silver_eodhd_prepare_event_v1(e2,statement_timestamp(),selected) IS NOT NULL
        THEN RAISE EXCEPTION 'tamper'; END IF;
    IF EXISTS (SELECT 1 FROM unnest(ARRAY['anon','authenticated','service_role']) r
        WHERE has_table_privilege(r,'investment_os_internal.br_bronze_retrieval_event_v1',
            'SELECT,INSERT,UPDATE,DELETE')
        OR has_function_privilege(r,'investment_os_internal.br_eodhd_record_retrieval_v1'
            ||'(uuid,text,date,date,timestamptz,text)','EXECUTE')
        OR has_function_privilege(r,'investment_os_internal.br_silver_eodhd_prepare_event_v1'
            ||'(uuid,timestamptz,jsonb)','EXECUTE')) THEN RAISE EXCEPTION 'ACL'; END IF;
END;
$test$;
