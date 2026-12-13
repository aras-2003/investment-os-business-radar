CREATE FUNCTION investment_os_internal.br_bronze_etfiq_computed_capture_v1(
    p_url text,
    p_response_sha256 text,
    p_rows jsonb
)
RETURNS jsonb
LANGUAGE plpgsql
IMMUTABLE
SECURITY INVOKER
SET search_path = ''
AS $function$
DECLARE
    normalized jsonb;
    invalid_count integer;
    row_count integer;
    price_count integer;
    flow_count integer;
    price_dates integer;
    flow_dates integer;
BEGIN
    IF p_url IS NULL OR p_url NOT IN (
        'https://etfiq.com/markets/sectors/',
        'https://etfiq.com/markets/',
        'https://etfiq.com/funds/rsp/technical/',
        'https://etfiq.com/funds/spy/technical/'
    ) OR p_response_sha256 IS NULL OR p_response_sha256 !~ '^[a-f0-9]{64}$'
        OR jsonb_typeof(p_rows) IS DISTINCT FROM 'array'
    THEN RAISE EXCEPTION 'ETFIQ_CAPTURE_INVALID_INPUT'; END IF;
    IF jsonb_array_length(p_rows) NOT BETWEEN 1 AND 55
        OR octet_length(p_rows::text) > 65536
    THEN RAISE EXCEPTION 'ETFIQ_CAPTURE_SIZE'; END IF;

    WITH parsed AS (
        SELECT r,
            r->>'code' AS code,
            r->>'date' AS vintage,
            (r->>'code') ~ '_FLOW(1M|3M)$' AS flow
        FROM jsonb_array_elements(p_rows) AS t(r)
    ), checked AS (
        SELECT *,
            (
                jsonb_typeof(r) = 'object'
                AND r->>'source_url' = p_url
                AND vintage ~ '^[0-9]{4}-[0-9]{2}-[0-9]{2}$'
                AND r->>'release_reference' = 'ETFIQ ' || vintage
                AND (
                    (jsonb_typeof(r->'value') = 'number' AND NOT (r ? 'reason'))
                    OR (flow AND jsonb_typeof(r->'value') = 'null'
                        AND r->>'reason' = 'PERCENT_NOT_PUBLISHED')
                )
                AND CASE p_url
                    WHEN 'https://etfiq.com/markets/sectors/' THEN code ~ (
                        '^DR_EQ_SECTOR_(COMMUNICATIONS|CONSUMER_CYCLICAL|CONSUMER_DEFENSIVE|ENERGY|'
                        || 'FINANCIALS|HEALTH_CARE|INDUSTRIALS|MATERIALS|REAL_ESTATE|TECHNOLOGY|UTILITIES)'
                        || '_(TR1W|TR1M|TR3M|FLOW1M|FLOW3M)$'
                    )
                    WHEN 'https://etfiq.com/markets/' THEN code IN (
                        'DR_EQ_VOO_TR1W', 'DR_EQ_VOO_TR1M', 'DR_EQ_VOO_TR3M'
                    )
                    WHEN 'https://etfiq.com/funds/rsp/technical/' THEN code IN (
                        'DR_EQ_RSP_TR3M', 'DR_EQ_IVV_TR3M'
                    )
                    ELSE code = 'DR_EQ_SPY_MA200_DISTANCE'
                END
                AND CASE WHEN code = 'DR_EQ_SPY_MA200_DISTANCE'
                    THEN r->>'price_basis' = 'DISTRIBUTION_ADJUSTED'
                        AND r->>'capture_method' = 'automated_etfiq_display_metric_v1'
                    ELSE r->>'window_start' ~ '^[0-9]{4}-[0-9]{2}-[0-9]{2}$'
                END
                AND CASE WHEN flow THEN
                    r->>'capture_method' = 'automated_etfiq_flow_display_v1'
                    AND r->>'flow_as_of' = vintage
                    AND r->>'price_page_date' ~ '^[0-9]{4}-[0-9]{2}-[0-9]{2}$'
                    AND r->>'window_basis' = 'PUBLISHER_PAGE_WINDOW_NOT_FUND_DENOMINATOR'
                    AND r->>'methodology_url' = 'https://etfiq.com/methodology/flows'
                    AND r->>'flow_source_variant' IN ('hub', 'members')
                    AND jsonb_typeof(r->'funds_with_flow') = 'number'
                    AND jsonb_typeof(r->'sector_fund_count') = 'number'
                    ELSE r->>'capture_method' = 'automated_etfiq_display_metric_v1'
                        AND (p_url <> 'https://etfiq.com/markets/sectors/'
                            OR jsonb_typeof(r->'fund_count') = 'number')
                END
                AND CASE
                    WHEN flow THEN r - ARRAY[
                        'code', 'date', 'value', 'source_url', 'release_reference', 'capture_method',
                        'window_start', 'flow_as_of', 'price_page_date', 'window_basis',
                        'methodology_url', 'flow_source_variant', 'funds_with_flow', 'sector_fund_count',
                        'reason'
                    ] = '{}'::jsonb
                    WHEN code = 'DR_EQ_SPY_MA200_DISTANCE' THEN r - ARRAY[
                        'code', 'date', 'value', 'source_url', 'release_reference', 'capture_method',
                        'price_basis'
                    ] = '{}'::jsonb
                    WHEN p_url = 'https://etfiq.com/markets/sectors/' THEN r - ARRAY[
                        'code', 'date', 'value', 'source_url', 'release_reference', 'capture_method',
                        'window_start', 'fund_count'
                    ] = '{}'::jsonb
                    ELSE r - ARRAY[
                        'code', 'date', 'value', 'source_url', 'release_reference', 'capture_method',
                        'window_start'
                    ] = '{}'::jsonb
                END
            ) IS TRUE AS valid
        FROM parsed
    )
    SELECT jsonb_agg(r ORDER BY code),
        count(*) FILTER (WHERE NOT valid),
        count(DISTINCT code),
        count(*) FILTER (WHERE NOT flow),
        count(*) FILTER (WHERE flow),
        count(DISTINCT vintage) FILTER (WHERE NOT flow),
        count(DISTINCT vintage) FILTER (WHERE flow)
    INTO normalized, invalid_count, row_count, price_count, flow_count, price_dates, flow_dates
    FROM checked;

    IF invalid_count <> 0 OR row_count <> jsonb_array_length(p_rows)
        OR price_dates > 1 OR flow_dates > 1
        OR NOT (CASE p_url
            WHEN 'https://etfiq.com/markets/sectors/' THEN
                (price_count, flow_count) IN ((33, 22), (33, 0), (0, 22))
            WHEN 'https://etfiq.com/markets/' THEN price_count = 3 AND flow_count = 0
            WHEN 'https://etfiq.com/funds/rsp/technical/' THEN price_count = 2 AND flow_count = 0
            ELSE price_count = 1 AND flow_count = 0
        END)
    THEN RAISE EXCEPTION 'ETFIQ_CAPTURE_SCOPE_REJECTED'; END IF;

    RETURN jsonb_build_object(
        'contract', 'ETFIQ_COMPUTED_CAPTURE_V1',
        'source_url', p_url,
        'response_sha256', p_response_sha256,
        'response_hash_basis', 'DECODED_HTTP_TEXT_UTF8',
        'projection_sha256', encode(sha256(convert_to(normalized::text, 'UTF8')), 'hex'),
        'projection_hash_basis', 'POSTGRESQL_JSONB_TEXT_UTF8_V1',
        'rows', normalized,
        'body_retained', false
    );
END;
$function$;

REVOKE ALL ON FUNCTION investment_os_internal.br_bronze_etfiq_computed_capture_v1(text, text, jsonb)
    FROM PUBLIC, anon, authenticated, service_role;
