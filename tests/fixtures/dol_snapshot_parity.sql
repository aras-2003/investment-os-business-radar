-- Synthetic, deliberately invented claims values; no production data.
-- Requires the candidate function and isolated PostgreSQL with Supabase roles.
DO $test$
DECLARE
    body text := '<r539cyNational rundate="1/18/2024">'
        || '<week><weekEnded>01/06/2024</weekEnded><InitialClaims>'
        || '<SA4WK>123,456</SA4WK><SA>123000</SA><NSA>124000</NSA>'
        || '</InitialClaims></week>'
        || '<week><weekEnded>01/13/2024</weekEnded><InitialClaims>'
        || '<SA4WK>124000</SA4WK><SA>125000</SA><NSA>126000</NSA>'
        || '</InitialClaims></week>'
        || '<week><weekEnded>01/20/2024</weekEnded><InitialClaims>'
        || '<SA4WK/><SA/><NSA/></InitialClaims></week></r539cyNational>';
    result jsonb;
    scenario record;
    failure text;
BEGIN
    result := investment_os_internal.br_bronze_dol_parse_snapshot_v1(body, DATE '2024-01-18');
    IF result IS DISTINCT FROM jsonb_build_object(
        'contract', 'dol_bronze_snapshot_v1',
        'run_date', '2024-01-18',
        'populated_weeks', 2,
        'empty_trailing_weeks', 1,
        'total_weeks', 3,
        'latest_populated_week', '2024-01-13',
        'timestamp_basis', 'CURRENT_SNAPSHOT_RUN_DATE_NOT_RELEASE_VINTAGE',
        'rows', jsonb_build_array(
            jsonb_build_object('date', '2024-01-06', 'value', 123456,
                'unit', 'PERSONS', 'series', 'INITIAL_CLAIMS_SA_MA4',
                'source_field', 'InitialClaims/SA4WK'),
            jsonb_build_object('date', '2024-01-13', 'value', 124000,
                'unit', 'PERSONS', 'series', 'INITIAL_CLAIMS_SA_MA4',
                'source_field', 'InitialClaims/SA4WK')
        )
    ) THEN RAISE EXCEPTION 'DOL_TEST_POSITIVE_MISMATCH'; END IF;
    IF result IS DISTINCT FROM
        investment_os_internal.br_bronze_dol_parse_snapshot_v1(body, DATE '2024-01-18')
    THEN RAISE EXCEPTION 'DOL_TEST_REPLAY_MISMATCH'; END IF;

    FOR scenario IN SELECT * FROM (VALUES
        (NULL::text, DATE '2024-01-18', 'DOL_BODY_SIZE_OR_DATE'),
        (body, NULL::date, 'DOL_BODY_SIZE_OR_DATE'),
        (body, DATE '2024-01-17', 'DOL_FUTURE_RUN_DATE'),
        ('<!DOCTYPE r539cyNational>' || body, DATE '2024-01-18', 'DOL_XML_UNSAFE_DECLARATION'),
        (body || '<broken', DATE '2024-01-18', 'DOL_XML_INVALID'),
        (body || ' SQLSTATE', DATE '2024-01-18', 'DOL_PROVIDER_BACKEND_ERROR'),
        (replace(body, 'r539cyNational', 'notNational'), DATE '2024-01-18', 'DOL_NATIONAL_ROOT_OR_SCOPE'),
        (replace(body, '01/13/2024', '01/14/2024'), DATE '2024-01-18', 'DOL_WEEK_SEQUENCE'),
        (replace(body, '01/13/2024', '01/06/2024'), DATE '2024-01-18', 'DOL_WEEK_SEQUENCE'),
        (replace(body, '123,456', '12,34'), DATE '2024-01-18', 'DOL_INVALID_CLAIMS_VALUE'),
        (replace(body, '123,456', '0'), DATE '2024-01-18', 'DOL_CLAIMS_RANGE'),
        (replace(body, '<SA>123000</SA>', ''), DATE '2024-01-18', 'DOL_MISSING_POPULATED_FIELD'),
        (replace(body, '<SA>123000</SA>', '<SA>123000</SA><SA>123000</SA>'),
            DATE '2024-01-18', 'DOL_DUPLICATE_OR_MISSING_FIELD'),
        (replace(body, '<SA4WK/><SA/><NSA/>',
            '<SA4WK>1</SA4WK><SA>1</SA><NSA>1</NSA>'),
            DATE '2024-01-18', 'DOL_FUTURE_POPULATED_WEEK'),
        (replace(body, '<SA4WK>123,456</SA4WK><SA>123000</SA><NSA>124000</NSA>',
            '<SA4WK/><SA/><NSA/>'),
            DATE '2024-01-18', 'DOL_POPULATED_AFTER_EMPTY_WEEK')
    ) AS cases(xml_body, observed_date, expected_error)
    LOOP
        failure := NULL;
        BEGIN
            PERFORM investment_os_internal.br_bronze_dol_parse_snapshot_v1(
                scenario.xml_body, scenario.observed_date);
        EXCEPTION WHEN OTHERS THEN
            GET STACKED DIAGNOSTICS failure = MESSAGE_TEXT;
        END;
        IF failure IS DISTINCT FROM scenario.expected_error THEN
            RAISE EXCEPTION 'DOL_TEST_EXPECTED_ERROR: expected %, got %',
                scenario.expected_error, failure;
        END IF;
    END LOOP;
    IF has_function_privilege('anon',
        'investment_os_internal.br_bronze_dol_parse_snapshot_v1(text,date)', 'EXECUTE')
       OR has_function_privilege('authenticated',
        'investment_os_internal.br_bronze_dol_parse_snapshot_v1(text,date)', 'EXECUTE')
    THEN RAISE EXCEPTION 'DOL_TEST_ACL'; END IF;
END;
$test$;
