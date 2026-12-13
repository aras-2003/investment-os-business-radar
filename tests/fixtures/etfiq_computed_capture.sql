-- Synthetic data only. Test a complete three-window VOO page.
DO $test$
DECLARE
    url text := 'https://etfiq.com/markets/';
    response_hash text := repeat('a', 64);
    rows jsonb;
    result jsonb;
    scenario record;
    rejected boolean;
BEGIN
    SELECT jsonb_agg(jsonb_build_object(
        'code', 'DR_EQ_VOO_TR' || window_code,
        'date', '2024-01-12',
        'value', 2.5,
        'source_url', url,
        'release_reference', 'ETFIQ 2024-01-12',
        'capture_method', 'automated_etfiq_display_metric_v1',
        'window_start', start_date
    ) ORDER BY window_code)
    INTO rows
    FROM (VALUES ('1W', '2024-01-05'), ('1M', '2023-12-12'), ('3M', '2023-10-12'))
        AS windows(window_code, start_date);
    result := investment_os_internal.br_bronze_etfiq_computed_capture_v1(url, response_hash, rows);
    IF result->>'response_sha256' IS DISTINCT FROM response_hash
        OR result->>'body_retained' IS DISTINCT FROM 'false'
        OR jsonb_array_length(result->'rows') <> 3
        OR result->>'projection_sha256' IS DISTINCT FROM
            encode(sha256(convert_to((result->'rows')::text, 'UTF8')), 'hex')
    THEN RAISE EXCEPTION 'ETFIQ_CAPTURE_TEST_ENVELOPE'; END IF;
    IF result IS DISTINCT FROM investment_os_internal.br_bronze_etfiq_computed_capture_v1(
        url, response_hash,
        (SELECT jsonb_agg(r ORDER BY ord DESC) FROM jsonb_array_elements(rows) WITH ORDINALITY t(r, ord))
    ) THEN RAISE EXCEPTION 'ETFIQ_CAPTURE_TEST_ORDER'; END IF;
    FOR scenario IN SELECT * FROM (VALUES
        (url, response_hash, rows - 0),
        (url, response_hash, jsonb_set(rows, '{0}', rows->1)),
        (url, 'invalid', rows),
        (url, response_hash, jsonb_set(rows, '{0,raw_price}', '100'::jsonb)),
        (url, response_hash, jsonb_set(rows, '{0,reason}', '"arbitrary"'::jsonb)),
        (url, response_hash, jsonb_set(rows, '{0,source_url}', '"https://example.invalid"'::jsonb)),
        (url, response_hash, jsonb_set(rows, '{0,date}', '"2024-01-11"'::jsonb)),
        ('https://example.invalid', response_hash, rows)
    ) AS cases(url, response_hash, rows)
    LOOP
        rejected := false;
        BEGIN
            PERFORM investment_os_internal.br_bronze_etfiq_computed_capture_v1(
                scenario.url, scenario.response_hash, scenario.rows);
        EXCEPTION WHEN raise_exception THEN
            rejected := true;
        END;
        IF NOT rejected THEN RAISE EXCEPTION 'ETFIQ_CAPTURE_TEST_INVALID_ACCEPTED'; END IF;
    END LOOP;
    IF has_function_privilege('anon',
        'investment_os_internal.br_bronze_etfiq_computed_capture_v1(text,text,jsonb)', 'EXECUTE')
        OR has_function_privilege('authenticated',
        'investment_os_internal.br_bronze_etfiq_computed_capture_v1(text,text,jsonb)', 'EXECUTE')
        OR has_function_privilege('service_role',
        'investment_os_internal.br_bronze_etfiq_computed_capture_v1(text,text,jsonb)', 'EXECUTE')
    THEN RAISE EXCEPTION 'ETFIQ_CAPTURE_TEST_ACL'; END IF;
END;
$test$;
