-- Compare one immutable Treasury capture to eligible stored H.15 observations.
CREATE FUNCTION investment_os_internal.br_silver_treasury_h15_reconcile_v1(
    p_capture_id uuid,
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
    comparison jsonb;
    summary jsonb;
BEGIN
    evidence:=investment_os_internal.br_silver_treasury_facts_v1(p_capture_id,p_as_of);
    WITH facts AS (
        SELECT (j->>'observation_date')::date AS day,j->>'comparison_code' AS code,
            replace(j->>'comparison_code','DR_RAW_TSY_','') AS maturity,
            (j->>'observed_value')::numeric AS treasury
        FROM jsonb_array_elements(evidence->'facts') j
    ), ranked AS (
        SELECT o.indicator_code,o.observation_date,o.observed_value,o.observation_id,
            dense_rank() OVER(PARTITION BY o.indicator_code,o.observation_date
                ORDER BY o.retrieved_at DESC,o.revision_number DESC) AS vintage_rank
        FROM public.market_observations o JOIN facts f
            ON o.indicator_code=f.code AND o.observation_date=f.day
            AND o.source_series_code=f.maturity
        WHERE o.source_provider='Federal Reserve Board H.15 HTML'
            AND o.quality_status='VERIFIED' AND o.retrieved_at<=p_as_of
            AND (o.published_at IS NULL OR o.published_at<=p_as_of)
    ), latest AS (
        SELECT indicator_code,observation_date,count(DISTINCT observed_value) AS value_count,
            min(observed_value) AS h15,array_agg(observation_id ORDER BY observation_id) AS ids
        FROM ranked WHERE vintage_rank=1 GROUP BY indicator_code,observation_date
    ), compared AS (
        SELECT f.*,h.ids,h.value_count,
            CASE WHEN h.value_count=1 THEN h.h15 END AS h15,
            CASE
                WHEN i.unit IS DISTINCT FROM 'PERCENT'
                    OR i.preferred_source IS DISTINCT FROM 'Federal Reserve Board H.15 HTML'
                    OR i.source_series_code IS DISTINCT FROM f.maturity THEN 'CONTRACT_MISMATCH'
                WHEN h.indicator_code IS NULL THEN 'MISSING_H15'
                WHEN h.value_count<>1 THEN 'CONFLICT'
                WHEN f.treasury=h.h15 THEN 'EXACT'
                ELSE 'MISMATCH'
            END AS status
        FROM facts f LEFT JOIN latest h ON h.indicator_code=f.code AND h.observation_date=f.day
        LEFT JOIN public.market_indicators i ON i.indicator_code=f.code
    )
    SELECT jsonb_agg(jsonb_build_object(
        'observation_date',day,'indicator_code',code,'unit','PERCENT',
        'treasury_value',treasury,'h15_value',h15,'h15_observation_ids',ids,'status',status,
        'delta_bp',CASE WHEN status IN ('EXACT','MISMATCH') THEN (treasury-h15)*100 END)
        ORDER BY day,code),
        jsonb_build_object('total',count(*),
            'exact',count(*) FILTER(WHERE status='EXACT'),
            'missing',count(*) FILTER(WHERE status='MISSING_H15'),
            'conflict',count(*) FILTER(WHERE status='CONFLICT'),
            'mismatch',count(*) FILTER(WHERE status='MISMATCH'),
            'contract_mismatch',count(*) FILTER(WHERE status='CONTRACT_MISMATCH'),
            'max_absolute_delta_bp',max(abs(treasury-h15)*100)
                FILTER(WHERE status IN ('EXACT','MISMATCH')))
    INTO comparison,summary FROM compared;
    RETURN (evidence-'facts'-'contract') || jsonb_build_object(
        'contract','treasury_h15_reconciliation_v1','comparison_provider','Federal Reserve Board H.15 HTML',
        'comparison_as_of',to_char(p_as_of AT TIME ZONE 'UTC','YYYY-MM-DD"T"HH24:MI:SS.US"Z"'),
        'comparison_scope','CURRENT_STORED_H15_VINTAGES_NOT_PIT_CERTIFIED',
        'comparison',comparison,'summary',summary);
END;
$function$;
REVOKE ALL ON FUNCTION investment_os_internal.br_silver_treasury_h15_reconcile_v1(uuid,timestamptz)
    FROM PUBLIC, anon, authenticated, service_role;
