-- Verify exact returned vintage, not merely a successful ingestion RPC status.
-- The caller must supply independently trusted prepared capture/worker evidence.
CREATE FUNCTION investment_os_internal.br_silver_eodhd_verify_current_v1(
    p_symbol text,
    p_from date,
    p_to date,
    p_retrieved_at timestamptz,
    p_as_of timestamptz,
    p_prepared jsonb,
    p_ingest jsonb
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
    codes text[];
    code text;
    expected_sha text;
    g record;
    prior jsonb;
    item jsonb;
    proof jsonb := '{}'::jsonb;
    n int;
    written int := 0;
    original_retrieved timestamptz;
    paired_retrieved timestamptz;
    original_recorded timestamptz;
BEGIN
    IF p_symbol IS NULL OR p_symbol !~ '^[A-Z0-9]+[.](LSE|WAR)$'
        OR p_from IS NULL OR p_to IS NULL OR NOT isfinite(p_from) OR NOT isfinite(p_to)
        OR p_to-p_from<>364
        OR p_retrieved_at IS NULL OR p_as_of IS NULL
        OR NOT isfinite(p_retrieved_at) OR NOT isfinite(p_as_of) OR p_retrieved_at>p_as_of
        OR p_to<>(p_retrieved_at AT TIME ZONE 'UTC')::date-1
        OR p_as_of>statement_timestamp()+interval '60 seconds'
        OR p_prepared->>'status' IS DISTINCT FROM 'READY_FOR_EXISTING_QUALIFICATION_NOT_PUBLISHED'
        OR p_prepared->>'symbol' IS DISTINCT FROM p_symbol
        OR (p_prepared->>'retrieved_at')::timestamptz IS DISTINCT FROM p_retrieved_at
        OR p_ingest->>'status' IS NULL OR p_ingest->>'status' NOT IN ('WRITTEN','NO_CHANGE')
        OR jsonb_typeof(p_ingest->'series') IS DISTINCT FROM 'object' THEN RETURN NULL; END IF;
    codes := CASE WHEN p_symbol LIKE '%.LSE' THEN
        ARRAY['DR_SCOPE_ETF_DAILY_CLOSE_RAW','DR_SCOPE_ETF_DAILY_CLOSE_ADJUSTED']
    ELSE ARRAY['DR_SCOPE_PL_PRICE_CLOSE_RAW','DR_SCOPE_PL_PRICE_CLOSE_ADJ'] END;
    n := (p_prepared->>'session_count')::int;
    IF n IS NULL OR n NOT BETWEEN 200 AND 260
        OR p_ingest->>'full_adjustment_ratio_checked' IS DISTINCT FROM 'true'
        OR coalesce((p_ingest->>'independent_anchors_matched')::int,0)<1
        OR (p_ingest->>'capture_retrieved_at')::timestamptz IS DISTINCT FROM p_retrieved_at
        OR (SELECT array_agg(k ORDER BY k) FROM jsonb_object_keys(p_ingest->'series') k)
            IS DISTINCT FROM ARRAY(SELECT k FROM unnest(codes) k ORDER BY k) THEN RETURN NULL; END IF;
    FOREACH code IN ARRAY codes LOOP
        SELECT sg.instrument_id,sg.currency INTO STRICT g
        FROM investment_os_internal.eodhd_series_gate sg
        JOIN public.market_source_candidates c ON c.candidate_id=sg.candidate_id
            AND c.indicator_code=sg.indicator_code
        JOIN public.market_indicators i ON i.indicator_code=sg.indicator_code AND i.is_enabled
        WHERE sg.provider_symbol=p_symbol AND sg.indicator_code=code AND sg.status='APPROVED'
            AND sg.evidence @> '{"production_approved":true}' AND c.automation_status='APPROVED';
        expected_sha := CASE WHEN code=codes[1] THEN p_prepared->>'raw_sha256'
            ELSE p_prepared->>'adjusted_sha256' END;
        item := p_ingest->'series'->code;
        prior := public.decision_radar_eodhd_read_vintage_v1(p_symbol,code,p_as_of);
        original_retrieved := (prior->>'retrieved_at')::timestamptz;
        original_recorded := (prior->>'recorded_at')::timestamptz;
        IF g.instrument_id IS NULL OR g.currency IS NULL
            OR coalesce((prior->>'revision')::int,0)<1
            OR jsonb_typeof(prior->'rows') IS DISTINCT FROM 'array'
            OR jsonb_typeof(p_prepared->'series'->code) IS DISTINCT FROM 'array'
            OR expected_sha IS NULL OR expected_sha !~ '^[a-f0-9]{64}$'
            OR item->>'status' IS NULL OR item->>'status' NOT IN ('WRITTEN','NO_CHANGE')
            OR item->>'sha256' IS DISTINCT FROM expected_sha
            OR prior->>'status' IS DISTINCT FROM 'QUALIFIED_VINTAGE'
            OR prior->>'symbol' IS DISTINCT FROM p_symbol OR prior->>'indicator_code' IS DISTINCT FROM code
            OR prior->>'currency' IS DISTINCT FROM g.currency
            OR prior->>'revision' IS DISTINCT FROM item->>'revision'
            OR prior->>'sha256' IS DISTINCT FROM expected_sha
            OR prior->>'window_start' IS DISTINCT FROM p_from::text
            OR prior->>'window_end' IS DISTINCT FROM p_to::text
            OR (prior->>'session_count')::int IS DISTINCT FROM n
            OR prior->'rows' IS DISTINCT FROM p_prepared->'series'->code
            OR original_retrieved IS NULL OR NOT isfinite(original_retrieved)
            OR original_retrieved>p_retrieved_at
            OR original_recorded IS NULL OR NOT isfinite(original_recorded)
            OR original_recorded NOT BETWEEN original_retrieved AND p_as_of
            OR (item->>'status'='WRITTEN' AND (original_retrieved<>p_retrieved_at
                OR (item->>'written')::int IS DISTINCT FROM n))
            OR (item->>'status'='NO_CHANGE' AND (item->>'written')::int IS DISTINCT FROM 0)
            THEN RETURN NULL; END IF;
        IF paired_retrieved IS NOT NULL AND paired_retrieved<>original_retrieved THEN RETURN NULL; END IF;
        paired_retrieved := original_retrieved;
        written := written+(item->>'written')::int;
        proof := proof||jsonb_build_object(code,jsonb_build_object(
            'instrument_id',g.instrument_id,'currency',g.currency,'revision',(prior->>'revision')::int,
            'sha256',expected_sha,'status',item->>'status','original_retrieved_at',original_retrieved,
            'original_available_at',original_recorded));
    END LOOP;
    IF proof->codes[1]->>'instrument_id' IS DISTINCT FROM proof->codes[2]->>'instrument_id'
        OR proof->codes[1]->>'currency' IS DISTINCT FROM proof->codes[2]->>'currency'
        OR (p_ingest->>'written')::int IS DISTINCT FROM written
        OR (p_ingest->>'status'='WRITTEN') IS DISTINCT FROM (written=2*n) OR written NOT IN (0,2*n)
        THEN RETURN NULL; END IF;
    RETURN jsonb_build_object('status',CASE WHEN written=0 THEN 'VERIFIED_NO_CHANGE'
        ELSE 'VERIFIED_WRITTEN' END,'symbol',p_symbol,'capture_id',p_prepared->'capture_id',
        'body_sha256',p_prepared->'body_sha256','request_retrieved_at',p_retrieved_at,
        'verified_at',p_as_of,'session_count',n,'facts_written',written,'series',proof);
EXCEPTION WHEN no_data_found OR too_many_rows OR invalid_text_representation OR invalid_datetime_format
    OR datetime_field_overflow OR numeric_value_out_of_range THEN RETURN NULL;
END;
$function$;
REVOKE ALL ON FUNCTION investment_os_internal.br_silver_eodhd_verify_current_v1(
    text,date,date,timestamptz,timestamptz,jsonb,jsonb
) FROM PUBLIC, anon, authenticated, service_role;
