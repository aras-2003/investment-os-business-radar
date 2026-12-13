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
END;
$test$;
