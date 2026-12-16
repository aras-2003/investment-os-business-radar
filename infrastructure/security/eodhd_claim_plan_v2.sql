-- Atomic shared claim and existing two-call quota reservation.
-- Reuse the claimed legacy ticket as private reservation evidence, not as a second quota ledger.
CREATE OR REPLACE FUNCTION investment_os_internal.br_eodhd_claim_and_reserve_v1(p_execution_id uuid,p_token text)
RETURNS jsonb
LANGUAGE plpgsql
VOLATILE
SECURITY INVOKER
SET search_path = ''
AS $function$
DECLARE
    a investment_os_internal.br_control_execution_v1%ROWTYPE;
    route jsonb;
    q jsonb;
    plan jsonb;
    scoped_plan jsonb;
    entry jsonb;
    scoped_series jsonb := '[]'::jsonb;
    moves jsonb;
    factors jsonb;
    acquired timestamptz;
    checked_at timestamptz;
BEGIN
    SELECT * INTO a FROM investment_os_internal.br_control_execution_v1
    WHERE execution_id=p_execution_id FOR UPDATE;
    IF NOT FOUND OR a.state<>'REQUESTED' OR a.transport_kind<>'EDGE_CLAIM'
        OR a.response_role<>'RECEIPT' OR a.claimed_at IS NOT NULL
        OR p_token IS NULL OR p_token !~ '^[0-9a-f]{64}$'
        OR a.claim_sha256 IS DISTINCT FROM encode(sha256(convert_to(p_token,'UTF8')),'hex')
        THEN RETURN jsonb_build_object('allowed',false,'reason','CLAIM_REJECTED'); END IF;
    route := investment_os_internal.br_eodhd_approved_route_v1(a.process_id);
    IF route->'authorized' IS DISTINCT FROM 'true'::jsonb
        OR (a.slot_at AT TIME ZONE 'UTC')::date<>(clock_timestamp() AT TIME ZONE 'UTC')::date
        THEN RETURN jsonb_build_object('allowed',false,'reason','AUTHORIZATION_OR_WINDOW'); END IF;
    -- Project only the two approved series and reviewed numeric event fields.
    -- No plan disclosure or quota reservation on a rejected claim.
    plan := public.decision_radar_eodhd_ingestion_plan_v1(route->>'symbol');
    IF plan->>'symbol' IS DISTINCT FROM route->>'symbol'
        OR plan->>'status' IS DISTINCT FROM 'READY_FOR_CAPTURE'
        OR jsonb_typeof(plan->'eligible_series') IS DISTINCT FROM 'array'
        OR jsonb_typeof(plan->'series') IS DISTINCT FROM 'array'
        OR NOT coalesce((plan->'eligible_series') @> (route->'codes'),false)
        OR octet_length(plan::text)>262144
        THEN RETURN jsonb_build_object('allowed',false,'reason','PLAN_REJECTED'); END IF;
    FOR entry IN SELECT value FROM jsonb_array_elements(plan->'series')
        WHERE (route->'codes') @> jsonb_build_array(value->>'indicator_code')
    LOOP
        IF entry->'eligible' IS DISTINCT FROM 'true'::jsonb
            OR jsonb_typeof(entry->'reviewed_large_move_events') IS DISTINCT FROM 'array'
            OR jsonb_typeof(entry->'reviewed_adjustment_events') IS DISTINCT FROM 'array'
            THEN RETURN jsonb_build_object('allowed',false,'reason','PLAN_REJECTED'); END IF;
        IF jsonb_array_length(entry->'reviewed_large_move_events')>260
            OR jsonb_array_length(entry->'reviewed_adjustment_events')>260
            OR EXISTS (SELECT 1 FROM jsonb_array_elements(entry->'reviewed_large_move_events') e
                WHERE jsonb_typeof(e->'date') IS DISTINCT FROM 'string'
                OR coalesce(e->>'date','') !~ '^[0-9]{4}-[0-9]{2}-[0-9]{2}$'
                OR jsonb_typeof(e->'adjusted_return') IS DISTINCT FROM 'number')
            OR EXISTS (SELECT 1 FROM jsonb_array_elements(entry->'reviewed_adjustment_events') e
                WHERE jsonb_typeof(e->'date') IS DISTINCT FROM 'string'
                OR coalesce(e->>'date','') !~ '^[0-9]{4}-[0-9]{2}-[0-9]{2}$'
                OR jsonb_typeof(e->'previous_factor') IS DISTINCT FROM 'number'
                OR jsonb_typeof(e->'current_factor') IS DISTINCT FROM 'number')
            THEN RETURN jsonb_build_object('allowed',false,'reason','PLAN_REJECTED'); END IF;
        SELECT coalesce(jsonb_agg(jsonb_build_object('date',e->'date',
            'adjusted_return',e->'adjusted_return') ORDER BY ord),'[]'::jsonb)
        INTO moves FROM jsonb_array_elements(entry->'reviewed_large_move_events') WITH ORDINALITY t(e,ord);
        SELECT coalesce(jsonb_agg(jsonb_build_object('date',e->'date','previous_factor',e->'previous_factor',
            'current_factor',e->'current_factor') ORDER BY ord),'[]'::jsonb)
        INTO factors FROM jsonb_array_elements(entry->'reviewed_adjustment_events') WITH ORDINALITY t(e,ord);
        scoped_series := scoped_series || jsonb_build_array(jsonb_build_object(
            'indicator_code',entry->>'indicator_code','eligible',true,
            'reviewed_large_move_events',moves,'reviewed_adjustment_events',factors));
    END LOOP;
    IF jsonb_array_length(scoped_series)<>2
        OR (SELECT count(DISTINCT value->>'indicator_code') FROM jsonb_array_elements(scoped_series))<>2
        THEN RETURN jsonb_build_object('allowed',false,'reason','PLAN_REJECTED'); END IF;
    scoped_plan := jsonb_build_object('symbol',route->>'symbol','status','READY_FOR_CAPTURE',
        'eligible_series',route->'codes','series',scoped_series);
    BEGIN
        IF NOT investment_os_internal.br_control_claim_execution_v1(
            a.execution_id,a.process_id,p_token) THEN RAISE EXCEPTION 'CLAIM_REJECTED'; END IF;
        SELECT claimed_at INTO STRICT acquired FROM investment_os_internal.br_control_execution_v1
        WHERE execution_id=a.execution_id;
        q := public.decision_radar_eodhd_reserve_quota_v1(2);
        checked_at := clock_timestamp();
        IF q->'allowed' IS DISTINCT FROM 'true'::jsonb
            OR q->>'quota_date' IS DISTINCT FROM to_char(acquired AT TIME ZONE 'UTC','YYYY-MM-DD')
            OR checked_at >= least(a.expires_at,acquired+interval '3 minutes')
            OR (checked_at AT TIME ZONE 'UTC')::date<>(acquired AT TIME ZONE 'UTC')::date
            THEN RAISE EXCEPTION 'QUOTA_REJECTED'; END IF;
        INSERT INTO investment_os_internal.eodhd_capture_transport_tickets_v1
            (token_hash,ticker,issued_at,expires_at,claimed_at)
        VALUES(a.claim_sha256,route->>'ticker',acquired,least(a.expires_at,acquired+interval '3 minutes'),acquired);
    EXCEPTION WHEN raise_exception OR integrity_constraint_violation THEN
        RETURN jsonb_build_object('allowed',false,'reason','CLAIM_OR_QUOTA_REJECTED');
    END;
    RETURN jsonb_build_object('allowed',true,'execution_id',a.execution_id,
        'process_id',a.process_id,'ticker',route->>'ticker','symbol',route->>'symbol',
        'reserved_calls',2,'quota_date',q->>'quota_date','plan',scoped_plan);
END;
$function$;
REVOKE ALL ON FUNCTION investment_os_internal.br_eodhd_claim_and_reserve_v1(uuid,text)
    FROM PUBLIC, anon, authenticated, service_role;
