-- All eight approved routes; synthetic gate evidence and no real source calls.
DO $setup$
DECLARE t timestamptz:=clock_timestamp();
BEGIN
    UPDATE investment_os_internal.eodhd_series_gate
    SET evidence=evidence||jsonb_build_object(
        'reviewed_large_move_events',jsonb_build_array(jsonb_build_object(
            'date','2026-01-02','adjusted_return',0.25,'private_note','MUST_NOT_LEAK')),
        'reviewed_adjustment_events',jsonb_build_array(jsonb_build_object(
            'date','2026-01-02','previous_factor',1,'current_factor',0.5,'private_note','MUST_NOT_LEAK')));
    FOR variant IN 1..13 LOOP
        INSERT INTO investment_os_internal.br_control_execution_v1
            (execution_id,process_id,slot_at,request_id,claim_sha256,requested_at,expires_at)
        SELECT lpad((100+variant)::text,32,'0')::uuid,process_id,
            t-variant*interval '1 millisecond',100+variant,
            encode(sha256(convert_to(lpad(variant::text,64,'0'),'UTF8')),'hex'),t,t+interval '2 minutes'
        FROM public.p01_route_fixture WHERE ordinal=CASE WHEN variant<=8 THEN variant ELSE 1 END;
    END LOOP;
END;
$setup$;
SET LOCAL ROLE service_role;
SELECT set_config('request.jwt.claims','{"role":"service_role"}',true);
DO $valid$
DECLARE result jsonb; eid uuid; token text; entry jsonb; plan jsonb;
BEGIN
    FOR variant IN 1..8 LOOP
        eid:=lpad((100+variant)::text,32,'0')::uuid;
        token:=lpad(variant::text,64,'0');
        result:=public.br_worker_claim_eodhd_v1(eid,token);
        plan:=result->'plan';
        IF result->'allowed' IS DISTINCT FROM 'true'::jsonb
            OR result->>'execution_id' IS DISTINCT FROM eid::text
            OR plan->>'symbol' IS DISTINCT FROM result->>'symbol'
            OR plan->>'status' IS DISTINCT FROM 'READY_FOR_CAPTURE'
            OR jsonb_array_length(plan->'eligible_series') IS DISTINCT FROM 2
            OR jsonb_array_length(plan->'series') IS DISTINCT FROM 2
            OR (SELECT count(*) FROM jsonb_object_keys(plan))<>4
            OR plan::text LIKE '%MUST_NOT_LEAK%'
        THEN RAISE EXCEPTION 'SCOPED_PLAN_SUCCESS %',variant; END IF;
        FOR entry IN SELECT value FROM jsonb_array_elements(plan->'series') LOOP
            IF (SELECT count(*) FROM jsonb_object_keys(entry))<>4
                OR entry->'eligible' IS DISTINCT FROM 'true'::jsonb
                OR entry->'reviewed_large_move_events' IS DISTINCT FROM
                    '[{"date":"2026-01-02","adjusted_return":0.25}]'::jsonb
                OR entry->'reviewed_adjustment_events' IS DISTINCT FROM
                    '[{"date":"2026-01-02","previous_factor":1,"current_factor":0.5}]'::jsonb
            THEN RAISE EXCEPTION 'SCOPED_PLAN_PROJECTION %',variant; END IF;
        END LOOP;
        result:=public.br_worker_claim_eodhd_v1(eid,token);
        IF result->'allowed' IS DISTINCT FROM 'false'::jsonb OR result ? 'plan'
        THEN RAISE EXCEPTION 'SCOPED_PLAN_REPLAY'; END IF;
    END LOOP;
    result:=public.br_worker_claim_eodhd_v1(lpad('109',32,'0')::uuid,repeat('f',64));
    IF result->'allowed' IS DISTINCT FROM 'false'::jsonb OR result ? 'plan'
    THEN RAISE EXCEPTION 'SCOPED_PLAN_WRONG_TOKEN'; END IF;
