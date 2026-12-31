-- Synthetic doubles: fixed families, no provider HTML or production parser.
CREATE OR REPLACE FUNCTION pg_temp.parse_etfiq_returns_v1(p_kind text,p_html text,p_date date)
RETURNS jsonb LANGUAGE plpgsql IMMUTABLE SET search_path='' AS $fixture$
DECLARE
    result jsonb;
    url text;
BEGIN
    IF position('P02_SYNTHETIC_FAMILY' IN p_html)=0 THEN
        RAISE EXCEPTION 'SYNTHETIC_PARSER_REJECT';
    END IF;
    url:=CASE p_kind WHEN 'SECTOR' THEN 'https://etfiq.com/markets/sectors/'
        WHEN 'VOO' THEN 'https://etfiq.com/markets/'
        WHEN 'RSP' THEN 'https://etfiq.com/funds/rsp/technical/'
        WHEN 'SPY' THEN 'https://etfiq.com/funds/spy/technical/' END;
    SELECT jsonb_agg(jsonb_build_object('code',code,'date',p_date,'value',2.5,
        'source_url',url,'release_reference','ETFIQ '||p_date::text,
        'capture_method','automated_etfiq_display_metric_v1') ||
        CASE WHEN p_kind='SPY' THEN jsonb_build_object('price_basis','DISTRIBUTION_ADJUSTED')
        ELSE jsonb_build_object('window_start',p_date-days) END ||
        CASE WHEN p_kind='SECTOR' THEN jsonb_build_object('fund_count',
            CASE WHEN position('P02_INVALID_PRICE' IN p_html)>0 THEN 2 ELSE 4 END)
        ELSE '{}'::jsonb END
        ORDER BY code) INTO result
    FROM (
        SELECT 'DR_EQ_SECTOR_'||sector||'_'||period code,days
        FROM unnest(ARRAY['COMMUNICATIONS','CONSUMER_CYCLICAL','CONSUMER_DEFENSIVE','ENERGY',
            'FINANCIALS','HEALTH_CARE','INDUSTRIALS','MATERIALS','REAL_ESTATE','TECHNOLOGY','UTILITIES']) sector
        CROSS JOIN (VALUES('TR1W',7),('TR1M',30),('TR3M',90)) w(period,days)
        WHERE p_kind='SECTOR'
        UNION ALL SELECT 'DR_EQ_VOO_'||period,days
        FROM (VALUES('TR1W',7),('TR1M',30),('TR3M',90)) w(period,days) WHERE p_kind='VOO'
        UNION ALL SELECT 'DR_EQ_'||fund||'_TR3M',90
        FROM unnest(ARRAY['RSP','IVV']) fund WHERE p_kind='RSP'
        UNION ALL SELECT 'DR_EQ_SPY_MA200_DISTANCE',NULL WHERE p_kind='SPY'
    ) family;
    RETURN result;
END;
$fixture$;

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
        'date',p_date,'value',1.2,'source_url','https://etfiq.com/markets/sectors/',
        'release_reference','ETFIQ '||p_date::text,'capture_method','automated_etfiq_flow_display_v1',
        'window_start',price_date-days,'flow_as_of',p_date,'price_page_date',price_date,
        'window_basis','PUBLISHER_PAGE_WINDOW_NOT_FUND_DENOMINATOR',
        'methodology_url','https://etfiq.com/methodology/flows','flow_source_variant','hub',
        'funds_with_flow',4,'sector_fund_count',6) ORDER BY sector,period) INTO result
    FROM unnest(ARRAY['COMMUNICATIONS','CONSUMER_CYCLICAL','CONSUMER_DEFENSIVE','ENERGY',
        'FINANCIALS','HEALTH_CARE','INDUSTRIALS','MATERIALS','REAL_ESTATE','TECHNOLOGY','UTILITIES']) sector
    CROSS JOIN (VALUES('FLOW1M',30),('FLOW3M',90)) w(period,days);
    RETURN result;
END;
$fixture$;
