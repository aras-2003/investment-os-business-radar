-- Isolated synthetic dependency model. Never install on shared TEST or PROD.
CREATE TEMP TABLE etfiq_fetch_log(
    run_key text PRIMARY KEY,mode text,status text,slot_at timestamptz,
    dispatched_at timestamptz,requests jsonb,due_ids bigint[],original_due_ids bigint[]
) ON COMMIT DROP;
CREATE TEMP TABLE _http_response(
    id bigint PRIMARY KEY,status_code int,timed_out bool,error_msg text,
    created timestamptz,content text
) ON COMMIT DROP;
CREATE TEMP TABLE market_indicators(indicator_code text PRIMARY KEY,is_enabled bool) ON COMMIT DROP;
CREATE TEMP TABLE market_source_candidates(
    indicator_code text,provider text,automation_status text,access_cost_pln numeric,
    source_url text,PRIMARY KEY(indicator_code,provider)
) ON COMMIT DROP;
CREATE TEMP TABLE decision_radar_source_occurrences(
    occurrence_id bigint PRIMARY KEY,indicator_code text,source_date date,source_group text,
    source_provider text,expected_dates date[],expected_release_reference text,scope_kind text,
    registered_at timestamptz,ready_after timestamptz,first_slot timestamptz
) ON COMMIT DROP;
CREATE TEMP TABLE etfiq_queue(
    occurrence_id bigint PRIMARY KEY,status text,next_check_at timestamptz
) ON COMMIT DROP;
CREATE FUNCTION pg_temp.decision_radar_occurrence_queue_v1(p_as_of timestamptz)
RETURNS TABLE(occurrence_id bigint,status text,next_check_at timestamptz,indicator_code text)
LANGUAGE sql STABLE AS $$
    SELECT q.occurrence_id,q.status,q.next_check_at,o.indicator_code FROM pg_temp.etfiq_queue q
    JOIN pg_temp.decision_radar_source_occurrences o USING(occurrence_id)
    WHERE q.next_check_at<=p_as_of
$$;

-- Parser doubles exercise adapter control flow, not actual ETFIQ methodology.
CREATE FUNCTION pg_temp.parse_etfiq_returns_v1(p_kind text,p_html text,p_date date)
RETURNS jsonb LANGUAGE plpgsql IMMUTABLE SET search_path='' AS $$
BEGIN
    IF p_kind IS DISTINCT FROM 'SPY' OR position('+2.5%' in p_html)=0 THEN
        RAISE EXCEPTION 'SYNTHETIC_PARSER_REJECT';
    END IF;
    RETURN jsonb_build_array(jsonb_build_object(
        'code','DR_EQ_SPY_MA200_DISTANCE','date',p_date,'value',2.5,
        'source_url','https://etfiq.com/funds/spy/technical/',
        'release_reference','ETFIQ '||p_date::text,'price_basis','DISTRIBUTION_ADJUSTED',
        'capture_method','automated_etfiq_display_metric_v1'));
END;
$$;
CREATE FUNCTION pg_temp.parse_etfiq_flows_v1(p_html text,p_date date)
RETURNS jsonb LANGUAGE plpgsql IMMUTABLE SET search_path='' AS $$
BEGIN
    RAISE EXCEPTION 'SYNTHETIC_FLOW_NOT_EXERCISED';
END;
$$;
