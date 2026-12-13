CREATE FUNCTION investment_os_internal.br_silver_eodhd_close_pair_v1(
    p_instrument_id uuid,
    p_symbol text,
    p_currency text,
    p_as_of timestamptz,
    p_expected date[],
    p_raw jsonb,
    p_adjusted jsonb
)
RETURNS TABLE (
    instrument_id uuid,
    provider_symbol text,
    currency text,
    session_date date,
    raw_close numeric,
    adjusted_close numeric,
    raw_sha256 text,
    adjusted_sha256 text,
    raw_revision integer,
    adjusted_revision integer,
    retrieved_at timestamptz,
    available_at timestamptz
)
LANGUAGE plpgsql
IMMUTABLE
SECURITY INVOKER
SET search_path = ''
SET DateStyle = 'ISO, YMD'
SET TimeZone = 'UTC'
AS $function$
DECLARE
    stamp_pattern constant text :=
        '^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}([.][0-9]{1,6})?(Z|[+-][0-9]{2}:[0-9]{2})$';
    raw_dates date[];
    adjusted_dates date[];
    raw_valid boolean;
    adjusted_valid boolean;
BEGIN
    IF p_instrument_id IS NULL OR p_symbol IS NULL OR p_currency IS NULL
        OR p_as_of IS NULL OR NOT isfinite(p_as_of) OR p_expected IS NULL
        OR cardinality(p_expected) NOT BETWEEN 1 AND 260 THEN
        RETURN;
    END IF;
    -- Only explicit absolute receipt timestamps and ISO dates are permitted.
    IF (p_raw->>'retrieved_at' ~ stamp_pattern
        AND p_adjusted->>'retrieved_at' ~ stamp_pattern
        AND p_raw->>'recorded_at' ~ stamp_pattern
        AND p_adjusted->>'recorded_at' ~ stamp_pattern) IS NOT TRUE THEN
        RETURN;
    END IF;
    IF EXISTS (
        SELECT 1 FROM jsonb_array_elements(jsonb_build_array(p_raw,p_adjusted)) AS v
        WHERE (v->>'window_start' ~ '^[0-9]{4}-[0-9]{2}-[0-9]{2}$'
            AND v->>'window_end' ~ '^[0-9]{4}-[0-9]{2}-[0-9]{2}$'
            AND v->>'last_session' ~ '^[0-9]{4}-[0-9]{2}-[0-9]{2}$'
            AND jsonb_typeof(v->'revision')='number'
            AND v->>'revision' ~ '^[1-9][0-9]*$'
            AND jsonb_typeof(v->'session_count')='number'
            AND v->>'session_count' ~ '^[1-9][0-9]*$') IS NOT TRUE
    ) THEN RETURN; END IF;
    IF (p_raw->>'status' = 'QUALIFIED_VINTAGE'
        AND p_adjusted->>'status' = 'QUALIFIED_VINTAGE'
        AND p_raw->>'symbol' = p_symbol AND p_adjusted->>'symbol' = p_symbol
        AND p_raw->>'currency' = p_currency AND p_adjusted->>'currency' = p_currency
        AND p_raw->>'retrieved_at' = p_adjusted->>'retrieved_at'
        AND (p_raw->>'retrieved_at')::timestamptz <= (p_raw->>'recorded_at')::timestamptz
        AND (p_adjusted->>'retrieved_at')::timestamptz <= (p_adjusted->>'recorded_at')::timestamptz
        AND (p_raw->>'recorded_at')::timestamptz <= p_as_of
        AND (p_adjusted->>'recorded_at')::timestamptz <= p_as_of
        AND (p_raw->>'revision')::integer > 0 AND (p_adjusted->>'revision')::integer > 0
        AND p_raw->>'window_start' = p_adjusted->>'window_start'
        AND p_raw->>'window_end' = p_adjusted->>'window_end'
        AND p_raw->>'last_session' = p_adjusted->>'last_session'
        AND (p_raw->>'last_session')::date <= ((p_raw->>'retrieved_at')::timestamptz AT TIME ZONE 'UTC')::date
        AND ((p_symbol LIKE '%.LSE'
            AND p_raw->>'indicator_code' = 'DR_SCOPE_ETF_DAILY_CLOSE_RAW'
            AND p_adjusted->>'indicator_code' = 'DR_SCOPE_ETF_DAILY_CLOSE_ADJUSTED')
            OR (p_symbol LIKE '%.WAR'
            AND p_raw->>'indicator_code' = 'DR_SCOPE_PL_PRICE_CLOSE_RAW'
            AND p_adjusted->>'indicator_code' = 'DR_SCOPE_PL_PRICE_CLOSE_ADJ'))) IS NOT TRUE THEN
        RETURN;
    END IF;
    IF (jsonb_typeof(p_raw->'rows') = 'array'
        AND jsonb_typeof(p_adjusted->'rows') = 'array'
        AND encode(sha256(convert_to((p_raw->'rows')::text, 'UTF8')), 'hex') = p_raw->>'sha256'
        AND encode(sha256(convert_to((p_adjusted->'rows')::text, 'UTF8')), 'hex') = p_adjusted->>'sha256'
        AND jsonb_array_length(p_raw->'rows') = cardinality(p_expected)
        AND jsonb_array_length(p_adjusted->'rows') = cardinality(p_expected)
        AND (p_raw->>'session_count')::integer = cardinality(p_expected)
        AND (p_adjusted->>'session_count')::integer = cardinality(p_expected)) IS NOT TRUE THEN
        RETURN;
    END IF;
    SELECT array_agg((x->>'date')::date ORDER BY ord),
        bool_and(coalesce(jsonb_typeof(x)='object' AND jsonb_typeof(x->'date')='string'
            AND x->>'date' ~ '^[0-9]{4}-[0-9]{2}-[0-9]{2}$' AND jsonb_typeof(x->'value')='number'
            AND (x->>'value')::numeric > 0
            AND (x->>'value')::numeric < 'Infinity'::numeric, false))
    INTO raw_dates, raw_valid
    FROM jsonb_array_elements(p_raw->'rows') WITH ORDINALITY AS r(x, ord);
    SELECT array_agg((x->>'date')::date ORDER BY ord),
        bool_and(coalesce(jsonb_typeof(x)='object' AND jsonb_typeof(x->'date')='string'
            AND x->>'date' ~ '^[0-9]{4}-[0-9]{2}-[0-9]{2}$' AND jsonb_typeof(x->'value')='number'
            AND (x->>'value')::numeric > 0
            AND (x->>'value')::numeric < 'Infinity'::numeric, false))
    INTO adjusted_dates, adjusted_valid
    FROM jsonb_array_elements(p_adjusted->'rows') WITH ORDINALITY AS r(x, ord);
    IF (raw_valid AND adjusted_valid AND raw_dates = p_expected AND adjusted_dates = p_expected
        AND p_expected = ARRAY(SELECT DISTINCT d FROM unnest(p_expected) AS s(d) ORDER BY d)
        AND NOT EXISTS (SELECT 1 FROM unnest(p_expected) AS d WHERE NOT isfinite(d) OR d IS NULL)
        AND p_expected[1] >= (p_raw->>'window_start')::date
        AND p_expected[cardinality(p_expected)] = (p_raw->>'last_session')::date
        AND p_expected[cardinality(p_expected)] <= (p_raw->>'window_end')::date) IS NOT TRUE THEN
        RETURN;
    END IF;
    RETURN QUERY
    SELECT p_instrument_id, p_symbol, p_currency, (r.x->>'date')::date,
        (r.x->>'value')::numeric, (a.x->>'value')::numeric,
        p_raw->>'sha256', p_adjusted->>'sha256',
        (p_raw->>'revision')::integer, (p_adjusted->>'revision')::integer,
        (p_raw->>'retrieved_at')::timestamptz,
        greatest((p_raw->>'recorded_at')::timestamptz, (p_adjusted->>'recorded_at')::timestamptz)
    FROM jsonb_array_elements(p_raw->'rows') WITH ORDINALITY AS r(x, ord)
    JOIN jsonb_array_elements(p_adjusted->'rows') WITH ORDINALITY AS a(x, ord) USING (ord)
    ORDER BY r.ord;
EXCEPTION WHEN invalid_text_representation OR invalid_datetime_format OR datetime_field_overflow
    OR numeric_value_out_of_range OR invalid_parameter_value THEN
    RETURN;
END;
$function$;
REVOKE ALL ON FUNCTION investment_os_internal.br_silver_eodhd_close_pair_v1(
    uuid, text, text, timestamptz, date[], jsonb, jsonb
) FROM PUBLIC, anon, authenticated, service_role;
