-- Read-only pre-publication gate. Requires separately trusted worker/capture binding.
CREATE FUNCTION investment_os_internal.br_silver_eodhd_prepare_current_v1(
    p_capture_id uuid,
    p_symbol text,
    p_from date,
    p_to date,
    p_as_of timestamptz,
    p_selected jsonb
)
RETURNS jsonb
LANGUAGE plpgsql
STABLE
SECURITY INVOKER
SET search_path = ''
SET DateStyle = 'ISO, YMD'
SET TimeZone = 'UTC'
AS $function$
DECLARE
    c record;
    gate jsonb;
    decoded jsonb;
    raw_code text;
    adj_code text;
    expected date[];
    series jsonb;
BEGIN
    IF p_capture_id IS NULL OR p_symbol IS NULL OR p_as_of IS NULL
        OR p_as_of>statement_timestamp() OR p_from IS NULL OR p_to IS NULL
        OR p_to-p_from<>364 OR p_symbol !~ '^[A-Z0-9]+[.](LSE|WAR)$' THEN RETURN NULL; END IF;
    IF p_symbol LIKE '%.LSE' THEN
        raw_code := 'DR_SCOPE_ETF_DAILY_CLOSE_RAW';
        adj_code := 'DR_SCOPE_ETF_DAILY_CLOSE_ADJUSTED';
    ELSE
        raw_code := 'DR_SCOPE_PL_PRICE_CLOSE_RAW';
        adj_code := 'DR_SCOPE_PL_PRICE_CLOSE_ADJ';
    END IF;
    SELECT b.body,b.body_sha256,b.retrieved_at,b.recorded_at INTO c
    FROM investment_os_internal.br_bronze_capture_v1 b
    WHERE b.capture_id=p_capture_id AND b.source_profile='EODHD_CURRENT_EOD_V1'
        AND b.source_url='https://eodhd.com/api/eod/'||p_symbol||'?from='||p_from::text
            ||'&to='||p_to::text||'&period=d&order=a&fmt=json'
        AND b.media_type='application/json' AND b.parser_version='1.0.0'
        AND p_to=(b.retrieved_at AT TIME ZONE 'UTC')::date-1
        AND b.retrieved_at<=b.recorded_at AND b.recorded_at<=p_as_of;
    IF NOT FOUND THEN RETURN NULL; END IF;
    gate := public.decision_radar_eodhd_ingestion_plan_v1(p_symbol);
    IF gate->>'status' IS DISTINCT FROM 'READY_FOR_CAPTURE'
        OR (gate->'eligible_series' @> jsonb_build_array(raw_code,adj_code)) IS NOT TRUE THEN RETURN NULL; END IF;
    expected := investment_os_internal.eodhd_expected_sessions_v1(p_symbol,p_from,p_to);
    decoded := investment_os_internal.br_silver_eodhd_decode_close_v1(c.body,c.body_sha256,expected);
    IF decoded->>'status' IS DISTINCT FROM 'DECODED_NOT_QUALIFIED' THEN RETURN NULL; END IF;
    series := jsonb_build_object(raw_code,decoded->'raw_rows',adj_code,decoded->'adjusted_rows');
    -- Do not replace worker selection or bypass reviewed adjustment/large-move rules.
    IF p_selected IS DISTINCT FROM series THEN RETURN NULL; END IF;
    RETURN jsonb_build_object(
        'status','READY_FOR_EXISTING_QUALIFICATION_NOT_PUBLISHED',
        'symbol',p_symbol,'capture_id',p_capture_id,'body_sha256',c.body_sha256,
        'retrieved_at',c.retrieved_at,'recorded_at',c.recorded_at,'session_count',decoded->'session_count',
        'raw_sha256',decoded->'raw_sha256','adjusted_sha256',decoded->'adjusted_sha256','series',series
    );
END;
$function$;
REVOKE ALL ON FUNCTION investment_os_internal.br_silver_eodhd_prepare_current_v1(
    uuid,text,date,date,timestamptz,jsonb
) FROM PUBLIC, anon, authenticated, service_role;
