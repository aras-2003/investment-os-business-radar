-- Latest same-capture nominal curve context for DR01; not canonical MSS input.
CREATE FUNCTION investment_os_internal.br_gold_treasury_curve_context_v1(
    p_capture_id uuid,
    p_as_of timestamptz
)
RETURNS jsonb
LANGUAGE plpgsql
STABLE
SECURITY INVOKER
SET search_path = ''
AS $function$
DECLARE
    spreads jsonb;
    recon jsonb;
    latest date;
    age_days integer;
    context jsonb;
BEGIN
    spreads:=investment_os_internal.br_silver_treasury_spreads_v1(p_capture_id,p_as_of);
    recon:=investment_os_internal.br_silver_treasury_h15_reconcile_v1(p_capture_id,p_as_of);
    IF spreads->>'capture_id' IS DISTINCT FROM recon->>'capture_id'
        OR spreads->>'capture_sha256' IS DISTINCT FROM recon->>'capture_sha256'
    THEN RAISE EXCEPTION 'TREASURY_GOLD_LINEAGE'; END IF;
    SELECT max((z->>'observation_date')::date) INTO latest
    FROM jsonb_array_elements(spreads->'spreads') z;
    age_days:=(p_as_of AT TIME ZONE 'America/New_York')::date-latest;
    WITH expected(code,short_leg) AS (
        VALUES ('10Y_MINUS_3M','DR_RAW_TSY_3M'),('10Y_MINUS_2Y','DR_RAW_TSY_2Y')
    ), rows AS (
        SELECT e.code,z->'observed_value' AS value,z->>'status' AS spread_status,
            q.legs,q.exact_count,q.missing_count,q.bad_count,q.lineage
        FROM expected e
        LEFT JOIN LATERAL (
            SELECT v AS z FROM jsonb_array_elements(spreads->'spreads') v
            WHERE v->>'spread_code'=e.code AND (v->>'observation_date')::date=latest
        ) s ON true
        CROSS JOIN LATERAL (
            SELECT count(*) AS legs,count(*) FILTER(WHERE v->>'status'='EXACT') AS exact_count,
                count(*) FILTER(WHERE v->>'status'='MISSING_H15') AS missing_count,
                count(*) FILTER(WHERE v->>'status' NOT IN ('EXACT','MISSING_H15')) AS bad_count,
                jsonb_agg(v ORDER BY v->>'indicator_code') AS lineage
            FROM jsonb_array_elements(recon->'comparison') v
            WHERE (v->>'observation_date')::date=latest
                AND v->>'indicator_code' IN ('DR_RAW_TSY_10Y',e.short_leg)
        ) q
    )
    SELECT jsonb_agg(jsonb_build_object(
        'spread_code',code,'value_pp',value,'observation_date',latest,
        'status',CASE WHEN latest IS NULL OR age_days<0 OR value IS NULL
                OR value='null'::jsonb OR spread_status IS DISTINCT FROM 'EVIDENCE_ONLY'
                OR legs<>2 THEN 'DATA_GAP'
            WHEN age_days>5 THEN 'STALE'
            WHEN bad_count>0 THEN 'H15_QUALITY_GAP'
            WHEN exact_count=2 THEN 'CORROBORATED_CONTEXT'
            WHEN missing_count>0 THEN 'H15_PENDING'
            ELSE 'DATA_GAP' END,
        'h15_legs',lineage,'strict_qualified',false,'included_in_mss',false)
        ORDER BY code) INTO context FROM rows;
    RETURN jsonb_build_object(
        'contract','treasury_curve_context_v1','scope','DR01_DATED_NONCANONICAL_CONTEXT',
        'capture_id',spreads->'capture_id','capture_sha256',spreads->'capture_sha256',
        'retrieved_at',spreads->'retrieved_at','available_at',spreads->'available_at',
        'as_of',recon->'comparison_as_of','observation_date',latest,'age_days',age_days,
        'max_age_days',5,'freshness_basis','US_CALENDAR_DAYS',
        'comparison_summary',recon->'summary','metrics',context,
        'published_at',NULL,'execution_bound',false,
        'point_in_time_certified',false,'canonical_ingest_authorized',false,
        'included_in_mss',false,'automatic_signal_authorized',false);
END;
$function$;
REVOKE ALL ON FUNCTION investment_os_internal.br_gold_treasury_curve_context_v1(uuid,timestamptz)
    FROM PUBLIC, anon, authenticated, service_role;
