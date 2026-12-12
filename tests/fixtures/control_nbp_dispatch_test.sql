DO $test$
DECLARE
    got jsonb;
    d date := (statement_timestamp() AT TIME ZONE 'Europe/Warsaw')::date;
BEGIN
    -- Choose a preceding valid weekday in the seven-day allowed window.
    d := d - CASE extract(isodow FROM d) WHEN 6 THEN 1 WHEN 7 THEN 2 ELSE 0 END::integer;
    got := investment_os_internal.br_control_dispatch_nbp_pair_v1();
    IF got->>'status'<>'BLOCKED_CONFIGURATION' THEN RAISE EXCEPTION 'CONFIG_GATE'; END IF;
    INSERT INTO vault.decrypted_secrets VALUES ('br_control_nbp_daily_route_v1',
        '{"process_id":"B.NBP.CAPTURE.001","transport_kind":"DIRECT_PAIR","approved":true,"enabled":true}');
    got := investment_os_internal.br_control_dispatch_nbp_pair_v1();
    IF got->>'status'<>'BLOCKED_AUTHORIZATION' THEN RAISE EXCEPTION 'SOURCE_GATE'; END IF;
    INSERT INTO public.market_source_candidates VALUES ('DR_RAW_NBP_USDPLN_MID',
        'NBP official Table A HTML manual','APPROVED',0,'NBP_AUTO_DUAL_V2');
    INSERT INTO public.market_indicators SELECT 'DR_RAW_NBP_'||c||'PLN_MID',true
        FROM unnest(ARRAY['EUR','GBP','CHF','JPY','CNY']) c;
    INSERT INTO public.market_source_candidates SELECT indicator_code,
        'NBP official Table A API + HTML daily','APPROVED',0,'' FROM public.market_indicators;
    got := investment_os_internal.br_control_dispatch_nbp_pair_v1();
    IF got->>'status'<>'NO_DUE_OCCURRENCE' THEN RAISE EXCEPTION 'CALENDAR_GATE'; END IF;
    INSERT INTO public.ci_nbp_occurrence VALUES (100,'NBP_FX',d,'DR_RAW_NBP_USDPLN_MID',
        'NBP official Table A HTML manual','DUE',statement_timestamp(),ARRAY[d]);
    INSERT INTO cron.job VALUES (true,'SELECT legacy_nbp_tick()');
    got := investment_os_internal.br_control_dispatch_nbp_pair_v1();
    IF got->>'status'<>'PENDING_OR_LEGACY_ACTIVE' THEN RAISE EXCEPTION 'LEGACY_GATE'; END IF;
    DELETE FROM cron.job;
    INSERT INTO radar_runtime.nbp_fetch_log VALUES ('SMOKE_PASS',statement_timestamp()),
        ('SMOKE_PASS',statement_timestamp());
    got := investment_os_internal.br_control_dispatch_nbp_pair_v1();
    IF got->>'status'<>'DAILY_REQUEST_CAP' THEN RAISE EXCEPTION 'BUDGET_GATE'; END IF;
    DELETE FROM radar_runtime.nbp_fetch_log;
    IF EXISTS(SELECT 1 FROM net.ci_requests) THEN RAISE EXCEPTION 'EARLY_NETWORK'; END IF;
    got := investment_os_internal.br_control_dispatch_nbp_pair_v1();
    IF got->>'status'<>'REQUESTED'
       OR (SELECT count(*) FROM net.ci_requests)<>2
       OR NOT EXISTS (
           SELECT 1 FROM investment_os_internal.br_control_execution_v1 e
           JOIN net.ci_requests a ON a.id=e.request_id
           JOIN net.ci_requests h ON h.id=e.secondary_request_id
           WHERE e.execution_id=(got->>'execution_id')::uuid AND e.occurrence_id=100
             AND e.expected_date=d AND e.claimed_at IS NULL
             AND a.url='https://api.nbp.pl/api/exchangerates/tables/a/'||d||'/'||d||'/?format=json'
             AND h.url='https://nbp.pl/statystyka-i-sprawozdawczosc/kursy/tabela-a/'
       ) THEN RAISE EXCEPTION 'PAIR_RESERVATION'; END IF;
    got := investment_os_internal.br_control_dispatch_nbp_pair_v1();
    IF got->>'status'<>'PENDING_OR_LEGACY_ACTIVE'
       OR (SELECT count(*) FROM net.ci_requests)<>2 THEN RAISE EXCEPTION 'PAIR_REPLAY'; END IF;
END
$test$;
