-- Synthetic values and dates only. Requires isolated PostgreSQL with Supabase roles.
DO $test$
DECLARE
    base jsonb := '{"code":"DR_EQ_SECTOR_ENERGY_TR1W","date":"2024-01-12",
        "window_start":"2024-01-05","value":2.5,"fund_count":4,
        "release_reference":"ETFIQ 2024-01-12","source_url":"https://etfiq.com/markets/sectors/"}';
    flow_row jsonb := '{"code":"DR_EQ_SECTOR_ENERGY_FLOW1M","date":"2024-01-11",
        "window_start":"2023-12-11","value":null,"reason":"PERCENT_NOT_PUBLISHED",
        "release_reference":"ETFIQ 2024-01-11","source_url":"https://etfiq.com/markets/sectors/",
        "capture_method":"automated_etfiq_flow_display_v1","flow_as_of":"2024-01-11",
        "price_page_date":"2024-01-12","window_basis":"PUBLISHER_PAGE_WINDOW_NOT_FUND_DENOMINATOR",
        "methodology_url":"https://etfiq.com/methodology/flows","flow_source_variant":"hub",
        "funds_with_flow":4,"sector_fund_count":6}';
    result jsonb;
    scenario record;
    rejected boolean;
BEGIN
    result := investment_os_internal.br_silver_etfiq_project_v1(
        jsonb_build_array(base, flow_row), DATE '2024-01-13');
    IF jsonb_array_length(result) <> 2
        OR result->0->>'status' IS DISTINCT FROM 'PERCENT_NOT_PUBLISHED'
        OR result->1->>'observed_value' IS DISTINCT FROM '2.5'
        OR result->0->>'observation_date' IS DISTINCT FROM '2024-01-11'
        OR result->1->>'observation_date' IS DISTINCT FROM '2024-01-12'
        OR result->1->'published_at' IS DISTINCT FROM 'null'::jsonb
        OR result->1->>'source_series_code' IS DISTINCT FROM 'SECTOR_MEDIAN_TR1W'
    THEN RAISE EXCEPTION 'ETFIQ_TEST_PROJECTION'; END IF;
    IF result IS DISTINCT FROM investment_os_internal.br_silver_etfiq_project_v1(
        jsonb_build_array(flow_row, base), DATE '2024-01-13')
    THEN RAISE EXCEPTION 'ETFIQ_TEST_REPLAY'; END IF;
    FOR scenario IN SELECT * FROM (VALUES
        (jsonb_build_array(base, base), DATE '2024-01-13'),
        (jsonb_build_array(base || '{"window_start":"today"}'), DATE '2024-01-13'),
        (jsonb_build_array(flow_row || '{"flow_as_of":"today"}'), DATE '2024-01-13'),
        (jsonb_build_array(base), DATE '2024-01-11'),
        (jsonb_build_array(base), DATE '2024-01-23'),
        (jsonb_build_array(base || '{"fund_count":2}'), DATE '2024-01-13'),
        (jsonb_build_array(base || '{"source_url":"https://example.invalid"}'), DATE '2024-01-13'),
        (jsonb_build_array(base || '{"code":"DR_EQ_UCITS_UNKNOWN"}'), DATE '2024-01-13'),
        (jsonb_build_array(flow_row || '{"flow_as_of":"2024-01-12"}'), DATE '2024-01-13'),
        (jsonb_build_array(flow_row - 'reason'), DATE '2024-01-13'),
        ('[]'::jsonb, DATE '2024-01-13')
    ) AS cases(rows, observed_on)
    LOOP
        rejected := false;
        BEGIN
            PERFORM investment_os_internal.br_silver_etfiq_project_v1(
                scenario.rows, scenario.observed_on);
        EXCEPTION WHEN raise_exception THEN
            rejected := true;
        END;
        IF NOT rejected THEN RAISE EXCEPTION 'ETFIQ_TEST_INVALID_ACCEPTED'; END IF;
    END LOOP;
    IF has_function_privilege('anon',
        'investment_os_internal.br_silver_etfiq_project_v1(jsonb,date)', 'EXECUTE')
       OR has_function_privilege('authenticated',
        'investment_os_internal.br_silver_etfiq_project_v1(jsonb,date)', 'EXECUTE')
    THEN RAISE EXCEPTION 'ETFIQ_TEST_ACL'; END IF;
END;
$test$;
