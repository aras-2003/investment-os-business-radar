-- P03 candidate: original SEC master index bytes, no I/O or scope lookup.
CREATE FUNCTION investment_os_internal.br_bronze_sec_decode_daily_index_v1(
    p_body bytea, p_date date
)
RETURNS jsonb
LANGUAGE plpgsql
IMMUTABLE
SECURITY INVOKER
SET search_path = ''
AS $$
DECLARE
    body_text text;
    header text;
    marker text := 'CIK|Company Name|Form Type|Date Filed|File Name' || chr(10);
    header_date text[];
    expected_month text;
    source_count integer;
    valid_count integer;
    result jsonb;
BEGIN
    IF p_body IS NULL OR octet_length(p_body) NOT BETWEEN 1000 AND 15000000
        OR p_date IS NULL OR NOT isfinite(p_date) THEN
        RAISE EXCEPTION 'Invalid SEC payload or date';
    END IF;
    body_text := replace(convert_from(p_body, 'UTF8'), chr(13) || chr(10), chr(10));
    IF strpos(body_text, chr(13)) <> 0 OR strpos(body_text, marker) = 0 THEN
        RAISE EXCEPTION 'Invalid SEC index header or newline';
    END IF;
    header := split_part(body_text, marker, 1);
    header_date := regexp_match(
        header, 'Last Data Received:[[:blank:]]*([A-Za-z]{3}) ([0-9]{1,2}), ([0-9]{4})'
    );
    expected_month := (ARRAY['Jan','Feb','Mar','Apr','May','Jun',
        'Jul','Aug','Sep','Oct','Nov','Dec'])[extract(month FROM p_date)::int];
    IF header_date IS NULL OR header_date[1] <> expected_month
        OR header_date[2]::int <> extract(day FROM p_date)
        OR header_date[3]::int <> extract(year FROM p_date) THEN
        RAISE EXCEPTION 'Wrong SEC index vintage';
    END IF;
    body_text := substr(body_text, strpos(body_text, marker) + length(marker));
    IF split_part(body_text, chr(10), 1) !~ '^-+$' THEN
        RAISE EXCEPTION 'Missing SEC index separator';
    END IF;
    body_text := substr(body_text, strpos(body_text, chr(10)) + 1);
    WITH lines AS MATERIALIZED (
        SELECT line, ord
        FROM regexp_split_to_table(body_text, chr(10)) WITH ORDINALITY AS t(line, ord)
        WHERE btrim(line) <> ''
    ), matched AS MATERIALIZED (
        SELECT ord, regexp_match(line,
            '^([0-9]{1,10})[|]([^|]+)[|]([^|]+)[|]([0-9]{8})[|]'
            || 'edgar/data/([0-9]{1,10})/([0-9]{10}-[0-9]{2}-[0-9]{6})[.]txt$') AS a
        FROM lines
    ), dated AS MATERIALIZED (
        SELECT ord, a, make_date(substring(a[4],1,4)::int,
            substring(a[4],5,2)::int, substring(a[4],7,2)::int) AS filed
        FROM matched
        WHERE a IS NOT NULL
    ), qualified AS MATERIALIZED (
        SELECT ord, lpad(a[1],10,'0') AS cik, a[2] AS company,
            a[3] AS form, filed, replace(a[6],'-','') AS accession
        FROM dated
        WHERE a[1]::bigint = a[5]::bigint AND a[1]::bigint > 0 AND filed <= p_date
    )
    SELECT (SELECT count(*) FROM lines), count(*),
        jsonb_agg(jsonb_build_object('issuer_cik',cik,'company_name',company,
            'form',form,'filing_date',to_char(filed,'YYYY-MM-DD'),
            'accession',accession) ORDER BY ord)
    INTO source_count, valid_count, result
    FROM qualified;
    IF source_count <> valid_count OR source_count = 0 THEN
        RAISE EXCEPTION 'Incomplete SEC index parsing';
    END IF;
    RETURN jsonb_build_object('source_rows',source_count,'parsed_rows',valid_count,
        'rows',result);
END;
$$;
REVOKE ALL ON FUNCTION investment_os_internal.br_bronze_sec_decode_daily_index_v1(bytea,date)
FROM PUBLIC, anon, authenticated, service_role;
