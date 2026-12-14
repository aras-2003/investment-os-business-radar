-- Synthetic data only. Source and capture authenticity are caller responsibilities.
DO $test$
DECLARE
    url text := 'https://etfiq.com/funds/spy/technical/';
    capture_id uuid := '00000000-0000-4000-8000-000000000001';
    cutoff timestamptz := '2024-01-15 18:00:00+00';
    source_rows jsonb := '[{"code":"DR_EQ_SPY_MA200_DISTANCE","date":"2024-01-12",
        "value":2.5,"source_url":"https://etfiq.com/funds/spy/technical/",
        "release_reference":"ETFIQ 2024-01-12","price_basis":"DISTRIBUTION_ADJUSTED",
        "capture_method":"automated_etfiq_display_metric_v1"}]';
    envelope jsonb;
    targets jsonb;
    result jsonb;
    scenario record;
    rejected boolean;
BEGIN
    envelope := investment_os_internal.br_bronze_etfiq_computed_capture_v1(
        url, repeat('a',64), source_rows);
    SELECT jsonb_agg(jsonb_build_object(
        'occurrence_id', id, 'indicator_code', 'DR_EQ_SPY_MA200_DISTANCE',
        'source_date', target_date, 'expected_dates', jsonb_build_array(target_date),
        'source_group', 'ETFIQ_COMPUTED', 'source_provider', 'ETFIQ computed metrics',
        'status', 'DUE', 'next_check_at', '2024-01-15 12:00:00+00'
    ) ORDER BY id) INTO targets
    FROM (VALUES (1, '2024-01-12'), (2, '2024-01-15')) t(id, target_date);
    result := investment_os_internal.br_silver_etfiq_bind_capture_v1(
        capture_id, 10, cutoff, cutoff, envelope, targets);
    IF jsonb_array_length(result) <> 1
        OR result->0->>'occurrence_id' IS DISTINCT FROM '1'
        OR result->0->>'status' IS DISTINCT FROM 'EXACT_VINTAGE'
        OR result->0->'lineage'->>'capture_id' IS DISTINCT FROM capture_id::text
        OR result->0->'lineage'->>'projection_sha256' IS DISTINCT FROM envelope->>'projection_sha256'
    THEN RAISE EXCEPTION 'ETFIQ_BIND_TEST_EXACT'; END IF;
    IF result IS DISTINCT FROM investment_os_internal.br_silver_etfiq_bind_capture_v1(
        capture_id, 10, cutoff, cutoff, envelope, jsonb_build_array(targets->1, targets->0)
    ) THEN RAISE EXCEPTION 'ETFIQ_BIND_TEST_ORDER'; END IF;
    result := investment_os_internal.br_silver_etfiq_bind_capture_v1(
        capture_id, 10, cutoff, cutoff, envelope, jsonb_build_array(targets->1));
    IF result->0->>'status' IS DISTINCT FROM 'STALE_VINTAGE'
        OR result->0->'projection' IS DISTINCT FROM 'null'::jsonb
    THEN RAISE EXCEPTION 'ETFIQ_BIND_TEST_STALE'; END IF;
    IF investment_os_internal.br_silver_etfiq_bind_capture_v1(
        capture_id, 10, cutoff, cutoff, envelope, '[]'::jsonb
    ) IS DISTINCT FROM '[]'::jsonb THEN RAISE EXCEPTION 'ETFIQ_BIND_TEST_NO_DUE'; END IF;
    FOR scenario IN SELECT * FROM (VALUES
        (envelope, targets, cutoff - interval '1 second'),
        (jsonb_set(envelope, '{projection_sha256}', to_jsonb(repeat('b',64))), targets, cutoff),
        (jsonb_set(envelope, '{rows,0,value}', '99'::jsonb), targets, cutoff),
        (envelope, jsonb_build_array(targets->0, targets->0), cutoff),
        (envelope, jsonb_set(targets, '{0,status}', '"RESOLVED"'::jsonb), cutoff),
        (envelope, jsonb_set(targets, '{0,next_check_at}', '"now"'::jsonb), cutoff),
        (envelope, jsonb_set(targets, '{0,next_check_at}', '"2024-01-15 12:00:00"'::jsonb), cutoff),
        (envelope, jsonb_set(targets, '{0,source_provider}', '"other"'::jsonb), cutoff),
        (envelope, jsonb_set(targets, '{0,expected_dates}', '["2024-01-13"]'::jsonb), cutoff),
        (envelope, jsonb_set(targets, '{0,next_check_at}', '"2024-01-16 12:00:00+00"'::jsonb), cutoff)
    ) t(env, due_rows, as_of_time)
    LOOP
        rejected := false;
        BEGIN
            PERFORM investment_os_internal.br_silver_etfiq_bind_capture_v1(
                capture_id, 10, cutoff, scenario.as_of_time, scenario.env, scenario.due_rows);
        EXCEPTION WHEN raise_exception THEN
            rejected := true;
        END;
        IF NOT rejected THEN RAISE EXCEPTION 'ETFIQ_BIND_TEST_INVALID_ACCEPTED'; END IF;
    END LOOP;
    IF has_function_privilege('anon',
        'investment_os_internal.br_silver_etfiq_bind_capture_v1' ||
        '(uuid,bigint,timestamptz,timestamptz,jsonb,jsonb)', 'EXECUTE')
        OR has_function_privilege('authenticated',
        'investment_os_internal.br_silver_etfiq_bind_capture_v1' ||
        '(uuid,bigint,timestamptz,timestamptz,jsonb,jsonb)', 'EXECUTE')
        OR has_function_privilege('service_role',
        'investment_os_internal.br_silver_etfiq_bind_capture_v1' ||
        '(uuid,bigint,timestamptz,timestamptz,jsonb,jsonb)', 'EXECUTE')
    THEN RAISE EXCEPTION 'ETFIQ_BIND_TEST_ACL'; END IF;
END;
$test$;
