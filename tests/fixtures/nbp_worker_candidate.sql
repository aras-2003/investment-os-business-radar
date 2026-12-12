CREATE FUNCTION investment_os_internal.br_bronze_nbp_worker_tick_v1(
    p_as_of timestamptz,
    p_smoke boolean
)
RETURNS jsonb
LANGUAGE plpgsql
VOLATILE
SECURITY INVOKER
SET search_path = pg_catalog
AS $$
DECLARE
    j record;
    v_result jsonb;
    v_status text;
BEGIN
    IF p_as_of IS NULL OR p_smoke IS NULL THEN
        RETURN jsonb_build_object('status', 'INVALID_INPUT');
    END IF;
    IF NOT pg_catalog.pg_try_advisory_xact_lock(
        pg_catalog.hashtextextended('radar_runtime.nbp_tick_v1', 0)
    ) THEN
        RETURN jsonb_build_object('status', 'BUSY');
    END IF;

    v_result := investment_os_internal.br_bronze_nbp_finalize_v1(p_as_of);
    IF v_result ->> 'status' IS DISTINCT FROM 'NO_ARCHIVE' THEN
        RETURN v_result;
    END IF;

    SELECT * INTO j
    FROM radar_runtime.nbp_fetch_log
    WHERE status = 'REQUESTED'
    ORDER BY dispatched_at, slot_at
    LIMIT 1
    FOR UPDATE;
    IF FOUND THEN
        IF j.mode = 'SMOKE' THEN
            v_status := investment_os_internal.br_bronze_nbp_finish_smoke_v1(j.slot_at, p_as_of);
        ELSE
            v_status := investment_os_internal.br_bronze_nbp_finish_due_v1(j.slot_at, p_as_of);
        END IF;
        IF v_status IN ('VERIFIED', 'FAILED', 'SKIPPED', 'SMOKE_PASS') THEN
            SELECT detail INTO j.detail
            FROM radar_runtime.nbp_fetch_log
            WHERE slot_at = j.slot_at;
            RETURN jsonb_build_object('status', v_status, 'run_key', j.run_key, 'detail', j.detail);
        END IF;
        RETURN jsonb_build_object('status', v_status);
    END IF;

    v_status := investment_os_internal.br_bronze_nbp_dispatch_authorized_v1(p_as_of, p_smoke);
    IF v_status = 'REQUESTED' THEN
        SELECT * INTO STRICT j
        FROM radar_runtime.nbp_fetch_log
        WHERE slot_at = public.decision_radar_warsaw_slot_v1(p_as_of, 'FLOOR')
            AND mode = 'DUE' AND status = 'REQUESTED';
        RETURN jsonb_build_object(
            'status', v_status, 'occurrence_id', j.occurrence_id, 'run_key', j.run_key
        );
    END IF;
    RETURN jsonb_build_object('status', v_status);
END
$$;

REVOKE ALL ON FUNCTION investment_os_internal.br_bronze_nbp_worker_tick_v1(timestamptz, boolean)
FROM PUBLIC, anon, authenticated, service_role;
