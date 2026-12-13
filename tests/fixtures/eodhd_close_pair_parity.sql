-- Synthetic only; run after installing the candidate in disposable PostgreSQL.
DO $test$
DECLARE
    instrument uuid := '00000000-0000-0000-0000-000000000001';
    cutoff timestamptz := '2025-01-08 10:00:00+00';
    expected date[] := ARRAY[DATE '2025-01-06', DATE '2025-01-07'];
    raw_rows jsonb := '[{"date":"2025-01-06","value":10},{"date":"2025-01-07","value":12}]';
    adj_rows jsonb := '[{"date":"2025-01-06","value":9},{"date":"2025-01-07","value":11}]';
    envelope jsonb := jsonb_build_object(
        'status', 'QUALIFIED_VINTAGE', 'symbol', 'SYNTH.LSE', 'currency', 'USD',
        'retrieved_at', '2025-01-08T08:00:00+00:00', 'recorded_at', '2025-01-08T09:00:00+00:00',
        'revision', 1, 'window_start', '2025-01-06', 'window_end', '2025-01-07',
        'last_session', '2025-01-07', 'session_count', 2
    );
    raw jsonb;
    adj jsonb;
    bad jsonb;
    mutated jsonb;
    baseline jsonb;
    actual jsonb;
    key text;
BEGIN
    raw := envelope || jsonb_build_object(
        'indicator_code', 'DR_SCOPE_ETF_DAILY_CLOSE_RAW',
        'rows', raw_rows, 'sha256', encode(sha256(convert_to(raw_rows::text, 'UTF8')), 'hex')
    );
    adj := envelope || jsonb_build_object(
        'indicator_code', 'DR_SCOPE_ETF_DAILY_CLOSE_ADJUSTED',
        'rows', adj_rows, 'sha256', encode(sha256(convert_to(adj_rows::text, 'UTF8')), 'hex')
    );
    IF (SELECT count(*) FROM investment_os_internal.br_silver_eodhd_close_pair_v1(
        instrument, 'SYNTH.LSE', 'USD', cutoff, expected, raw, adj
    )) <> 2 THEN
        RAISE EXCEPTION 'SYNTHETIC_CARDINALITY';
    END IF;
    IF EXISTS (
        (SELECT session_date, raw_close, adjusted_close
        FROM investment_os_internal.br_silver_eodhd_close_pair_v1(
            instrument, 'SYNTH.LSE', 'USD', cutoff, expected, raw, adj
        ) EXCEPT ALL VALUES (DATE '2025-01-06', 10::numeric, 9::numeric),
            (DATE '2025-01-07', 12::numeric, 11::numeric))
    ) THEN
        RAISE EXCEPTION 'SYNTHETIC_VALUE_PARITY';
    END IF;
    IF EXISTS (
        SELECT 1 FROM investment_os_internal.br_silver_eodhd_close_pair_v1(
            instrument, 'SYNTH.LSE', 'USD', cutoff - INTERVAL '2 hours', expected, raw, adj
        )
    ) THEN
        RAISE EXCEPTION 'SYNTHETIC_PIT';
    END IF;
    IF EXISTS (
        SELECT 1 FROM investment_os_internal.br_silver_eodhd_close_pair_v1(
            instrument, 'SYNTH.LSE', 'EUR', cutoff, expected, raw, adj
        )
    ) THEN
        RAISE EXCEPTION 'SYNTHETIC_CURRENCY';
    END IF;
    IF EXISTS (
        SELECT 1 FROM investment_os_internal.br_silver_eodhd_close_pair_v1(
            instrument, 'SYNTH.LSE', 'USD', cutoff, expected, jsonb_set(raw, '{sha256}', '"wrong"'), adj
        )
    ) THEN
        RAISE EXCEPTION 'SYNTHETIC_HASH';
    END IF;
    IF EXISTS (
        SELECT 1 FROM investment_os_internal.br_silver_eodhd_close_pair_v1(
            instrument, 'SYNTH.LSE', 'USD', cutoff, ARRAY[expected[1], expected[1]], raw, adj
        )
    ) THEN
        RAISE EXCEPTION 'SYNTHETIC_DUPLICATE_SESSION';
    END IF;
    IF EXISTS (
        SELECT 1 FROM investment_os_internal.br_silver_eodhd_close_pair_v1(
            instrument, 'SYNTH.US', 'USD', cutoff, expected, raw, adj
        )
    ) THEN
        RAISE EXCEPTION 'SYNTHETIC_UNADMITTED_SERIES';
    END IF;
    PERFORM set_config('TimeZone','UTC',true);
    PERFORM set_config('DateStyle','ISO, YMD',true);
    SELECT jsonb_agg(to_jsonb(x) ORDER BY session_date) INTO baseline
    FROM investment_os_internal.br_silver_eodhd_close_pair_v1(instrument,'SYNTH.LSE','USD',cutoff,expected,raw,adj) x;
    PERFORM set_config('TimeZone','America/New_York',true);
    PERFORM set_config('DateStyle','SQL, DMY',true);
    CREATE TEMP TABLE p01_determinism_rows ON COMMIT DROP AS
    SELECT * FROM investment_os_internal.br_silver_eodhd_close_pair_v1(
        instrument,'SYNTH.LSE','USD',cutoff,expected,raw,adj);
    PERFORM set_config('TimeZone','UTC',true);
    PERFORM set_config('DateStyle','ISO, YMD',true);
    SELECT jsonb_agg(to_jsonb(x) ORDER BY session_date) INTO actual FROM p01_determinism_rows x;
    IF actual IS DISTINCT FROM baseline THEN RAISE EXCEPTION 'session setting drift'; END IF;
    FOREACH key IN ARRAY ARRAY['retrieved_at','recorded_at','window_start','window_end','last_session'] LOOP
        FOREACH bad IN ARRAY ARRAY['"today"'::jsonb,'"infinity"'::jsonb,'"2025-01-08T08:00:00"'::jsonb] LOOP
            mutated := jsonb_set(raw,ARRAY[key],bad);
            IF EXISTS (SELECT 1 FROM investment_os_internal.br_silver_eodhd_close_pair_v1(
                instrument,'SYNTH.LSE','USD',cutoff,expected,mutated,adj))
                THEN RAISE EXCEPTION 'ambiguous receipt metadata'; END IF;
        END LOOP;
    END LOOP;
    FOREACH bad IN ARRAY ARRAY[
        jsonb_set(raw_rows,'{0,date}','"today"'),jsonb_set(raw_rows,'{0,date}','"2025-02-30"'),
        jsonb_set(raw_rows,'{0,value}','"10"'),jsonb_set(raw_rows,'{0,value}','"NaN"')
    ] LOOP
        mutated := raw||jsonb_build_object('rows',bad,'sha256',encode(sha256(convert_to(bad::text,'UTF8')),'hex'));
        IF EXISTS (SELECT 1 FROM investment_os_internal.br_silver_eodhd_close_pair_v1(
            instrument,'SYNTH.LSE','USD',cutoff,expected,mutated,adj))
            THEN RAISE EXCEPTION 'invalid canonical row'; END IF;
    END LOOP;
    IF EXISTS (SELECT 1 FROM investment_os_internal.br_silver_eodhd_close_pair_v1(
        instrument,'SYNTH.LSE','USD','infinity'::timestamptz,expected,raw,adj))
        THEN RAISE EXCEPTION 'nonfinite cutoff'; END IF;
END;
$test$;
