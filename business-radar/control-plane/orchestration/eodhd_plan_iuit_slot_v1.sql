-- One IUIT EOD attempt per UTC data day, at first tick from 08:00 Warsaw.
CREATE FUNCTION investment_os_internal.br_eodhd_plan_iuit_slot_v1(p_time timestamptz)
RETURNS jsonb
LANGUAGE plpgsql
STABLE
SECURITY INVOKER
SET search_path = ''
AS $function$
DECLARE
    day_at date;
    due_at timestamptz;
BEGIN
    IF p_time IS NULL OR NOT isfinite(p_time) THEN
        RETURN jsonb_build_object('status','BLOCKED_CONFIGURATION');
    END IF;
    day_at := (p_time AT TIME ZONE 'Europe/Warsaw')::date;
    due_at := (day_at + time '08:00') AT TIME ZONE 'Europe/Warsaw';
    IF p_time<due_at OR (due_at AT TIME ZONE 'UTC')::date<>(p_time AT TIME ZONE 'UTC')::date
        THEN RETURN jsonb_build_object('status','NOT_DUE'); END IF;
    IF EXISTS (SELECT 1 FROM investment_os_internal.br_control_execution_v1
        WHERE process_id='B.EODHD.IUIT.001' AND state='REQUESTED')
        THEN RETURN jsonb_build_object('status','PENDING'); END IF;
    IF EXISTS (SELECT 1 FROM investment_os_internal.br_control_execution_v1
        WHERE process_id='B.EODHD.IUIT.001'
            AND (slot_at AT TIME ZONE 'UTC')::date=(due_at AT TIME ZONE 'UTC')::date)
        THEN RETURN jsonb_build_object('status','SLOT_USED'); END IF;
    RETURN jsonb_build_object('status','DISPATCH','slot_at',due_at);
END;
$function$;
REVOKE ALL ON FUNCTION investment_os_internal.br_eodhd_plan_iuit_slot_v1(timestamptz)
    FROM PUBLIC, anon, authenticated, service_role;
