-- Run after the isolated Treasury H15 positive/negative fixture, never on PROD.
DO $verify$
DECLARE
    e record;
    j jsonb;
    d date;
    a timestamptz;
BEGIN
    SELECT capture_id,recorded_at INTO STRICT e
    FROM investment_os_internal.br_bronze_capture_v1 WHERE source_profile='US_TREASURY_STATIC';
    a:=e.recorded_at;
    j:=investment_os_internal.br_gold_treasury_curve_context_v1(e.capture_id,a);
    d:=(j->>'observation_date')::date;
    IF jsonb_array_length(j->'metrics')<>2 OR j->'included_in_mss' IS DISTINCT FROM 'false'::jsonb
        OR j->'automatic_signal_authorized' IS DISTINCT FROM 'false'::jsonb
        OR j->'point_in_time_certified' IS DISTINCT FROM 'false'::jsonb
        OR j->'canonical_ingest_authorized' IS DISTINCT FROM 'false'::jsonb
        OR (j->'metrics'->0->>'value_pp')::numeric IS DISTINCT FROM -0.25
        OR (j->'metrics'->1->>'value_pp')::numeric IS DISTINCT FROM -0.50
    THEN RAISE EXCEPTION 'TREASURY_GOLD_PARITY'; END IF;
    -- The protected H15 runner leaves four configured indicators and no observations.
    IF EXISTS (SELECT 1 FROM jsonb_array_elements(j->'metrics') z
        WHERE z->>'status'<>'H15_PENDING') THEN RAISE EXCEPTION 'TREASURY_GOLD_PENDING'; END IF;
    INSERT INTO public.market_observations VALUES
        (1,'DR_RAW_TSY_3M',d,4.25,'Federal Reserve Board H.15 HTML','3M','VERIFIED',a,NULL,1),
        (2,'DR_RAW_TSY_2Y',d,4.0,'Federal Reserve Board H.15 HTML','2Y','VERIFIED',a,NULL,1),
        (3,'DR_RAW_TSY_10Y',d,3.75,'Federal Reserve Board H.15 HTML','10Y','VERIFIED',a,NULL,1);
    j:=investment_os_internal.br_gold_treasury_curve_context_v1(e.capture_id,a);
    IF EXISTS (SELECT 1 FROM jsonb_array_elements(j->'metrics') z
        WHERE z->>'status'<>'CORROBORATED_CONTEXT') THEN RAISE EXCEPTION 'TREASURY_GOLD_CORROBORATION'; END IF;
    PERFORM set_config('TimeZone','Asia/Tokyo',true);
    IF j IS DISTINCT FROM investment_os_internal.br_gold_treasury_curve_context_v1(e.capture_id,a)
    THEN RAISE EXCEPTION 'TREASURY_GOLD_REPLAY'; END IF;
    INSERT INTO public.market_observations VALUES
        (4,'DR_RAW_TSY_2Y',d,4.1,'Federal Reserve Board H.15 HTML','2Y','VERIFIED',a,NULL,1);
    j:=investment_os_internal.br_gold_treasury_curve_context_v1(e.capture_id,a);
    IF j->'metrics'->0->>'status'<>'H15_QUALITY_GAP'
        OR j->'metrics'->1->>'status'<>'CORROBORATED_CONTEXT'
    THEN RAISE EXCEPTION 'TREASURY_GOLD_ISOLATION'; END IF;
    j:=investment_os_internal.br_gold_treasury_curve_context_v1(
        e.capture_id,((d+5)::timestamp+interval '23 hours 59 minutes') AT TIME ZONE 'UTC');
    IF (j->>'age_days')::integer IS DISTINCT FROM 5
        OR EXISTS (SELECT 1 FROM jsonb_array_elements(j->'metrics') z WHERE z->>'status'='STALE')
    THEN RAISE EXCEPTION 'TREASURY_GOLD_FRESHNESS_BOUNDARY'; END IF;
    j:=investment_os_internal.br_gold_treasury_curve_context_v1(
        e.capture_id,(d+6)::timestamp AT TIME ZONE 'UTC');
    IF (j->>'age_days')::integer IS DISTINCT FROM 6
    THEN RAISE EXCEPTION 'TREASURY_GOLD_UTC_BOUNDARY'; END IF;
    IF EXISTS (SELECT 1 FROM jsonb_array_elements(j->'metrics') z WHERE z->>'status'<>'STALE')
    THEN RAISE EXCEPTION 'TREASURY_GOLD_STALE'; END IF;
    IF EXISTS (SELECT 1 FROM unnest(ARRAY['anon','authenticated','service_role']) r
        WHERE has_function_privilege(r,
            'investment_os_internal.br_gold_treasury_curve_context_v1(uuid,timestamptz)','EXECUTE'))
    THEN RAISE EXCEPTION 'TREASURY_GOLD_ACL'; END IF;
END;
$verify$;
