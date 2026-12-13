-- Same-snapshot elementary spreads; no canonical metric publication.
CREATE FUNCTION investment_os_internal.br_silver_treasury_spreads_v1(
    p_execution_id uuid,
    p_as_of timestamptz
)
RETURNS jsonb
LANGUAGE plpgsql
STABLE
SECURITY INVOKER
SET search_path = ''
AS $function$
DECLARE
    evidence jsonb;
    spreads jsonb;
BEGIN
    evidence:=investment_os_internal.br_silver_treasury_facts_v1(p_execution_id,p_as_of);
    WITH legs AS (
        SELECT (j->>'observation_date')::date AS observation_date,
            max((j->>'observed_value')::numeric) FILTER (WHERE j->>'source_series_code'='BC_3MONTH') AS y3m,
            max((j->>'observed_value')::numeric) FILTER (WHERE j->>'source_series_code'='BC_2YEAR') AS y2y,
            max((j->>'observed_value')::numeric) FILTER (WHERE j->>'source_series_code'='BC_10YEAR') AS y10y
        FROM jsonb_array_elements(evidence->'facts') j
        GROUP BY (j->>'observation_date')::date
    )
    SELECT jsonb_agg(jsonb_build_object(
        'observation_date',observation_date,'spread_code',v.code,
        'observed_value',v.value,'unit','percentage_points',
        'status',CASE WHEN v.value IS NULL THEN 'UNKNOWN' ELSE 'EVIDENCE_ONLY' END)
        ORDER BY observation_date,v.ord)
    INTO spreads
    FROM legs
    CROSS JOIN LATERAL (VALUES
        (1,'10Y_MINUS_3M',y10y-y3m),(2,'10Y_MINUS_2Y',y10y-y2y)
    ) v(ord,code,value);
    RETURN (evidence-'facts'-'contract') || jsonb_build_object(
        'contract','treasury_silver_spreads_v1','spreads',spreads);
END;
$function$;
REVOKE ALL ON FUNCTION investment_os_internal.br_silver_treasury_spreads_v1(uuid,timestamptz)
    FROM PUBLIC, anon, authenticated, service_role;
