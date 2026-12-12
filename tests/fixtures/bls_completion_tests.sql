-- Synthetic lifecycle; no live source and no production relations.
DO $$
DECLARE
    body jsonb;
    revised jsonb;
    ts timestamptz := '2025-05-02 18:00+00';
    later timestamptz := '2025-06-06 18:00+00';
    key text;
    result text;
BEGIN
    body := '{"status":"REQUEST_SUCCEEDED","message":[],"Results":{"series":[]}}';
    body := jsonb_set(body, '{Results,series}', jsonb_build_array(
        jsonb_build_object('seriesID', 'CES0000000001', 'data', jsonb_build_array(
            '{"year":"2025","period":"M04","periodName":"April","value":"100050","latest":"true"}'::jsonb,
            '{"year":"2025","period":"M03","periodName":"March","value":"100100"}'::jsonb,
            '{"year":"2025","period":"M02","periodName":"February","value":"100000"}'::jsonb,
            '{"year":"2025","period":"M01","periodName":"January","value":"99980"}'::jsonb)),
        jsonb_build_object('seriesID', 'LNS14000000', 'data', jsonb_build_array(
            '{"year":"2025","period":"M04","periodName":"April","value":"4.2","latest":"true"}'::jsonb))
    ));
    INSERT INTO bls_fixture.occurrence (release_date, code)
    SELECT date '2025-05-02', code FROM unnest(ARRAY['PAYROLL_LEVEL','PAYROLL_CHANGE','UNEMP_RATE']) code;
    INSERT INTO bls_fixture.attempt (run_key, release_date, period_end, request_id, dispatched_at)
    VALUES ('ok', '2025-05-02', '2025-04-30', 1, ts);
    result := bls_fixture.finish_due_v1('ok', ts + interval '1 minute');
    IF result <> 'PENDING' OR EXISTS (SELECT 1 FROM bls_fixture.receipt) THEN
        RAISE EXCEPTION 'Pending response created evidence';
    END IF;
    INSERT INTO bls_fixture.response VALUES (1, ts + interval '2 minutes', 200, false, NULL, body::text);
    result := bls_fixture.finish_due_v1('ok', ts + interval '3 minutes');
    IF result <> 'VERIFIED' OR (SELECT count(*) FROM bls_fixture.fact) <> 7
        OR (SELECT count(*) FROM bls_fixture.receipt WHERE status = 'VERIFIED') <> 3
        OR (SELECT count(*) FROM bls_fixture.occurrence WHERE status = 'RESOLVED') <> 3
        OR (SELECT count(*) FROM bls_fixture.fact WHERE evidence_hash = md5(body::text)
            AND first_observed_at = ts + interval '3 minutes') <> 7 THEN
        RAISE EXCEPTION 'Full completion or lineage failed';
    END IF;
    result := bls_fixture.finish_due_v1('ok', ts + interval '4 minutes');
    IF result <> 'VERIFIED' OR (SELECT count(*) FROM bls_fixture.fact) <> 7
        OR (SELECT count(*) FROM bls_fixture.receipt) <> 3 THEN
        RAISE EXCEPTION 'Replay duplicated writes';
    END IF;
    UPDATE bls_fixture.occurrence SET status = 'RETRY_DUE';
    INSERT INTO bls_fixture.attempt (run_key, release_date, period_end, request_id, dispatched_at)
    VALUES ('conflict', '2025-05-02', '2025-04-30', 2, ts),
        ('timeout', '2025-05-02', '2025-04-30', 3, ts),
        ('invalid', '2025-05-02', '2025-04-30', 4, ts),
        ('repeat', '2025-05-02', '2025-04-30', 5, ts);
    INSERT INTO bls_fixture.response VALUES
        (2, ts, 200, false, NULL, jsonb_set(body, '{Results,series,0,data,0,value}', '"100051"')::text),
        (4, ts, 200, false, NULL, jsonb_set(body, '{status}', '"REQUEST_FAILED"')::text),
        (5, ts, 200, false, NULL, body::text);
    FOREACH key IN ARRAY ARRAY['conflict','timeout','invalid'] LOOP
        result := bls_fixture.finish_due_v1(key, ts + interval '11 minutes');
        IF result <> 'FAILED' OR (SELECT count(*) FROM bls_fixture.receipt
            WHERE run_key = key AND status = 'FAILED' AND row_count = 0) <> 3
            OR (SELECT count(*) FROM bls_fixture.fact) <> 7 THEN
            RAISE EXCEPTION 'Failure path changed prior facts: %', key;
        END IF;
    END LOOP;
    result := bls_fixture.finish_due_v1('repeat', ts + interval '12 minutes');
    IF result <> 'VERIFIED' OR (SELECT count(*) FROM bls_fixture.fact) <> 7 THEN
        RAISE EXCEPTION 'Identical release duplicated facts';
    END IF;
    revised := jsonb_set(body, '{Results,series,0,data}', jsonb_build_array(
        '{"year":"2025","period":"M05","periodName":"May","value":"100200","latest":"true"}'::jsonb,
        '{"year":"2025","period":"M04","periodName":"April","value":"100060"}'::jsonb,
        '{"year":"2025","period":"M03","periodName":"March","value":"100100"}'::jsonb,
        '{"year":"2025","period":"M02","periodName":"February","value":"100000"}'::jsonb));
    revised := jsonb_set(revised, '{Results,series,1,data,0}',
        '{"year":"2025","period":"M05","periodName":"May","value":"4.3","latest":"true"}'::jsonb);
    INSERT INTO bls_fixture.occurrence (release_date, code)
    SELECT date '2025-06-06', code FROM unnest(ARRAY['PAYROLL_LEVEL','PAYROLL_CHANGE','UNEMP_RATE']) code;
    INSERT INTO bls_fixture.attempt (run_key, release_date, period_end, request_id, dispatched_at)
    VALUES ('rollback', '2025-06-06', '2025-05-31', 6, later),
        ('revision', '2025-06-06', '2025-05-31', 7, later),
        ('blocked', '2025-06-06', '2025-05-31', 8, later);
    INSERT INTO bls_fixture.response VALUES
        (6, later, 200, false, NULL, revised::text),
        (7, later, 200, false, NULL, revised::text),
        (8, later, 200, false, NULL, revised::text);
    UPDATE bls_fixture.occurrence SET approved = false WHERE release_date = '2025-06-06' AND code = 'UNEMP_RATE';
    result := bls_fixture.finish_due_v1('blocked', later);
    IF result <> 'SKIPPED' OR EXISTS (SELECT 1 FROM bls_fixture.receipt WHERE run_key = 'blocked') THEN
        RAISE EXCEPTION 'Revoked source scope accepted';
    END IF;
    UPDATE bls_fixture.occurrence SET approved = true WHERE release_date = '2025-06-06';
    ALTER TABLE bls_fixture.receipt ADD CONSTRAINT injected_failure CHECK (run_key <> 'rollback' OR status = 'FAILED');
    result := bls_fixture.finish_due_v1('rollback', later);
    IF result <> 'FAILED' OR EXISTS (SELECT 1 FROM bls_fixture.fact WHERE release_date = '2025-06-06')
        OR (SELECT count(*) FROM bls_fixture.receipt WHERE run_key = 'rollback' AND status = 'FAILED') <> 3
        OR EXISTS (SELECT 1 FROM bls_fixture.occurrence WHERE release_date = '2025-06-06' AND status = 'RESOLVED') THEN
        RAISE EXCEPTION 'Partial fact write survived rollback';
    END IF;
    result := bls_fixture.finish_due_v1('revision', later);
    IF result <> 'VERIFIED' OR (SELECT count(*) FROM bls_fixture.fact) <> 14
        OR (SELECT count(*) FROM bls_fixture.fact WHERE code = 'PAYROLL_LEVEL' AND period_end = '2025-04-30'
            AND value IN (100050, 100060)) <> 2 THEN
        RAISE EXCEPTION 'Revision did not preserve earlier vintage';
    END IF;
    IF has_function_privilege('anon', 'bls_fixture.finish_due_v1(text,timestamptz)', 'EXECUTE')
        OR has_function_privilege('authenticated', 'bls_fixture.finish_due_v1(text,timestamptz)', 'EXECUTE')
        OR has_function_privilege('service_role', 'bls_fixture.finish_due_v1(text,timestamptz)', 'EXECUTE') THEN
        RAISE EXCEPTION 'Completion exposed to API role';
    END IF;
    RAISE NOTICE 'PASS: BLS pending, capture, seven facts, three receipts, replay, failures, rollback and revision';
END
$$;
