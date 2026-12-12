-- Non-activating TEST candidate: derive six typed facts directly from the two raw bodies.
CREATE FUNCTION investment_os_internal.br_nbp_parse_daily_pair_v1(
    p_api text,
    p_html text,
    p_day date
)
RETURNS jsonb
LANGUAGE plpgsql
IMMUTABLE
SECURITY INVOKER
SET search_path = ''
AS $function$
DECLARE
    t jsonb;
    ref text;
    heading_count integer;
    heading_day text;
    result jsonb;
    matched integer;
BEGIN
    IF p_api IS NULL OR p_html IS NULL OR p_day IS NULL
       OR octet_length(p_api) NOT BETWEEN 1 AND 65536
       OR octet_length(p_html) NOT BETWEEN 1 AND 524288
       OR extract(isodow FROM p_day) NOT BETWEEN 1 AND 5
       OR NOT (p_api IS JSON ARRAY WITH UNIQUE KEYS) THEN
        RAISE EXCEPTION 'NBP_DAILY_BODY_OR_DATE';
    END IF;
    IF jsonb_array_length(p_api::jsonb) <> 1 THEN
        RAISE EXCEPTION 'NBP_DAILY_API_TABLE_COUNT';
    END IF;
    t := p_api::jsonb->0;
    IF t->>'table' IS DISTINCT FROM 'A'
       OR t->>'effectiveDate' IS DISTINCT FROM p_day::text
       OR coalesce(t->>'no','') !~ '^[0-9]{3}/A/NBP/[0-9]{4}$'
       OR right(t->>'no',4) IS DISTINCT FROM extract(year FROM p_day)::text
       OR substring(t->>'no',1,3)::integer NOT BETWEEN 1 AND 266
       OR jsonb_typeof(t->'rates') IS DISTINCT FROM 'array' THEN
        RAISE EXCEPTION 'NBP_DAILY_API_IDENTITY';
    END IF;
    IF jsonb_array_length(t->'rates') NOT BETWEEN 6 AND 100
       OR EXISTS (
           SELECT 1 FROM jsonb_array_elements(t->'rates') r
           WHERE coalesce(r->>'code','') !~ '^[A-Z]{3}$'
       )
       OR (SELECT count(DISTINCT r->>'code') FROM jsonb_array_elements(t->'rates') r)
          <> jsonb_array_length(t->'rates') THEN
        RAISE EXCEPTION 'NBP_DAILY_API_CURRENCY_SCOPE';
    END IF;
    SELECT count(*),max(m[1]),max(m[2]) INTO heading_count,ref,heading_day
    FROM regexp_matches(p_html,
        '<h1[^>]*>Tabela nr ([0-9]{3}/A/NBP/[0-9]{4}) z dnia ([0-9]{4}-[0-9]{2}-[0-9]{2})</h1>',
        'g') m;
    IF heading_count <> 1 OR ref IS DISTINCT FROM t->>'no'
       OR heading_day IS DISTINCT FROM p_day::text THEN
        RAISE EXCEPTION 'NBP_DAILY_HTML_IDENTITY';
    END IF;
    WITH wanted(code,ord,multiplier) AS (
        VALUES ('USD',1,1),('EUR',2,1),('GBP',3,1),('CHF',4,1),('JPY',5,100),('CNY',6,1)
    ), api AS (
        SELECT r->>'code' AS code, r->'mid' AS mid
        FROM jsonb_array_elements(t->'rates') r
    ), html AS (
        SELECT m[2] AS code,m[1] AS unit_text,replace(m[3],',','.')::numeric AS mid
        FROM regexp_matches(p_html,
            '<tr>[[:space:]]*<td>[^<]*</td>[[:space:]]*<td>([0-9]+)[[:space:]]+'
            '(USD|EUR|GBP|CHF|JPY|CNY)</td>[[:space:]]*<td>([0-9]+,[0-9]{4})</td>[[:space:]]*</tr>',
            'g') m
    ), checked AS (
        SELECT w.code,w.ord,a.mid::numeric AS rate
        FROM wanted w JOIN api a USING(code) JOIN html h USING(code)
        WHERE jsonb_typeof(a.mid)='number'
          AND a.mid::text ~ '^[0-9]+([.][0-9]{1,8})?$'
          AND a.mid::numeric BETWEEN 0.00000001 AND 10000
          AND h.unit_text=w.multiplier::text
          AND h.mid/w.multiplier=a.mid::numeric
          AND (SELECT count(*) FROM html z WHERE z.code=w.code)=1
    )
    SELECT count(*),jsonb_agg(jsonb_build_object(
        'indicator_code','DR_RAW_NBP_'||code||'PLN_MID',
        'value',rate,'unit','PLN_PER_'||code) ORDER BY ord)
    INTO matched,result FROM checked;
    IF matched <> 6 THEN
        RAISE EXCEPTION 'NBP_DAILY_PAIR_PARITY';
    END IF;
    RETURN jsonb_build_object('date',p_day,'table_number',ref,'facts',result);
END;
$function$;
REVOKE ALL ON FUNCTION investment_os_internal.br_nbp_parse_daily_pair_v1(text,text,date)
    FROM PUBLIC, anon, authenticated, service_role;
