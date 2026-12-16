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
        'reserved_calls',2,'quota_date',q->>'quota_date');
END;
$function$;
REVOKE ALL ON FUNCTION investment_os_internal.br_eodhd_claim_and_reserve_v1(uuid,text)
    FROM PUBLIC, anon, authenticated, service_role;
