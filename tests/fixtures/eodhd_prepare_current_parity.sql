DO $test$
DECLARE
    cap uuid := '00000000-0000-0000-0000-000000000001';
    cutoff timestamptz := TIMESTAMPTZ '2026-01-01 08:01+00';
    first_day date := DATE '2025-01-01';
    last_day date := DATE '2025-12-31';
    selected jsonb;
    result jsonb;
    signature text := 'investment_os_internal.br_silver_eodhd_prepare_current_v1'
        ||'(uuid,text,date,date,timestamptz,jsonb)';
BEGIN
    SELECT jsonb_build_object('DR_SCOPE_ETF_DAILY_CLOSE_RAW',
        jsonb_agg(jsonb_build_object('date',first_day+i,'value',11) ORDER BY i),
        'DR_SCOPE_ETF_DAILY_CLOSE_ADJUSTED',
        jsonb_agg(jsonb_build_object('date',first_day+i,'value',10) ORDER BY i))
    INTO selected FROM generate_series(0,199) i;
    result := investment_os_internal.br_silver_eodhd_prepare_current_v1(
        cap,'SYNTH.LSE',first_day,last_day,cutoff,selected);
    IF result->>'status' IS DISTINCT FROM 'READY_FOR_EXISTING_QUALIFICATION_NOT_PUBLISHED'
        OR result->'series' IS DISTINCT FROM selected THEN RAISE EXCEPTION 'positive parity'; END IF;
    IF investment_os_internal.br_silver_eodhd_prepare_current_v1(
        cap,'SYNTH.LSE',first_day,last_day,cutoff-INTERVAL '1 microsecond',selected) IS NOT NULL
        OR investment_os_internal.br_silver_eodhd_prepare_current_v1(
        cap,'OTHER.LSE',first_day,last_day,cutoff,selected) IS NOT NULL
        OR investment_os_internal.br_silver_eodhd_prepare_current_v1(
        cap,'SYNTH.US',first_day,last_day,cutoff,selected) IS NOT NULL
        THEN RAISE EXCEPTION 'PIT or symbol'; END IF;
    IF investment_os_internal.br_silver_eodhd_prepare_current_v1(
        cap,'SYNTH.LSE',first_day,last_day,cutoff,selected-'DR_SCOPE_ETF_DAILY_CLOSE_ADJUSTED') IS NOT NULL
        OR investment_os_internal.br_silver_eodhd_prepare_current_v1(
        cap,'SYNTH.LSE',first_day,last_day,cutoff,selected||'{"volume":[]}'::jsonb) IS NOT NULL
        OR investment_os_internal.br_silver_eodhd_prepare_current_v1(
        cap,'SYNTH.LSE',first_day,last_day,cutoff,
        jsonb_set(selected,'{DR_SCOPE_ETF_DAILY_CLOSE_RAW,0,value}','12')) IS NOT NULL
        THEN RAISE EXCEPTION 'partial or modified selection'; END IF;
    UPDATE investment_os_internal.eodhd_current_test_gate SET allowed=false;
    IF investment_os_internal.br_silver_eodhd_prepare_current_v1(
        cap,'SYNTH.LSE',first_day,last_day,cutoff,selected) IS NOT NULL
        THEN RAISE EXCEPTION 'approval'; END IF;
    UPDATE investment_os_internal.eodhd_current_test_gate SET allowed=true;
    UPDATE investment_os_internal.br_bronze_capture_v1 SET body=body||decode('00','hex');
    IF investment_os_internal.br_silver_eodhd_prepare_current_v1(
        cap,'SYNTH.LSE',first_day,last_day,cutoff,selected) IS NOT NULL
        THEN RAISE EXCEPTION 'tampered bytes'; END IF;
    IF EXISTS (SELECT 1 FROM unnest(ARRAY['anon','authenticated','service_role']) r
        WHERE has_function_privilege(r,signature,'EXECUTE')) THEN RAISE EXCEPTION 'ACL'; END IF;
END;
$test$;
