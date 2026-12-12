-- BLS current snapshot; fixed scope and explicit expected release month.
CREATE FUNCTION investment_os_internal.br_bronze_bls_parse_current_v1(p_body text, p_period date)
RETURNS jsonb
LANGUAGE plpgsql
IMMUTABLE
SECURITY INVOKER
SET search_path = ''
AS $$
DECLARE
    payload jsonb;
    s jsonb;
    r jsonb;
    d date;
    sid text;
    vals jsonb := '{}';
    seen text[];
    v numeric;
    i int;
    prev date;
    cur date;
    output jsonb := '[]';
    latest_count int;
    latest_date date;
    start_year integer;
BEGIN
    IF p_body IS NULL OR length(p_body) NOT BETWEEN 100 AND 200000
        OR p_period IS NULL OR p_period <> (date_trunc('month', p_period) + interval '1 month - 1 day')::date THEN
        RAISE EXCEPTION 'Missing BLS response or period';
    END IF;
    start_year := extract(year FROM p_period - interval '3 months')::integer;
    payload := p_body::jsonb;
    IF payload ->> 'status' IS DISTINCT FROM 'REQUEST_SUCCEEDED'
        OR payload -> 'message' IS DISTINCT FROM '[]'::jsonb
        OR jsonb_typeof(payload -> 'Results' -> 'series') IS DISTINCT FROM 'array'
        OR jsonb_array_length(payload -> 'Results' -> 'series') <> 2 THEN
        RAISE EXCEPTION 'BLS API error or unexpected scope';
    END IF;
    FOR s IN SELECT value FROM jsonb_array_elements(payload -> 'Results' -> 'series') LOOP
        sid := s ->> 'seriesID';
        IF sid NOT IN ('CES0000000001', 'LNS14000000') OR sid IS NULL OR vals ? sid
            OR jsonb_typeof(s -> 'data') IS DISTINCT FROM 'array' THEN
            RAISE EXCEPTION 'Unexpected or duplicate BLS series';
        END IF;
        vals := vals || jsonb_build_object(sid, '{}'::jsonb);
        seen := '{}';
        latest_count := 0;
        latest_date := NULL;
        FOR r IN SELECT value FROM jsonb_array_elements(s -> 'data') LOOP
            IF coalesce(r ->> 'year', '') !~ '^[0-9]{4}$'
                OR coalesce(r ->> 'period', '') !~ '^M(0[1-9]|1[0-2])$'
                OR (r ->> 'year')::int < start_year THEN
                RAISE EXCEPTION 'Malformed BLS month/value';
            END IF;
            d := (make_date((r ->> 'year')::int, substring(r ->> 'period', 2)::int, 1)
                + interval '1 month - 1 day')::date;
            IF d > p_period OR d::text = ANY(seen) OR r ->> 'periodName' IS DISTINCT FROM to_char(d, 'FMMonth') THEN
                RAISE EXCEPTION 'Future/duplicate/mismatched BLS month';
            END IF;
            seen := array_append(seen, d::text);
            -- Only the documented historical CPS gap is nonnumeric; never impute it.
            IF sid = 'LNS14000000' AND d = DATE '2025-10-31' AND d < p_period
                AND r ->> 'value' = '-' AND coalesce(r ->> 'latest','false') = 'false'
                AND r -> 'footnotes' @> '[{"code":"9"}]'::jsonb THEN
                CONTINUE;
            END IF;
            IF coalesce(r ->> 'value', '') !~ '^[0-9]+([.][0-9]+)?$' THEN
                RAISE EXCEPTION 'Malformed BLS month/value';
            END IF;
            IF r ->> 'latest' = 'true' THEN
                latest_count := latest_count + 1;
                latest_date := d;
            END IF;
            v := (r ->> 'value')::numeric;
            IF (sid = 'CES0000000001' AND (v <= 0 OR v > 500000 OR trunc(v) <> v))
                OR (sid = 'LNS14000000' AND v NOT BETWEEN 0 AND 100) THEN
                RAISE EXCEPTION 'Invalid BLS unit or range';
            END IF;
            vals := jsonb_set(vals, ARRAY[sid, d::text],
                jsonb_build_object('value', v, 'footnotes', coalesce(r -> 'footnotes', '[]'::jsonb)), true);
        END LOOP;
        IF latest_count <> 1 OR latest_date IS DISTINCT FROM p_period THEN
            RAISE EXCEPTION 'BLS latest month does not match expected publication';
        END IF;
    END LOOP;
    FOR i IN 0..2 LOOP
        cur := (date_trunc('month', p_period) - make_interval(months => i) + interval '1 month - 1 day')::date;
        prev := date_trunc('month', cur)::date - 1;
        IF NOT (vals -> 'CES0000000001' ? cur::text AND vals -> 'CES0000000001' ? prev::text) THEN
            RAISE EXCEPTION 'Missing consecutive BLS payroll months';
        END IF;
        v := (vals -> 'CES0000000001' -> cur::text ->> 'value')::numeric;
        output := output || jsonb_build_array(
            jsonb_build_object('code', 'DR_RAW_PAYROLL_LEVEL', 'date', cur, 'value', v, 'unit', 'THOUSAND_PERSONS',
                'series', 'CES0000000001', 'source_footnotes', vals -> 'CES0000000001' -> cur::text -> 'footnotes'),
            jsonb_build_object('code', 'DR_RAW_PAYROLL_CHANGE', 'date', cur,
                'value', v - (vals -> 'CES0000000001' -> prev::text ->> 'value')::numeric,
                'unit', 'THOUSAND_PERSONS', 'series', 'CES0000000001_CHANGE',
                'derived_from_same_response', true, 'prior_month', prev,
                'prior_level', (vals -> 'CES0000000001' -> prev::text ->> 'value')::numeric, 'current_level', v));
    END LOOP;
    output := output || jsonb_build_array(
        jsonb_build_object('code', 'DR_RAW_UNEMP_RATE', 'date', p_period,
            'value', (vals -> 'LNS14000000' -> p_period::text ->> 'value')::numeric,
            'unit', 'PERCENT', 'series', 'LNS14000000',
            'source_footnotes', vals -> 'LNS14000000' -> p_period::text -> 'footnotes'));
    RETURN output;
END
$$;
REVOKE ALL ON FUNCTION investment_os_internal.br_bronze_bls_parse_current_v1(text, date)
FROM PUBLIC, anon, authenticated, service_role;
