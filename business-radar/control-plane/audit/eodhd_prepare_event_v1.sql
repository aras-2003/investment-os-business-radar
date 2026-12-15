-- Event-aware prepare: current source authority is evaluated at execution, not backdated.
CREATE FUNCTION investment_os_internal.br_silver_eodhd_prepare_event_v1(
    p_execution_id uuid,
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
    r record;
    codes text[];
    route jsonb;
    decoded jsonb;
    series jsonb;
BEGIN
    IF p_execution_id IS NULL OR p_as_of IS NULL OR NOT isfinite(p_as_of)
        OR p_as_of>statement_timestamp() THEN RETURN NULL; END IF;
    SELECT a.execution_id,a.capture_id,a.response_sha256 AS body_sha256,a.retrieved_at,a.recorded_at,
        x.process_id,c.body,c.source_url,c.retrieved_at AS capture_retrieved_at,
        split_part(split_part(c.source_url,'/api/eod/',2),'?',1) AS provider_symbol,
        (x.slot_at AT TIME ZONE 'UTC')::date-365 AS window_start,
        (x.slot_at AT TIME ZONE 'UTC')::date-1 AS window_end
    INTO r FROM investment_os_internal.br_bronze_retrieval_event_v1 a
    JOIN investment_os_internal.br_control_execution_v1 x ON x.execution_id=a.execution_id
    JOIN investment_os_internal.br_bronze_capture_v1 c ON c.capture_id=a.capture_id
    WHERE a.execution_id=p_execution_id AND x.state='SUCCEEDED' AND x.transport_kind='EDGE_CLAIM'
        AND x.response_role='RECEIPT' AND isfinite(x.slot_at)
        AND x.claimed_at IS NOT NULL AND x.result_ref=a.capture_id AND x.reason IS NULL
        AND x.request_id=a.control_request_id AND a.response_hash_basis='ORIGINAL_HTTP_BYTES'
        AND a.retrieved_at BETWEEN x.claimed_at AND least(x.expires_at,x.finished_at)
        AND (a.retrieved_at AT TIME ZONE 'UTC')::date=(x.slot_at AT TIME ZONE 'UTC')::date
        AND a.recorded_at<=x.finished_at AND x.finished_at<=p_as_of
        AND c.source_profile='EODHD_CURRENT_EOD_V1' AND c.body_sha256=a.response_sha256
        AND c.media_type='application/json' AND c.parser_version='1.0.0'
        AND c.retrieved_at<=a.retrieved_at AND c.recorded_at<=a.recorded_at;
    IF NOT FOUND THEN RETURN NULL; END IF;
    route := investment_os_internal.br_eodhd_approved_route_v1(r.process_id);
    IF route->'authorized' IS DISTINCT FROM 'true'::jsonb
        OR r.provider_symbol IS DISTINCT FROM route->>'symbol' THEN RETURN NULL; END IF;
    -- Validate original content provenance separately from the execution's requested window.
    IF r.source_url IS DISTINCT FROM ('https://eodhd.com/api/eod/'||r.provider_symbol
        ||'?from='||to_char((r.capture_retrieved_at AT TIME ZONE 'UTC')::date-365,'YYYY-MM-DD')
        ||'&to='||to_char((r.capture_retrieved_at AT TIME ZONE 'UTC')::date-1,'YYYY-MM-DD')
        ||'&period=d&order=a&fmt=json') THEN
        RETURN NULL;
    END IF;
    codes := ARRAY[route#>>'{codes,0}',route#>>'{codes,1}'];
    decoded := investment_os_internal.br_bronze_eodhd_decode_close_v1(r.body,r.body_sha256,
        investment_os_internal.eodhd_expected_sessions_v1(r.provider_symbol,r.window_start,r.window_end));
    IF decoded->>'status' IS DISTINCT FROM 'DECODED_NOT_QUALIFIED' THEN RETURN NULL; END IF;
    series := jsonb_build_object(codes[1],decoded->'raw_rows',codes[2],decoded->'adjusted_rows');
    IF p_selected IS DISTINCT FROM series THEN RETURN NULL; END IF;
    RETURN jsonb_build_object('status','READY_FOR_EXISTING_QUALIFICATION_NOT_PUBLISHED',
        'execution_id',r.execution_id,'symbol',r.provider_symbol,'capture_id',r.capture_id,
        'body_sha256',r.body_sha256,'window_start',r.window_start,'window_end',r.window_end,
        'retrieved_at',r.retrieved_at,'recorded_at',r.recorded_at,'session_count',decoded->'session_count',
        'raw_sha256',decoded->'raw_sha256','adjusted_sha256',decoded->'adjusted_sha256','series',series);
END;
$function$;
REVOKE ALL ON FUNCTION investment_os_internal.br_silver_eodhd_prepare_event_v1(
    uuid,timestamptz,jsonb
) FROM PUBLIC, anon, authenticated, service_role;
