-- Exact route contract: eight positives and fail-closed synthetic authority mutations.
DO $test$
DECLARE
    r record;
    result jsonb;
    cfg text;
    plan jsonb;
    n int;
    label text;
    route_id constant text := 'B.EODHD.IUIT.001';
BEGIN
    FOR r IN SELECT * FROM public.p01_route_fixture ORDER BY ordinal LOOP
        result := investment_os_internal.br_eodhd_approved_route_v1(r.process_id);
        IF result->'authorized' IS DISTINCT FROM 'true'::jsonb
            OR result->>'process_id' IS DISTINCT FROM r.process_id
            OR result->>'ticker' IS DISTINCT FROM r.ticker
            OR result->>'symbol' IS DISTINCT FROM r.symbol
            OR result->>'currency' IS DISTINCT FROM r.currency
            OR jsonb_array_length(result->'codes') IS DISTINCT FROM 2
        THEN RAISE EXCEPTION 'approved route mismatch'; END IF;
    END LOOP;
    IF investment_os_internal.br_eodhd_approved_route_v1('B.EODHD.AAPL.001') IS NOT NULL
        OR investment_os_internal.br_eodhd_approved_route_v1(NULL) IS NOT NULL
        OR investment_os_internal.br_eodhd_approved_route_v1('b.eodhd.iuit.001') IS NOT NULL
    THEN RAISE EXCEPTION 'unapproved process'; END IF;
    SELECT decrypted_secret INTO STRICT cfg FROM vault.decrypted_secrets
    WHERE name='br_control_eodhd_route_iuit_v1';
    SELECT payload INTO STRICT plan FROM public.p01_plan_fixture WHERE symbol='IUIT.LSE';
    FOR n IN 1..13 LOOP
        BEGIN
            CASE n
                WHEN 1 THEN DELETE FROM vault.decrypted_secrets
                    WHERE name='br_control_eodhd_route_iuit_v1';
                WHEN 2 THEN INSERT INTO vault.decrypted_secrets VALUES
                    ('br_control_eodhd_route_iuit_v1',cfg);
                WHEN 3 THEN UPDATE vault.decrypted_secrets SET decrypted_secret='invalid json'
                    WHERE name='br_control_eodhd_route_iuit_v1';
                WHEN 4 THEN UPDATE vault.decrypted_secrets
                    SET decrypted_secret=(cfg::jsonb||'{"raw_retention_approved":false}')::text
                    WHERE name='br_control_eodhd_route_iuit_v1';
                WHEN 5 THEN UPDATE vault.decrypted_secrets
                    SET decrypted_secret=(cfg::jsonb||'{"symbol":"AAPL.US"}')::text
                    WHERE name='br_control_eodhd_route_iuit_v1';
                WHEN 6 THEN UPDATE vault.decrypted_secrets
                    SET decrypted_secret=(cfg::jsonb||'{"retention_evidence":" "}')::text
                    WHERE name='br_control_eodhd_route_iuit_v1';
                WHEN 7 THEN UPDATE public.p01_plan_fixture SET payload='{"status":"HOLD"}'
                    WHERE symbol='IUIT.LSE';
                WHEN 8 THEN UPDATE public.p01_plan_fixture
                    SET payload=plan||'{"eligible_series":[]}' WHERE symbol='IUIT.LSE';
                WHEN 9 THEN UPDATE investment_os_internal.eodhd_series_gate SET status='HOLD'
                    WHERE provider_symbol='IUIT.LSE';
                WHEN 10 THEN UPDATE public.market_source_candidates SET access_cost_pln=1
                    WHERE candidate_id IN (SELECT candidate_id
                        FROM investment_os_internal.eodhd_series_gate WHERE provider_symbol='IUIT.LSE');
                WHEN 11 THEN UPDATE public.market_indicators SET is_enabled=false
                    WHERE indicator_code='DR_SCOPE_ETF_DAILY_CLOSE_RAW';
                WHEN 12 THEN UPDATE investment_os_internal.eodhd_series_gate SET currency='PLN'
                    WHERE provider_symbol='IUIT.LSE';
                WHEN 13 THEN INSERT INTO investment_os_internal.eodhd_series_gate
                    SELECT * FROM investment_os_internal.eodhd_series_gate
                    WHERE provider_symbol='IUIT.LSE' AND indicator_code='DR_SCOPE_ETF_DAILY_CLOSE_RAW';
            END CASE;
            result := investment_os_internal.br_eodhd_approved_route_v1(route_id);
            IF result->'authorized' IS DISTINCT FROM 'false'::jsonb
            THEN RAISE EXCEPTION 'route mutation % unexpectedly authorized',n; END IF;
            RAISE EXCEPTION USING ERRCODE='P0101',MESSAGE='rollback synthetic mutation';
        EXCEPTION WHEN SQLSTATE 'P0101' THEN NULL;
        END;
        IF investment_os_internal.br_eodhd_approved_route_v1(route_id)->'authorized'
            IS DISTINCT FROM 'true'::jsonb THEN RAISE EXCEPTION 'mutation rollback'; END IF;
    END LOOP;
    label := 'investment_os_internal.br_eodhd_approved_route_v1(text)';
    IF has_function_privilege('anon',label,'EXECUTE')
        OR has_function_privilege('authenticated',label,'EXECUTE')
        OR has_function_privilege('service_role',label,'EXECUTE')
    THEN RAISE EXCEPTION 'client ACL'; END IF;
END;
$test$;
