CREATE OR REPLACE FUNCTION pg_temp.parse_etfiq_flows_v1(p_html text,p_date date)
RETURNS jsonb LANGUAGE plpgsql IMMUTABLE SET search_path='' AS $fixture$
DECLARE
    price_date date;
    result jsonb;
BEGIN
    IF position('P02_SYNTHETIC_FAMILY' IN p_html)=0 THEN
        RAISE EXCEPTION 'SYNTHETIC_PARSER_REJECT';
    END IF;
    price_date:=(regexp_match(p_html,'data-markets-asof="([0-9]{4}-[0-9]{2}-[0-9]{2})"'))[1]::date;
    SELECT jsonb_agg(jsonb_build_object('code','DR_EQ_SECTOR_'||sector||'_'||period,
        'date',p_date,'value',CASE WHEN sector='ENERGY' AND period='FLOW1M' THEN NULL ELSE 1.2 END,
        'source_url','https://etfiq.com/markets/sectors/',
        'release_reference','ETFIQ '||p_date::text,'capture_method','automated_etfiq_flow_display_v1',
        'window_start',price_date-days,'flow_as_of',p_date,'price_page_date',price_date,
        'window_basis','PUBLISHER_PAGE_WINDOW_NOT_FUND_DENOMINATOR',
        'methodology_url','https://etfiq.com/methodology/flows','flow_source_variant','hub',
        'funds_with_flow',4,'sector_fund_count',6) ||
        CASE WHEN sector='ENERGY' AND period='FLOW1M' THEN jsonb_build_object('reason','PERCENT_NOT_PUBLISHED')
        ELSE '{}'::jsonb END ORDER BY sector,period) INTO result
    FROM unnest(ARRAY['COMMUNICATIONS','CONSUMER_CYCLICAL','CONSUMER_DEFENSIVE','ENERGY',
        'FINANCIALS','HEALTH_CARE','INDUSTRIALS','MATERIALS','REAL_ESTATE','TECHNOLOGY','UTILITIES']) sector
    CROSS JOIN (VALUES('FLOW1M',30),('FLOW3M',90)) w(period,days);
    RETURN result;
END;
$fixture$;
