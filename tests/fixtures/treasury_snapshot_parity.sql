-- Synthetic, deliberately invented nominal yields. No network or persistent data.
DO $test$
DECLARE
    head text := '<QR_BC_CM><LIST_G_WEEK_OF_MONTH><G_WEEK_OF_MONTH><LIST_G_NEW_DATE>';
    tail text := '</LIST_G_NEW_DATE></G_WEEK_OF_MONTH></LIST_G_WEEK_OF_MONTH></QR_BC_CM>';
    row_xml text := '<G_NEW_DATE><BID_CURVE_DATE>02-FEB-24</BID_CURVE_DATE>'
        || '<LIST_G_BC_CAT><G_BC_CAT><BC_3MONTH>4.25</BC_3MONTH><BC_2YEAR>4.00</BC_2YEAR>'
        || '<BC_10YEAR>3.75</BC_10YEAR><BC_30YEAR>4.5</BC_30YEAR>'
        || '</G_BC_CAT></LIST_G_BC_CAT></G_NEW_DATE>';
    body text;
    result jsonb;
    scenario record;
    failure text;
BEGIN
    body := head || row_xml || tail;
    result := investment_os_internal.br_bronze_treasury_parse_snapshot_v1(body, DATE '2024-02-05');
    IF result IS DISTINCT FROM jsonb_build_object(
        'contract', 'treasury_bronze_static_snapshot_v1',
        'observed_date', '2024-02-05',
        'row_count', 1,
        'latest_observation_date', '2024-02-02',
        'unit', 'PERCENT',
        'timestamp_basis', 'CURRENT_SNAPSHOT_PUBLICATION_UNKNOWN',
        'rows', jsonb_build_array(jsonb_build_object(
            'date', '2024-02-02', 'BC_3MONTH', 4.25, 'BC_2YEAR', 4,
            'BC_10YEAR', 3.75, 'BC_30YEAR', 4.5))
    ) THEN RAISE EXCEPTION 'TREASURY_TEST_POSITIVE_MISMATCH'; END IF;
    IF result IS DISTINCT FROM
        investment_os_internal.br_bronze_treasury_parse_snapshot_v1(body, DATE '2024-02-05')
    THEN RAISE EXCEPTION 'TREASURY_TEST_REPLAY_MISMATCH'; END IF;
    result := investment_os_internal.br_bronze_treasury_parse_snapshot_v1(
        head || row_xml || replace(row_xml, '02-FEB-24', '05-FEB-24') || tail, DATE '2024-02-05');
    IF (result->>'row_count')::integer <> 2 OR result->>'latest_observation_date' <> '2024-02-05'
    THEN RAISE EXCEPTION 'TREASURY_TEST_MULTIROW'; END IF;

    FOR scenario IN SELECT * FROM (VALUES
        (NULL::text, DATE '2024-02-05', 'TREASURY_BODY_SIZE_OR_DATE'),
        (body, NULL::date, 'TREASURY_BODY_SIZE_OR_DATE'),
        ('<!DOCTYPE QR_BC_CM>' || body, DATE '2024-02-05', 'TREASURY_UNSAFE_XML'),
        (body || '<broken', DATE '2024-02-05', 'TREASURY_INVALID_XML'),
        (replace(body, 'QR_BC_CM', 'other'), DATE '2024-02-05', 'TREASURY_EMPTY_OR_WRONG_ROOT'),
        (replace(body, '02-FEB-24', '06-FEB-24'), DATE '2024-02-05', 'TREASURY_DATE_SCOPE_OR_ORDER'),
        (head || row_xml || row_xml || tail, DATE '2024-02-05', 'TREASURY_DATE_SCOPE_OR_ORDER'),
        (replace(body, '02-FEB-24', '02-XXX-24'), DATE '2024-02-05', 'TREASURY_DATE_FORMAT'),
        (replace(body, '<BC_3MONTH>4.25</BC_3MONTH>', ''), DATE '2024-02-05',
            'TREASURY_SCOPE_OR_FIELD_COUNT'),
        (replace(body, '4.25', 'NaN'), DATE '2024-02-05', 'TREASURY_MISSING_OR_INVALID_VALUE'),
        (replace(body, '4.25', '50.01'), DATE '2024-02-05', 'TREASURY_VALUE_RANGE'),
        (replace(body, '4.25', ''), DATE '2024-02-05', 'TREASURY_MISSING_OR_INVALID_VALUE')
    ) AS cases(xml_body, observed_date, expected_error)
    LOOP
        failure := NULL;
        BEGIN
            PERFORM investment_os_internal.br_bronze_treasury_parse_snapshot_v1(
                scenario.xml_body, scenario.observed_date);
        EXCEPTION WHEN OTHERS THEN
            GET STACKED DIAGNOSTICS failure = MESSAGE_TEXT;
        END;
        IF failure IS DISTINCT FROM scenario.expected_error THEN
            RAISE EXCEPTION 'TREASURY_TEST_EXPECTED_ERROR: expected %, got %',
                scenario.expected_error, failure;
        END IF;
    END LOOP;
    IF has_function_privilege('anon',
        'investment_os_internal.br_bronze_treasury_parse_snapshot_v1(text,date)', 'EXECUTE')
       OR has_function_privilege('authenticated',
        'investment_os_internal.br_bronze_treasury_parse_snapshot_v1(text,date)', 'EXECUTE')
    THEN RAISE EXCEPTION 'TREASURY_TEST_ACL'; END IF;
END;
$test$;
