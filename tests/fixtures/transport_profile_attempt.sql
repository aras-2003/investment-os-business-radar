-- Offline transactional model only. The caller supplies synthetic session settings.
DO $$
DECLARE
    v_slot bigint := current_setting('ci_transport.slot')::bigint;
    v_day integer := current_setting('ci_transport.day')::integer;
    v_approved boolean := current_setting('ci_transport.approved')::boolean;
    v_due boolean := current_setting('ci_transport.due')::boolean;
    v_smoke boolean := current_setting('ci_transport.smoke')::boolean;
    v_fail_second boolean := current_setting('ci_transport.fail_second')::boolean;
    v_fail_log boolean := current_setting('ci_transport.fail_log')::boolean;
    v_status text;
    v_html_id bigint;
    v_api_id bigint;
    v_mode text;
BEGIN
    IF NOT pg_try_advisory_xact_lock(91003, 1) THEN
        PERFORM set_config('ci_transport.result', 'BUSY', true);
        RETURN;
    END IF;

    v_status := investment_os_internal.br_bronze_nbp_dispatch_status_v1(
        v_approved,
        v_smoke,
        EXISTS (SELECT 1 FROM ci_transport.attempt WHERE mode = 'SMOKE'),
        EXISTS (SELECT 1 FROM ci_transport.attempt WHERE slot_id = v_slot),
        (SELECT COUNT(*) FROM ci_transport.attempt WHERE day_id = v_day),
        v_due
    );

    IF v_status IS NULL OR v_status NOT IN ('REQUEST_DUE', 'REQUEST_SMOKE') THEN
        PERFORM set_config('ci_transport.result', COALESCE(v_status, 'INVALID_INPUT'), true);
        RETURN;
    END IF;

    INSERT INTO ci_transport.request (slot_id, response_role, timeout_ms)
    VALUES (v_slot, 'HTML', 15000)
    RETURNING request_id INTO v_html_id;

    -- Simulate rejection by the second enqueue; the transaction must undo the first.
    INSERT INTO ci_transport.request (slot_id, response_role, timeout_ms)
    VALUES (v_slot, 'API', CASE WHEN v_fail_second THEN 0 ELSE 15000 END)
    RETURNING request_id INTO v_api_id;

    v_mode := CASE WHEN v_status = 'REQUEST_SMOKE' THEN 'SMOKE' ELSE 'DUE' END;
    INSERT INTO ci_transport.attempt (slot_id, day_id, mode, html_request_id, api_request_id)
    VALUES (v_slot, v_day, CASE WHEN v_fail_log THEN 'INJECTED' ELSE v_mode END, v_html_id, v_api_id);

    PERFORM set_config('ci_transport.result', 'REQUESTED', true);
END
$$;

SELECT current_setting('ci_transport.result');
