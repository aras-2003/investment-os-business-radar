CREATE FUNCTION investment_os_internal.br_silver_etfiq_project_v1(
    p_rows jsonb,
    p_observed_on date
)
RETURNS jsonb
LANGUAGE plpgsql
IMMUTABLE
SECURITY INVOKER
SET search_path = ''
AS $function$
DECLARE
    result jsonb;
    invalid_count integer;
BEGIN
    IF jsonb_typeof(p_rows) IS DISTINCT FROM 'array'
        OR p_observed_on IS NULL THEN
        RAISE EXCEPTION 'Invalid ETFIQ projection input';
    END IF;
    IF jsonb_array_length(p_rows) NOT BETWEEN 1 AND 61 THEN
        RAISE EXCEPTION 'Invalid ETFIQ batch size';
    END IF;
    IF EXISTS (
        SELECT 1
        FROM jsonb_array_elements(p_rows) AS t(r)
        WHERE jsonb_typeof(r) IS DISTINCT FROM 'object'
            OR coalesce(r->>'code', '') = ''
            OR coalesce(r->>'date', '') !~ '^[0-9]{4}-[0-9]{2}-[0-9]{2}$'
    ) OR (
        SELECT count(DISTINCT r->>'code')
        FROM jsonb_array_elements(p_rows) AS t(r)
    ) <> jsonb_array_length(p_rows) THEN
        RAISE EXCEPTION 'Invalid or duplicate ETFIQ profile';
    END IF;

    WITH parsed AS (
        SELECT r,
            r->>'code' AS code,
            (r->>'date')::date AS vintage,
            (r->>'window_start')::date AS window_start,
            substring(r->>'code' FROM '[^_]+$') AS period,
            (r->>'code') ~ '^DR_EQ_SECTOR_' AS sector,
            (r->>'code') ~ '_FLOW(1M|3M)$' AS flow
        FROM jsonb_array_elements(p_rows) AS t(r)
    ), mapped AS (
        SELECT *,
            CASE
                WHEN sector THEN regexp_replace(
                    regexp_replace(code, '^DR_EQ_SECTOR_', ''), '_[^_]+$', ''
                )
                ELSE split_part(code, '_', 3)
            END AS scope,
            CASE
                WHEN flow THEN 'SECTOR_NET_FLOW_AUM' || substring(period FROM 5)
                WHEN sector THEN 'SECTOR_MEDIAN_' || period
                WHEN code LIKE 'DR_EQ_VOO_%' THEN 'VOO_' || period
                WHEN code IN ('DR_EQ_RSP_TR3M', 'DR_EQ_IVV_TR3M')
                    THEN split_part(code, '_', 3) || '_ADJUSTED_TR3M'
                WHEN code = 'DR_EQ_SPY_MA200_DISTANCE' THEN 'SPY_CLOSE_VS_SMA200_PCT'
            END AS series,
            CASE
                WHEN sector THEN 'https://etfiq.com/markets/sectors/'
                WHEN code LIKE 'DR_EQ_VOO_%' THEN 'https://etfiq.com/markets/'
                WHEN code IN ('DR_EQ_RSP_TR3M', 'DR_EQ_IVV_TR3M')
                    THEN 'https://etfiq.com/funds/rsp/technical/'
                WHEN code = 'DR_EQ_SPY_MA200_DISTANCE'
                    THEN 'https://etfiq.com/funds/spy/technical/'
            END AS url,
            CASE WHEN flow THEN 'FLOW_PCT_START_AUM'
                ELSE 'DISTRIBUTION_ADJUSTED' END AS basis
        FROM parsed
    ), checked AS (
        SELECT *,
            (
                (
                    code ~ ('^DR_EQ_SECTOR_(COMMUNICATIONS|CONSUMER_CYCLICAL|CONSUMER_DEFENSIVE|ENERGY|'
                        || 'FINANCIALS|HEALTH_CARE|INDUSTRIALS|MATERIALS|REAL_ESTATE|TECHNOLOGY|UTILITIES)'
                        || '_(TR1W|TR1M|TR3M|FLOW1M|FLOW3M)
                    OR code IN ('DR_EQ_VOO_TR1W', 'DR_EQ_VOO_TR1M', 'DR_EQ_VOO_TR3M',
                        'DR_EQ_RSP_TR3M', 'DR_EQ_IVV_TR3M', 'DR_EQ_SPY_MA200_DISTANCE')
                )
                AND vintage <= p_observed_on
                AND vintage >= p_observed_on - 10
                AND r->>'release_reference' = 'ETFIQ ' || vintage::text
                AND r->>'source_url' = url
                AND (
                    (jsonb_typeof(r->'value') = 'number'
                        AND (flow OR (r->>'value')::numeric >= -100))
                    OR (flow AND jsonb_typeof(r->'value') = 'null'
                        AND r->>'reason' = 'PERCENT_NOT_PUBLISHED')
                )
                AND (
                    (code = 'DR_EQ_SPY_MA200_DISTANCE' AND window_start IS NULL
                        AND r->>'price_basis' = 'DISTRIBUTION_ADJUSTED')
                    OR (
                        code <> 'DR_EQ_SPY_MA200_DISTANCE'
                        AND vintage - window_start BETWEEN
                            CASE WHEN period = 'TR1W' THEN 3
                                WHEN period IN ('TR1M', 'FLOW1M') THEN 20 ELSE 75 END
                            AND CASE WHEN period = 'TR1W' THEN 10
                                WHEN period IN ('TR1M', 'FLOW1M') THEN 40 ELSE 105 END
                    )
                )
                AND (NOT sector OR flow OR (r->>'fund_count')::integer >= 3)
                AND (
                    NOT flow OR (
                        r->>'capture_method' = 'automated_etfiq_flow_display_v1'
                        AND (r->>'flow_as_of')::date = vintage
                        AND (r->>'price_page_date')::date - vintage BETWEEN 0 AND 7
                        AND (r->>'price_page_date')::date <= p_observed_on
                        AND r->>'window_basis' = 'PUBLISHER_PAGE_WINDOW_NOT_FUND_DENOMINATOR'
                        AND r->>'methodology_url' = 'https://etfiq.com/methodology/flows'
                        AND r->>'flow_source_variant' IN ('hub', 'members')
                        AND (r->>'funds_with_flow')::integer >= 1
                        AND (r->>'sector_fund_count')::integer >= (r->>'funds_with_flow')::integer
                    )
                )
            ) IS TRUE AS valid
        FROM mapped
    )
    SELECT count(*) FILTER (WHERE NOT valid),
        jsonb_agg(
            jsonb_build_object(
                'indicator_code', code,
                'observation_date', vintage,
                'observed_value', r->'value',
                'status', CASE WHEN jsonb_typeof(r->'value') = 'null'
                    THEN 'PERCENT_NOT_PUBLISHED' ELSE 'PROJECTED' END,
                'source_provider', 'ETFIQ computed metrics',
                'source_url', url,
                'source_series_code', series,
                'published_at', NULL,
                'metadata', jsonb_build_object(
                    'unit', 'PERCENT',
                    'scope', scope,
                    'fund_count', CASE WHEN sector AND NOT flow THEN r->'fund_count' END,
                    'attribution', 'ETFIQ',
                    'license_url', 'https://etfiq.com/license/',
                    'price_basis', basis,
                    'source_as_of', vintage,
                    'window_start', window_start,
                    'flow_population', CASE WHEN flow THEN 'FUNDS_WITH_DAILY_FLOWS_ONLY' END,
                    'publication_time_basis', 'FIRST_OBSERVED'
                ) || CASE WHEN flow THEN jsonb_build_object(
                    'flow_as_of', vintage,
                    'price_page_date', (r->>'price_page_date')::date,
                    'window_basis', r->>'window_basis',
                    'funds_with_flow', (r->>'funds_with_flow')::integer,
                    'sector_fund_count', (r->>'sector_fund_count')::integer,
                    'flow_source_variant', r->>'flow_source_variant',
                    'methodology_url', r->>'methodology_url'
                ) ELSE '{}'::jsonb END
            ) ORDER BY code
        )
    INTO invalid_count, result
    FROM checked;

    IF invalid_count <> 0 THEN
        RAISE EXCEPTION 'ETFIQ projection rejected';
    END IF;
    RETURN result;
END;
$function$;

REVOKE ALL ON FUNCTION investment_os_internal.br_silver_etfiq_project_v1(jsonb, date)
    FROM PUBLIC, anon, authenticated, service_role;
)
                    OR code IN ('DR_EQ_VOO_TR1W', 'DR_EQ_VOO_TR1M', 'DR_EQ_VOO_TR3M',
                        'DR_EQ_RSP_TR3M', 'DR_EQ_IVV_TR3M', 'DR_EQ_SPY_MA200_DISTANCE')
                )
                AND vintage <= p_observed_on
                AND vintage >= p_observed_on - 10
                AND r->>'release_reference' = 'ETFIQ ' || vintage::text
                AND r->>'source_url' = url
                AND (
                    (jsonb_typeof(r->'value') = 'number'
                        AND (flow OR (r->>'value')::numeric >= -100))
                    OR (flow AND jsonb_typeof(r->'value') = 'null'
                        AND r->>'reason' = 'PERCENT_NOT_PUBLISHED')
                )
                AND (
                    (code = 'DR_EQ_SPY_MA200_DISTANCE' AND window_start IS NULL
                        AND r->>'price_basis' = 'DISTRIBUTION_ADJUSTED')
                    OR (
                        code <> 'DR_EQ_SPY_MA200_DISTANCE'
                        AND vintage - window_start BETWEEN
                            CASE WHEN period = 'TR1W' THEN 3
                                WHEN period IN ('TR1M', 'FLOW1M') THEN 20 ELSE 75 END
                            AND CASE WHEN period = 'TR1W' THEN 10
                                WHEN period IN ('TR1M', 'FLOW1M') THEN 40 ELSE 105 END
                    )
                )
                AND (NOT sector OR flow OR (r->>'fund_count')::integer >= 3)
                AND (
                    NOT flow OR (
                        r->>'capture_method' = 'automated_etfiq_flow_display_v1'
                        AND (r->>'flow_as_of')::date = vintage
                        AND (r->>'price_page_date')::date - vintage BETWEEN 0 AND 7
                        AND (r->>'price_page_date')::date <= p_observed_on
                        AND r->>'window_basis' = 'PUBLISHER_PAGE_WINDOW_NOT_FUND_DENOMINATOR'
                        AND r->>'methodology_url' = 'https://etfiq.com/methodology/flows'
                        AND r->>'flow_source_variant' IN ('hub', 'members')
                        AND (r->>'funds_with_flow')::integer >= 1
                        AND (r->>'sector_fund_count')::integer >= (r->>'funds_with_flow')::integer
                    )
                )
            ) IS TRUE AS valid
        FROM mapped
    )
    SELECT count(*) FILTER (WHERE NOT valid),
        jsonb_agg(
            jsonb_build_object(
                'indicator_code', code,
                'observation_date', vintage,
                'observed_value', r->'value',
                'status', CASE WHEN jsonb_typeof(r->'value') = 'null'
                    THEN 'PERCENT_NOT_PUBLISHED' ELSE 'PROJECTED' END,
                'source_provider', 'ETFIQ computed metrics',
                'source_url', url,
                'source_series_code', series,
                'published_at', NULL,
                'metadata', jsonb_build_object(
                    'unit', 'PERCENT',
                    'scope', scope,
                    'fund_count', CASE WHEN sector AND NOT flow THEN r->'fund_count' END,
                    'attribution', 'ETFIQ',
                    'license_url', 'https://etfiq.com/license/',
                    'price_basis', basis,
                    'source_as_of', vintage,
                    'window_start', window_start,
                    'flow_population', CASE WHEN flow THEN 'FUNDS_WITH_DAILY_FLOWS_ONLY' END,
                    'publication_time_basis', 'FIRST_OBSERVED'
                ) || CASE WHEN flow THEN jsonb_build_object(
                    'flow_as_of', vintage,
                    'price_page_date', (r->>'price_page_date')::date,
                    'window_basis', r->>'window_basis',
                    'funds_with_flow', (r->>'funds_with_flow')::integer,
                    'sector_fund_count', (r->>'sector_fund_count')::integer,
                    'flow_source_variant', r->>'flow_source_variant',
                    'methodology_url', r->>'methodology_url'
                ) ELSE '{}'::jsonb END
            ) ORDER BY code
        )
    INTO invalid_count, result
    FROM checked;

    IF invalid_count <> 0 THEN
        RAISE EXCEPTION 'ETFIQ projection rejected';
    END IF;
    RETURN result;
END;
$function$;

REVOKE ALL ON FUNCTION investment_os_internal.br_silver_etfiq_project_v1(jsonb, date)
    FROM PUBLIC, anon, authenticated, service_role;