END;
$valid$;
RESET ROLE;
UPDATE investment_os_internal.eodhd_series_gate
SET evidence=jsonb_set(evidence,'{reviewed_large_move_events}','{"invalid":true}'::jsonb)
WHERE provider_symbol='IUIT.LSE' AND indicator_code='DR_SCOPE_ETF_DAILY_CLOSE_RAW';
SET LOCAL ROLE service_role;
DO $malformed$
DECLARE result jsonb;
BEGIN
    result:=public.br_worker_claim_eodhd_v1(lpad('110',32,'0')::uuid,lpad('10',64,'0'));
    IF result->>'reason' IS DISTINCT FROM 'PLAN_REJECTED' OR result ? 'plan'
    THEN RAISE EXCEPTION 'SCOPED_PLAN_MALFORMED'; END IF;
END;
$malformed$;
RESET ROLE;
UPDATE investment_os_internal.eodhd_series_gate
SET evidence=jsonb_set(evidence,'{reviewed_large_move_events}',
    '[{"date":"2026-01-02","adjusted_return":"bad"}]'::jsonb)
WHERE provider_symbol='IUIT.LSE' AND indicator_code='DR_SCOPE_ETF_DAILY_CLOSE_RAW';
SET LOCAL ROLE service_role;
DO $invalid_event$
DECLARE result jsonb;
BEGIN
    result:=public.br_worker_claim_eodhd_v1(lpad('111',32,'0')::uuid,lpad('11',64,'0'));
    IF result->>'reason' IS DISTINCT FROM 'PLAN_REJECTED' OR result ? 'plan'
    THEN RAISE EXCEPTION 'SCOPED_PLAN_INVALID_EVENT'; END IF;
END;
$invalid_event$;
RESET ROLE;
UPDATE investment_os_internal.eodhd_series_gate
SET evidence=jsonb_set(evidence,'{reviewed_large_move_events}',
    '[{"date":"2026-01-02","adjusted_return":0.25}]'::jsonb),status='QUARANTINED'
WHERE provider_symbol='IUIT.LSE' AND indicator_code='DR_SCOPE_ETF_DAILY_CLOSE_RAW';
SET LOCAL ROLE service_role;
DO $unapproved$
DECLARE result jsonb;
BEGIN
    result:=public.br_worker_claim_eodhd_v1(lpad('112',32,'0')::uuid,lpad('12',64,'0'));
    IF result->'allowed' IS DISTINCT FROM 'false'::jsonb OR result ? 'plan'
    THEN RAISE EXCEPTION 'SCOPED_PLAN_UNAPPROVED'; END IF;
END;
$unapproved$;
RESET ROLE;
DO $quota_before$
BEGIN
    IF (SELECT sum(reserved_calls) FROM investment_os_internal.eodhd_quota_daily)<>16
    THEN RAISE EXCEPTION 'UNEXPECTED_QUOTA_BEFORE_CAP'; END IF;
END;
$quota_before$;
UPDATE investment_os_internal.eodhd_series_gate SET status='APPROVED' WHERE provider_symbol='IUIT.LSE';
UPDATE investment_os_internal.eodhd_quota_daily SET reserved_calls=20;
SET LOCAL ROLE service_role;
DO $quota$
DECLARE result jsonb;
BEGIN
    result:=public.br_worker_claim_eodhd_v1(lpad('113',32,'0')::uuid,lpad('13',64,'0'));
    IF result->'allowed' IS DISTINCT FROM 'false'::jsonb OR result ? 'plan'
    THEN RAISE EXCEPTION 'SCOPED_PLAN_QUOTA'; END IF;
END;
$quota$;
RESET ROLE;
DO $verify$
BEGIN
    IF (SELECT count(*) FROM investment_os_internal.br_control_execution_v1 WHERE claimed_at IS NOT NULL)<>8
        OR (SELECT count(*) FROM investment_os_internal.eodhd_capture_transport_tickets_v1)<>8
        OR (SELECT sum(reserved_calls) FROM investment_os_internal.eodhd_quota_daily)<>20
        OR has_function_privilege('service_role','public.decision_radar_eodhd_ingestion_plan_v1(text)','EXECUTE')
        OR has_function_privilege('service_role',
            'investment_os_internal.br_eodhd_claim_and_reserve_v1(uuid,text)','EXECUTE')
        OR has_schema_privilege('service_role','investment_os_internal','USAGE')
    THEN RAISE EXCEPTION 'SCOPED_PLAN_CARDINALITY_OR_ACL'; END IF;
END;
$verify$;
