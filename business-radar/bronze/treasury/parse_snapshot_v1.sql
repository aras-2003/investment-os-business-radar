-- BR-B-TREASURY-01: pure nominal static XML decoder; no I/O or persistence.
CREATE FUNCTION investment_os_internal.br_bronze_treasury_parse_snapshot_v1(
    p_body text,
    p_observed_date date
)
RETURNS jsonb
LANGUAGE plpgsql
IMMUTABLE
SECURITY INVOKER
SET search_path = ''
AS $function$
DECLARE
    doc xml;
    item record;
    parts text[];
    month_number integer;
    observation_date date;
    previous_date date;
    row_count integer := 0;
    rows jsonb := '[]'::jsonb;
BEGIN
    IF p_body IS NULL OR length(p_body) NOT BETWEEN 100 AND 1000000
       OR p_observed_date IS NULL
       OR extract(year FROM p_observed_date) NOT BETWEEN 2000 AND 2069 THEN
        RAISE EXCEPTION 'TREASURY_BODY_SIZE_OR_DATE';
    END IF;
    IF p_body ~* '<!\s*(DOCTYPE|ENTITY)' THEN
        RAISE EXCEPTION 'TREASURY_UNSAFE_XML';
    END IF;
    IF NOT xml_is_well_formed_document(p_body) THEN
        RAISE EXCEPTION 'TREASURY_INVALID_XML';
    END IF;
    doc := xmlparse(document p_body);
    FOR item IN
        SELECT * FROM xmltable(
            '/QR_BC_CM/LIST_G_WEEK_OF_MONTH/G_WEEK_OF_MONTH/LIST_G_NEW_DATE/G_NEW_DATE'
            PASSING doc COLUMNS
                ord FOR ORDINALITY,
                date_text text PATH 'BID_CURVE_DATE[1]',
                date_count integer PATH 'count(BID_CURVE_DATE)',
                short_text text PATH '(LIST_G_BC_CAT/G_BC_CAT/BC_3MONTH)[1]',
                two_text text PATH '(LIST_G_BC_CAT/G_BC_CAT/BC_2YEAR)[1]',
                ten_text text PATH '(LIST_G_BC_CAT/G_BC_CAT/BC_10YEAR)[1]',
                long_text text PATH '(LIST_G_BC_CAT/G_BC_CAT/BC_30YEAR)[1]',
                short_count integer PATH 'count(LIST_G_BC_CAT/G_BC_CAT/BC_3MONTH)',
                two_count integer PATH 'count(LIST_G_BC_CAT/G_BC_CAT/BC_2YEAR)',
                ten_count integer PATH 'count(LIST_G_BC_CAT/G_BC_CAT/BC_10YEAR)',
                long_count integer PATH 'count(LIST_G_BC_CAT/G_BC_CAT/BC_30YEAR)'
        ) AS t
        ORDER BY ord
    LOOP
        row_count := row_count + 1;
        IF row_count > 63 OR item.date_count <> 1 OR item.short_count <> 1
           OR item.two_count <> 1 OR item.ten_count <> 1 OR item.long_count <> 1 THEN
            RAISE EXCEPTION 'TREASURY_SCOPE_OR_FIELD_COUNT';
        END IF;
        parts := regexp_match(item.date_text, '^([0-9]{2})-([A-Z]{3})-([0-9]{2})$');
        IF parts IS NULL THEN
            RAISE EXCEPTION 'TREASURY_DATE_FORMAT';
        END IF;
        month_number := CASE parts[2]
            WHEN 'JAN' THEN 1 WHEN 'FEB' THEN 2 WHEN 'MAR' THEN 3
            WHEN 'APR' THEN 4 WHEN 'MAY' THEN 5 WHEN 'JUN' THEN 6
            WHEN 'JUL' THEN 7 WHEN 'AUG' THEN 8 WHEN 'SEP' THEN 9
            WHEN 'OCT' THEN 10 WHEN 'NOV' THEN 11 WHEN 'DEC' THEN 12
            ELSE 0 END;
        IF month_number = 0 THEN
            RAISE EXCEPTION 'TREASURY_DATE_FORMAT';
        END IF;
        observation_date := make_date(2000 + parts[3]::integer, month_number, parts[1]::integer);
        IF observation_date > p_observed_date OR observation_date < p_observed_date - 62
           OR (previous_date IS NOT NULL AND observation_date <= previous_date) THEN
            RAISE EXCEPTION 'TREASURY_DATE_SCOPE_OR_ORDER';
        END IF;
        previous_date := observation_date;
        IF coalesce(btrim(item.short_text), '') !~ '^-?[0-9]+([.][0-9]+)?$'
           OR coalesce(btrim(item.two_text), '') !~ '^-?[0-9]+([.][0-9]+)?$'
           OR coalesce(btrim(item.ten_text), '') !~ '^-?[0-9]+([.][0-9]+)?$'
           OR coalesce(btrim(item.long_text), '') !~ '^-?[0-9]+([.][0-9]+)?$' THEN
            RAISE EXCEPTION 'TREASURY_MISSING_OR_INVALID_VALUE';
        END IF;
        IF item.short_text::numeric NOT BETWEEN -20 AND 50
           OR item.two_text::numeric NOT BETWEEN -20 AND 50
           OR item.ten_text::numeric NOT BETWEEN -20 AND 50
           OR item.long_text::numeric NOT BETWEEN -20 AND 50 THEN
            RAISE EXCEPTION 'TREASURY_VALUE_RANGE';
        END IF;
        rows := rows || jsonb_build_array(jsonb_build_object(
            'date', observation_date,
            'BC_3MONTH', item.short_text::numeric,
            'BC_2YEAR', item.two_text::numeric,
            'BC_10YEAR', item.ten_text::numeric,
            'BC_30YEAR', item.long_text::numeric
        ));
    END LOOP;
    IF row_count = 0 THEN
        RAISE EXCEPTION 'TREASURY_EMPTY_OR_WRONG_ROOT';
    END IF;
    RETURN jsonb_build_object(
        'contract', 'treasury_bronze_static_snapshot_v1',
        'observed_date', p_observed_date,
        'row_count', row_count,
        'latest_observation_date', previous_date,
        'rows', rows,
        'unit', 'PERCENT',
        'timestamp_basis', 'CURRENT_SNAPSHOT_PUBLICATION_UNKNOWN'
    );
END;
$function$;

REVOKE ALL ON FUNCTION investment_os_internal.br_bronze_treasury_parse_snapshot_v1(text, date)
    FROM PUBLIC, anon, authenticated;
