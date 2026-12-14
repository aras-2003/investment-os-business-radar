-- Pure decoding of captured response bytes; never confers source or publication authority.
CREATE FUNCTION investment_os_internal.br_bronze_eodhd_decode_close_v1(
    p_body bytea,
    p_sha256 text,
    p_expected date[]
)
RETURNS jsonb
LANGUAGE plpgsql
IMMUTABLE
SECURITY INVOKER
SET search_path = ''
SET DateStyle = 'ISO, YMD'
AS $function$
DECLARE
    payload jsonb;
    actual date[];
    raw_rows jsonb;
    adj_rows jsonb;
    valid boolean;
BEGIN
    IF (octet_length(p_body) BETWEEN 1 AND 1048576
        AND p_sha256 ~ '^[0-9a-f]{64}$'
        AND encode(sha256(p_body),'hex')=p_sha256
        AND cardinality(p_expected) BETWEEN 200 AND 260
        AND array_ndims(p_expected)=1
        AND p_expected=ARRAY(SELECT DISTINCT d FROM unnest(p_expected) d ORDER BY d)
        AND array_position(p_expected,NULL) IS NULL) IS NOT TRUE THEN
        RETURN NULL;
    END IF;
    payload := convert_from(p_body,'UTF8')::jsonb;
    IF jsonb_typeof(payload) IS DISTINCT FROM 'array' THEN RETURN NULL; END IF;
    IF jsonb_array_length(payload)<>cardinality(p_expected) THEN RETURN NULL; END IF;
    IF EXISTS (
        SELECT 1 FROM jsonb_array_elements(payload) x
        WHERE jsonb_typeof(x) IS DISTINCT FROM 'object'
            OR jsonb_typeof(x->'date') IS DISTINCT FROM 'string'
            OR x->>'date' !~ '^[0-9]{4}-[0-9]{2}-[0-9]{2}$'
            OR jsonb_typeof(x->'open') IS DISTINCT FROM 'number'
            OR jsonb_typeof(x->'high') IS DISTINCT FROM 'number'
            OR jsonb_typeof(x->'low') IS DISTINCT FROM 'number'
            OR jsonb_typeof(x->'close') IS DISTINCT FROM 'number'
            OR jsonb_typeof(x->'adjusted_close') IS DISTINCT FROM 'number'
            OR jsonb_typeof(x->'volume') IS DISTINCT FROM 'number'
    ) THEN RETURN NULL; END IF;
    WITH typed AS (
        SELECT ord,(x->>'date')::date AS d,(x->>'open')::numeric AS o,
            (x->>'high')::numeric AS h,(x->>'low')::numeric AS l,(x->>'close')::numeric AS c,
            (x->>'adjusted_close')::numeric AS a,(x->>'volume')::numeric AS v
        FROM jsonb_array_elements(payload) WITH ORDINALITY AS r(x,ord)
    )
    SELECT array_agg(d ORDER BY ord),
        bool_and(o>0 AND h>0 AND l>0 AND c>0 AND a>0
            AND h>=greatest(o,c,l) AND l<=least(o,c,h)
            AND v BETWEEN 0 AND 9007199254740991 AND v=trunc(v)),
        jsonb_agg(jsonb_build_object('date',d,'value',trim_scale(c)) ORDER BY ord),
        jsonb_agg(jsonb_build_object('date',d,'value',trim_scale(a)) ORDER BY ord)
    INTO actual,valid,raw_rows,adj_rows
    FROM typed;
    IF (valid AND actual=p_expected) IS NOT TRUE THEN RETURN NULL; END IF;
    RETURN jsonb_build_object(
        'status','DECODED_NOT_QUALIFIED','session_count',cardinality(actual),'body_sha256',p_sha256,
        'raw_rows',raw_rows,'adjusted_rows',adj_rows,
        'raw_sha256',encode(sha256(convert_to(raw_rows::text,'UTF8')),'hex'),
        'adjusted_sha256',encode(sha256(convert_to(adj_rows::text,'UTF8')),'hex')
    );
EXCEPTION WHEN invalid_text_representation OR invalid_datetime_format OR datetime_field_overflow
    OR numeric_value_out_of_range OR character_not_in_repertoire OR untranslatable_character THEN
    RETURN NULL;
END;
$function$;
REVOKE ALL ON FUNCTION investment_os_internal.br_bronze_eodhd_decode_close_v1(bytea,text,date[])
    FROM PUBLIC, anon, authenticated, service_role;
