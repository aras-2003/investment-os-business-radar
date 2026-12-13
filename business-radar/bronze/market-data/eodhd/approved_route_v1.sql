-- Proposed exact process IDs; P07 admission required. No runtime grant or new source rights.
CREATE FUNCTION investment_os_internal.br_eodhd_approved_route_v1(p_process_id text)
RETURNS jsonb
LANGUAGE plpgsql
STABLE
SECURITY INVOKER
SET search_path = ''
AS $function$
DECLARE
    r record;
    cfg jsonb;
    plan jsonb;
    codes text[];
    approved boolean := false;
BEGIN
    SELECT * INTO r FROM (VALUES
        ('B.EODHD.IUIT.001','IUIT','IUIT.LSE','USD'),
        ('B.EODHD.EMIM.001','EMIM','EIMI.LSE','USD'),
        ('B.EODHD.SWDA.001','SWDA','IWDA.LSE','USD'),
        ('B.EODHD.SMH.001','SMH','SMH.LSE','USD'),
        ('B.EODHD.WSML.001','WSML','WSML.LSE','USD'),
        ('B.EODHD.XDWT.001','XDWT','XDWT.LSE','USD'),
        ('B.EODHD.CLD.001','CLD','CLD.WAR','PLN'),
        ('B.EODHD.DIG.001','DIG','DIG.WAR','PLN')
    ) v(process_id,ticker,symbol,currency) WHERE process_id=p_process_id;
    IF NOT FOUND THEN RETURN NULL; END IF;
    codes := CASE WHEN r.currency='USD' THEN
        ARRAY['DR_SCOPE_ETF_DAILY_CLOSE_RAW','DR_SCOPE_ETF_DAILY_CLOSE_ADJUSTED']
        ELSE ARRAY['DR_SCOPE_PL_PRICE_CLOSE_RAW','DR_SCOPE_PL_PRICE_CLOSE_ADJ'] END;
    BEGIN
        SELECT decrypted_secret::jsonb INTO STRICT cfg FROM vault.decrypted_secrets
        WHERE name='br_control_eodhd_route_'||lower(r.ticker)||'_v1';
        approved := (cfg @> jsonb_build_object(
            'process_id',r.process_id,'ticker',r.ticker,'symbol',r.symbol,'currency',r.currency,
            'source_profile','EODHD_CURRENT_EOD_V1','receipt_contract','BR_EODHD_CLAIMED_RECEIPT_V1',
            'approved',true,'raw_retention_approved',true)
            AND jsonb_typeof(cfg->'retention_evidence')='string'
            AND length(btrim(coalesce(cfg->>'retention_evidence',''))) BETWEEN 1 AND 256) IS TRUE;
    EXCEPTION WHEN no_data_found OR too_many_rows OR data_exception THEN
        approved := false;
    END;
    IF approved THEN
        plan := public.decision_radar_eodhd_ingestion_plan_v1(r.symbol);
        approved := (plan->>'status'='READY_FOR_CAPTURE'
            AND plan->'eligible_series' @> to_jsonb(codes)) IS TRUE
            AND (SELECT count(*)=2 AND count(DISTINCT g.indicator_code)=2
                AND count(DISTINCT g.instrument_id)=1
                FROM investment_os_internal.eodhd_series_gate g
                JOIN public.market_source_candidates c
                    ON c.candidate_id=g.candidate_id AND c.indicator_code=g.indicator_code
                JOIN public.market_indicators i ON i.indicator_code=g.indicator_code
                WHERE g.provider_symbol=r.symbol AND g.currency=r.currency
                    AND g.indicator_code=ANY(codes) AND g.status='APPROVED'
                    AND g.evidence @> '{"production_approved":true}'
                    AND c.automation_status='APPROVED' AND c.access_cost_pln=0 AND i.is_enabled);
    END IF;
    RETURN jsonb_build_object('process_id',r.process_id,'ticker',r.ticker,'symbol',r.symbol,
        'currency',r.currency,'codes',to_jsonb(codes),'authorized',approved);
END;
$function$;
REVOKE ALL ON FUNCTION investment_os_internal.br_eodhd_approved_route_v1(text)
    FROM PUBLIC, anon, authenticated, service_role;
