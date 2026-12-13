CREATE FUNCTION investment_os_internal.br_silver_etfiq_fact_matches_v1(
    p_fact jsonb,
    p_projection jsonb,
    p_event_at timestamptz
)
RETURNS boolean
LANGUAGE sql
IMMUTABLE
SECURITY INVOKER
SET search_path = ''
AS $function$
    SELECT coalesce(
        p_fact->>'indicator_code'=p_projection->>'indicator_code'
        AND p_fact->>'observation_date'=p_projection->>'observation_date'
        AND p_fact->'observed_value'=p_projection->'observed_value'
        AND p_fact->>'source_provider'=p_projection->>'source_provider'
        AND p_fact->>'source_url'=p_projection->>'source_url'
        AND p_fact->>'source_series_code'=p_projection->>'source_series_code'
        AND p_fact->'published_at'='null'::jsonb
        AND p_fact->>'quality_status'='VERIFIED'
        AND (p_fact->>'retrieved_at')::timestamptz<=p_event_at
        AND ((p_fact->'metadata')-ARRAY['capture_batch','capture_method'])=p_projection->'metadata',
        false
    );
$function$;
REVOKE ALL ON FUNCTION investment_os_internal.br_silver_etfiq_fact_matches_v1(jsonb,jsonb,timestamptz)
    FROM PUBLIC, anon, authenticated, service_role;
