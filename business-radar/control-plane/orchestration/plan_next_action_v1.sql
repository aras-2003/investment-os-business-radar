-- Pure orchestration decision; effects are performed by separately admitted adapters.
CREATE FUNCTION investment_os_internal.br_control_plan_next_action_v1(
    p_enabled boolean,
    p_authorized boolean,
    p_due boolean,
    p_pending boolean,
    p_slot_used boolean
)
RETURNS text
LANGUAGE plpgsql
IMMUTABLE
SECURITY INVOKER
SET search_path = ''
AS $function$
BEGIN
    IF p_enabled IS NULL OR p_authorized IS NULL OR p_due IS NULL
       OR p_pending IS NULL OR p_slot_used IS NULL THEN
        RETURN 'BLOCKED_INVALID_STATE';
    END IF;
    IF NOT p_authorized THEN
        RETURN 'BLOCKED_AUTHORIZATION';
    END IF;
    IF p_pending THEN
        RETURN 'FINALIZE';
    END IF;
    IF NOT p_enabled THEN
        RETURN 'DISABLED';
    END IF;
    IF NOT p_due THEN
        RETURN 'NOT_DUE';
    END IF;
    IF p_slot_used THEN
        RETURN 'SLOT_USED';
    END IF;
    RETURN 'DISPATCH';
END;
$function$;
REVOKE ALL ON FUNCTION investment_os_internal.br_control_plan_next_action_v1(
    boolean, boolean, boolean, boolean, boolean)
    FROM PUBLIC, anon, authenticated;
