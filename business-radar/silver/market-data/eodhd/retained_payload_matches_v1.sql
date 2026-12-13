CREATE FUNCTION investment_os_internal.br_silver_eodhd_retained_payload_matches_v1(
    p_body text,
    p_body_sha256 text,
    p_expected date[],
    p_raw_sha256 text,
    p_adjusted_sha256 text
)
RETURNS boolean
LANGUAGE plpgsql
IMMUTABLE
SECURITY INVOKER
SET search_path = ''
SET DateStyle = 'ISO, YMD'
AS $function$
DECLARE
    payload jsonb;
    actual date[];
    valid boolean;
    raw_rows jsonb;
    adjusted_rows jsonb;
BEGIN
    IF (octet_length(p_body) BETWEEN 1 AND 1048576
        AND cardinality(p_expected) BETWEEN 1 AND 260
        AND encode(sha256(convert_to(p_body, 'UTF8')), 'hex') = p_body_sha256
        AND p_raw_sha256 IS NOT NULL AND p_adjusted_sha256 IS NOT NULL) IS NOT TRUE THEN
        RETURN false;
    END IF;
    payload := p_body::jsonb;
    IF jsonb_typeof(payload) IS DISTINCT FROM 'array' THEN
        RETURN false;
    END IF;
    IF jsonb_array_length(payload) <> cardinality(p_expected) THEN
        RETURN false;
    END IF;
    IF EXISTS (
        SELECT 1 FROM jsonb_array_elements(payload) x
        WHERE (jsonb_typeof(x)='object' AND jsonb_typeof(x->'date')='string'
            AND x->>'date' ~ '^[0-9]{4}-[0-9]{2}-[0-9]{2}$'
            AND jsonb_typeof(x->'open')='number' AND jsonb_typeof(x->'high')='number'
            AND jsonb_typeof(x->'low')='number' AND jsonb_typeof(x->'close')='number'
            AND jsonb_typeof(x->'adjusted_close')='number'
            AND jsonb_typeof(x->'volume')='number') IS NOT TRUE
    ) THEN RETURN false; END IF;
    WITH typed AS (
        SELECT ord, (x->>'date')::date AS session_date,
            (x->>'open')::numeric AS o, (x->>'high')::numeric AS h,
            (x->>'low')::numeric AS l, (x->>'close')::numeric AS c,
            (x->>'adjusted_close')::numeric AS a, (x->>'volume')::numeric AS v
        FROM jsonb_array_elements(payload) WITH ORDINALITY AS r(x, ord)
    )
    SELECT array_agg(session_date ORDER BY ord),
        bool_and(coalesce(o > 0 AND h > 0 AND l > 0 AND c > 0 AND a > 0
            AND greatest(o,h,l,c,a) < 'Infinity'::numeric
            AND h >= greatest(o,c,l) AND l <= least(o,c,h)
            AND v >= 0 AND v < 'Infinity'::numeric AND v = trunc(v), false)),
        jsonb_agg(jsonb_build_object('date',session_date,'value',trim_scale(c)) ORDER BY ord),
        jsonb_agg(jsonb_build_object('date',session_date,'value',trim_scale(a)) ORDER BY ord)
    INTO actual, valid, raw_rows, adjusted_rows
    FROM typed;
    RETURN coalesce(valid AND actual = p_expected
        AND p_expected = ARRAY(SELECT DISTINCT d FROM unnest(p_expected) AS s(d) ORDER BY d)
        AND NOT EXISTS (SELECT 1 FROM unnest(p_expected) d WHERE NOT isfinite(d) OR d IS NULL)
        AND encode(sha256(convert_to(raw_rows::text,'UTF8')),'hex') = p_raw_sha256
        AND encode(sha256(convert_to(adjusted_rows::text,'UTF8')),'hex') = p_adjusted_sha256, false);
EXCEPTION WHEN invalid_text_representation OR invalid_datetime_format OR datetime_field_overflow
    OR numeric_value_out_of_range OR invalid_parameter_value THEN
    RETURN false;
END;
$function$;
REVOKE ALL ON FUNCTION investment_os_internal.br_silver_eodhd_retained_payload_matches_v1(
    text,text,date[],text,text
) FROM PUBLIC, anon, authenticated, service_role;
