-- Install the three P01 candidates after the dependency fixture, then execute this test.
DO $test$
DECLARE
    cutoff timestamptz := TIMESTAMPTZ '2026-01-06 09:00+00';
    symbols text[] := ARRAY['SYNTH.LSE'];
    raw numeric;
    adjusted numeric;
    n int;
    reader text := 'investment_os_internal.br_silver_eodhd_retained_pair_reader_v1(timestamptz,text[])';
BEGIN
    SELECT count(*), min(raw_close), min(adjusted_close) INTO n, raw, adjusted
    FROM investment_os_internal.br_silver_eodhd_retained_pair_reader_v1(cutoff, symbols);
    IF n <> 1 OR raw IS DISTINCT FROM 11 OR adjusted IS DISTINCT FROM 10 THEN
        RAISE EXCEPTION 'positive parity';
    END IF;
    IF EXISTS (
        SELECT 1 FROM investment_os_internal.br_silver_eodhd_retained_pair_reader_v1(
            cutoff - INTERVAL '1 microsecond', symbols
        )
    ) OR EXISTS (
        SELECT 1 FROM investment_os_internal.br_silver_eodhd_retained_pair_reader_v1(cutoff, ARRAY['OTHER.US'])
    ) THEN
        RAISE EXCEPTION 'PIT or symbol escape';
    END IF;
    IF (SELECT count(*) FROM investment_os_internal.br_silver_eodhd_retained_pair_reader_v1(
        TIMESTAMPTZ '2026-01-06 10:00+00', symbols
    )) <> 1 OR EXISTS (
        SELECT 1 FROM investment_os_internal.br_silver_eodhd_retained_pair_reader_v1(
            TIMESTAMPTZ '2026-01-06 10:00:00.000001+00', symbols
        )
    ) OR EXISTS (
        SELECT 1 FROM investment_os_internal.br_silver_eodhd_retained_pair_reader_v1('infinity', symbols)
    ) THEN
        RAISE EXCEPTION 'fixture horizon boundary';
    END IF;
    IF has_function_privilege('anon', reader, 'EXECUTE')
        OR has_function_privilege('authenticated', reader, 'EXECUTE')
        OR has_function_privilege('service_role', reader, 'EXECUTE') THEN
        RAISE EXCEPTION 'client ACL';
    END IF;
    UPDATE investment_os_internal.eodhd_series_gate SET status = 'NEEDS_VALIDATION';
    IF EXISTS (
        SELECT 1 FROM investment_os_internal.br_silver_eodhd_retained_pair_reader_v1(cutoff, symbols)
    ) THEN
        RAISE EXCEPTION 'revoked series';
    END IF;
    UPDATE investment_os_internal.eodhd_series_gate SET status = 'APPROVED';
    UPDATE public.market_source_candidates SET automation_status = 'NEEDS_VALIDATION';
    IF EXISTS (
        SELECT 1 FROM investment_os_internal.br_silver_eodhd_retained_pair_reader_v1(cutoff, symbols)
    ) THEN
        RAISE EXCEPTION 'revoked candidate';
    END IF;
    UPDATE public.market_source_candidates SET automation_status = 'APPROVED';
    UPDATE public.instruments SET currency = 'EUR';
    IF EXISTS (
        SELECT 1 FROM investment_os_internal.br_silver_eodhd_retained_pair_reader_v1(cutoff, symbols)
    ) THEN
        RAISE EXCEPTION 'wrong currency';
    END IF;
    UPDATE public.instruments SET currency = 'USD';
    INSERT INTO investment_os_internal.eodhd_vintage_receipts
    SELECT * FROM investment_os_internal.eodhd_vintage_receipts;
    IF EXISTS (
        SELECT 1 FROM investment_os_internal.br_silver_eodhd_retained_pair_reader_v1(cutoff, symbols)
    ) THEN
        RAISE EXCEPTION 'ambiguous receipt';
    END IF;
END;
$test$;
