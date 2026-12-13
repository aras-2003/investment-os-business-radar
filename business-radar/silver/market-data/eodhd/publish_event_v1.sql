-- Publish an already trusted and durably recorded response event.
-- No network, quota reservation, transport authorization or freshness inference from an old body.
CREATE FUNCTION investment_os_internal.br_silver_eodhd_publish_event_v1(
    p_execution_id uuid,
    p_selected jsonb
)
RETURNS jsonb
LANGUAGE plpgsql
VOLATILE
SECURITY INVOKER
SET search_path = ''
SET DateStyle = 'ISO, YMD'
SET TimeZone = 'UTC'
AS $function$
DECLARE
    prepared jsonb;
    receipt jsonb;
    proof jsonb;
    existing record;
    sym text;
    codes text[];
    raw jsonb;
    adj jsonb;
    retrieved timestamptz;
BEGIN
    IF p_execution_id IS NULL THEN RAISE EXCEPTION 'EODHD_EVENT_INPUT'; END IF;
    PERFORM pg_advisory_xact_lock(hashtextextended('br_eodhd_publish_event:'||p_execution_id::text,0));
    prepared := investment_os_internal.br_silver_eodhd_prepare_event_v1(
        p_execution_id,statement_timestamp(),p_selected);
    IF prepared->>'status' IS DISTINCT FROM 'READY_FOR_EXISTING_QUALIFICATION_NOT_PUBLISHED' THEN
        RAISE EXCEPTION 'EODHD_EVENT_PREPARE_REJECTED';
    END IF;
    sym := prepared->>'symbol';
    SELECT * INTO existing FROM investment_os_internal.br_eodhd_current_result_v1
        WHERE execution_id=p_execution_id;
    IF FOUND THEN
        -- A replay returns the original outcome identity, never a new freshness assertion.
        RETURN jsonb_build_object('status','ALREADY_RECORDED','execution_id',p_execution_id,
            'original_status',existing.status,'raw_revision',existing.raw_revision,
            'adjusted_revision',existing.adjusted_revision,'recorded_at',existing.recorded_at,
            'facts_written',0);
    END IF;
    retrieved := (prepared->>'retrieved_at')::timestamptz;
    receipt := public.decision_radar_eodhd_ingest_capture_v1(sym,
        (prepared->>'window_start')::date,(prepared->>'window_end')::date,retrieved,prepared->'series');
    proof := investment_os_internal.br_silver_eodhd_verify_current_v1(sym,
        (prepared->>'window_start')::date,(prepared->>'window_end')::date,
        retrieved,clock_timestamp(),prepared,receipt);
    IF proof->>'status' IS NULL OR proof->>'status' NOT IN ('VERIFIED_WRITTEN','VERIFIED_NO_CHANGE') THEN
        RAISE EXCEPTION 'EODHD_EVENT_READBACK_REJECTED';
    END IF;
    codes := CASE WHEN sym LIKE '%.LSE' THEN
        ARRAY['DR_SCOPE_ETF_DAILY_CLOSE_RAW','DR_SCOPE_ETF_DAILY_CLOSE_ADJUSTED']
        ELSE ARRAY['DR_SCOPE_PL_PRICE_CLOSE_RAW','DR_SCOPE_PL_PRICE_CLOSE_ADJ'] END;
    raw := proof->'series'->codes[1];
    adj := proof->'series'->codes[2];
    INSERT INTO investment_os_internal.br_eodhd_current_result_v1(
        execution_id,instrument_id,provider_symbol,raw_code,adjusted_code,
        raw_revision,adjusted_revision,status,session_count,facts_written
    ) VALUES(p_execution_id,(raw->>'instrument_id')::uuid,sym,codes[1],codes[2],
        (raw->>'revision')::int,(adj->>'revision')::int,proof->>'status',
        (proof->>'session_count')::int,(proof->>'facts_written')::int);
    RETURN proof||jsonb_build_object('execution_id',p_execution_id);
END;
$function$;
REVOKE ALL ON FUNCTION investment_os_internal.br_silver_eodhd_publish_event_v1(uuid,jsonb)
    FROM PUBLIC, anon, authenticated, service_role;
