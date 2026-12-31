-- Run after the exact attempt parity fixture, in the same isolated savepoint.
DO $test$
DECLARE
    s timestamptz:=(SELECT slot_at FROM public.decision_radar_occurrence_attempts WHERE occurrence_id=41);
    t timestamptz:=s-interval '1 minute';
    later timestamptz:=s+interval '1 minute';
    role_name text;
BEGIN
    UPDATE radar_runtime.etfiq_settlement_queue_fixture SET status='DUE',next_check_at=t WHERE occurrence_id=42;
    IF investment_os_internal.br_etfiq_attempt_due_guard_v1(42,t,later,s) IS DISTINCT FROM true
    THEN RAISE EXCEPTION 'P02_GUARD_DUE'; END IF;
    IF investment_os_internal.br_etfiq_attempt_due_guard_v1(42,t-interval '1 second',later,s) IS DISTINCT FROM false
        OR investment_os_internal.br_etfiq_attempt_due_guard_v1(42,later,t-interval '1 second',s) IS DISTINCT FROM false
        OR investment_os_internal.br_etfiq_attempt_due_guard_v1(99999,t,later,s) IS DISTINCT FROM false
    THEN RAISE EXCEPTION 'P02_GUARD_BOTH_CUTS'; END IF;
    INSERT INTO radar_runtime.manual_ohlcv_failure_attempts VALUES(42,s);
    IF investment_os_internal.br_etfiq_attempt_due_guard_v1(42,t,later,s) IS DISTINCT FROM false
    THEN RAISE EXCEPTION 'P02_GUARD_MANUAL'; END IF;
    DELETE FROM radar_runtime.manual_ohlcv_failure_attempts WHERE occurrence_id=42;
    INSERT INTO public.decision_radar_occurrence_attempts(
        occurrence_id,slot_at,run_key,receipt_id,checked_at,reason,binding_kind)
    SELECT 42,later,run_key,receipt_id,checked_at,reason,binding_kind
    FROM public.decision_radar_occurrence_attempts WHERE occurrence_id=41;
    IF investment_os_internal.br_etfiq_attempt_due_guard_v1(42,t,later,s) IS DISTINCT FROM false
    THEN RAISE EXCEPTION 'P02_GUARD_LATER_ATTEMPT'; END IF;
    DELETE FROM public.decision_radar_occurrence_attempts WHERE occurrence_id=42;
    UPDATE radar_runtime.etfiq_settlement_queue_fixture SET status='RETRY_WAIT' WHERE occurrence_id=42;
    IF investment_os_internal.br_etfiq_attempt_due_guard_v1(42,t,later,s) IS DISTINCT FROM false
    THEN RAISE EXCEPTION 'P02_GUARD_WAIT'; END IF;
    FOREACH role_name IN ARRAY ARRAY['anon','authenticated','service_role'] LOOP
        IF has_function_privilege(role_name,
            'investment_os_internal.br_etfiq_attempt_due_guard_v1(bigint,timestamptz,timestamptz,timestamptz)',
            'EXECUTE')
        THEN RAISE EXCEPTION 'P02_GUARD_ACL'; END IF;
    END LOOP;
    IF (SELECT count(*) FROM public.decision_radar_occurrence_attempts)<>1
    THEN RAISE EXCEPTION 'P02_GUARD_EFFECT'; END IF;
END;
$test$;
