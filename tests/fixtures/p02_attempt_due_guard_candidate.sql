-- PROPOSED unregistered TEST-only read guard; no writes, network, or privilege expansion.
CREATE FUNCTION investment_os_internal.br_etfiq_attempt_due_guard_v1(
    p_target bigint,p_recorded_at timestamptz,p_stamp timestamptz,p_slot timestamptz
)
RETURNS boolean LANGUAGE plpgsql VOLATILE SECURITY INVOKER SET search_path=''
SET DateStyle='ISO, YMD' SET TimeZone='UTC'
AS $function$
BEGIN
    RETURN NOT (
EXISTS(SELECT 1 FROM public.decision_radar_occurrence_attempts WHERE occurrence_id=p_target AND slot_at>p_slot)
        OR EXISTS(SELECT 1 FROM radar_runtime.manual_ohlcv_failure_attempts
            WHERE occurrence_id=p_target AND slot_at>=p_slot)
        OR NOT EXISTS(SELECT 1 FROM public.decision_radar_occurrence_queue_v1(p_recorded_at) q
            WHERE q.occurrence_id=p_target
            AND q.status IN ('DUE','RETRY_DUE','WEEKLY_REVIEW_DUE') AND q.next_check_at<=p_slot)
        OR NOT EXISTS(SELECT 1 FROM public.decision_radar_occurrence_queue_v1(p_stamp) q
            WHERE q.occurrence_id=p_target
            AND q.status IN ('DUE','RETRY_DUE','WEEKLY_REVIEW_DUE') AND q.next_check_at<=p_slot)
    );
END;
$function$;
REVOKE ALL ON FUNCTION investment_os_internal.br_etfiq_attempt_due_guard_v1(
    bigint,timestamptz,timestamptz,timestamptz
) FROM PUBLIC, anon, authenticated, service_role;
