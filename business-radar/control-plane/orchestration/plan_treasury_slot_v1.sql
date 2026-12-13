-- Read-only Treasury occurrence decision from an explicit as-of and the shared ledger.
CREATE FUNCTION investment_os_internal.br_control_plan_treasury_slot_v1(p_time timestamptz)
RETURNS jsonb
LANGUAGE plpgsql
STABLE
SECURITY INVOKER
SET search_path = ''
AS $function$
DECLARE
    process_code constant text := 'B.TREASURY.CAPTURE.001';
    local_day date;
    day_start timestamptz;
    day_end timestamptz;
    due_slot timestamptz;
    attempts bigint;
    used boolean;
    pending boolean;
    action text;
BEGIN
    IF p_time IS NULL THEN
        RETURN jsonb_build_object('status','BLOCKED_INVALID_STATE');
    END IF;
    local_day := (p_time AT TIME ZONE 'Europe/Warsaw')::date;
    day_start := local_day::timestamp AT TIME ZONE 'Europe/Warsaw';
    day_end := (local_day+1)::timestamp AT TIME ZONE 'Europe/Warsaw';
    due_slot := public.decision_radar_warsaw_slot_v1(p_time,'FLOOR');
    SELECT count(*),coalesce(bool_or(
        slot_at=due_slot OR (
            slot_at=date_trunc('day',requested_at,'UTC')
            AND public.decision_radar_warsaw_slot_v1(requested_at,'FLOOR')=due_slot
        )),false)
    INTO attempts,used
    FROM investment_os_internal.br_control_execution_v1
    WHERE process_id=process_code AND requested_at>=day_start
      AND requested_at<day_end AND requested_at<=p_time;
    SELECT EXISTS (SELECT 1 FROM investment_os_internal.br_control_execution_v1
        WHERE process_id=process_code AND state='REQUESTED') INTO pending;
    action := investment_os_internal.br_control_plan_next_action_v1(
        true,true,due_slot>=day_start AND due_slot<=p_time,pending,used OR attempts>=2);
    RETURN jsonb_build_object('status',action,'slot_at',due_slot);
END;
$function$;
REVOKE ALL ON FUNCTION investment_os_internal.br_control_plan_treasury_slot_v1(timestamptz)
    FROM PUBLIC, anon, authenticated, service_role;
