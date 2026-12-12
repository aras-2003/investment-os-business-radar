CREATE FUNCTION investment_os_internal.br_bronze_nbp_dispatch_authorized_v1(
    p_as_of timestamptz,
    p_smoke boolean
)
RETURNS text
LANGUAGE plpgsql
VOLATILE
SECURITY INVOKER
SET search_path = pg_catalog
AS $$
DECLARE
    v_slot timestamptz;
    v_next_slot timestamptz;
    v_day_start timestamptz;
    v_day_end timestamptz;
    v_occurrence bigint;
BEGIN
    IF p_as_of IS NULL OR p_smoke IS NULL THEN
        RETURN 'INVALID_INPUT';
    END IF;

    IF NOT pg_catalog.pg_try_advisory_xact_lock(
        pg_catalog.hashtextextended('radar_runtime.nbp_tick_v1', 0)
    ) THEN
        RETURN 'BUSY';
    END IF;

    IF EXISTS (
        SELECT 1 FROM radar_runtime.nbp_fetch_log
        WHERE mode = 'DUE' AND status IN ('VERIFIED', 'FAILED', 'SKIPPED')
            AND archived_at IS NULL AND archive_attempts < 3 AND finished_at < p_as_of
    ) THEN
        RETURN 'FINALIZATION_REQUIRED';
    END IF;

    IF EXISTS (SELECT 1 FROM radar_runtime.nbp_fetch_log WHERE status = 'REQUESTED') THEN
        RETURN 'PENDING_WORK';
    END IF;

    IF NOT EXISTS (
        SELECT 1 FROM public.market_source_candidates
        WHERE indicator_code = 'DR_RAW_NBP_USDPLN_MID'
            AND provider = 'NBP official Table A HTML manual'
            AND automation_status = 'APPROVED' AND access_cost_pln = 0
            AND restriction_note LIKE '%NBP_AUTO_DUAL_V1%'
    ) THEN
        RETURN 'BLOCKED_SOURCE_APPROVAL';
    END IF;

    v_slot := public.decision_radar_warsaw_slot_v1(p_as_of, 'FLOOR');
    v_next_slot := public.decision_radar_warsaw_slot_v1(v_slot + interval '1 second', 'CEIL');
    v_day_start := pg_catalog.date_trunc('day', p_as_of, 'Europe/Warsaw');
    v_day_end := ((p_as_of AT TIME ZONE 'Europe/Warsaw')::date + 1)::timestamp
        AT TIME ZONE 'Europe/Warsaw';

    IF v_slot IS NULL OR v_next_slot IS NULL OR v_next_slot <= v_slot THEN
        RETURN 'INVALID_INPUT';
    END IF;

    IF EXISTS (
        SELECT 1 FROM radar_runtime.nbp_fetch_log
        WHERE dispatched_at >= v_slot AND dispatched_at < v_next_slot
    ) THEN
        RETURN 'SLOT_ALREADY_ATTEMPTED';
    END IF;

    IF (
        SELECT pg_catalog.count(*) FROM (
            SELECT 1 FROM radar_runtime.nbp_fetch_log
            WHERE dispatched_at >= v_day_start AND dispatched_at < v_day_end
            LIMIT 2
        ) AS daily_attempts
    ) >= 2 THEN
        RETURN 'DAILY_REQUEST_CAP';
    END IF;

    SELECT x.occurrence_id INTO v_occurrence
    FROM public.decision_radar_occurrence_queue_v1(p_as_of) x
    WHERE x.source_group = 'NBP_FX' AND x.status IN ('DUE', 'RETRY_DUE')
        AND x.next_check_at <= p_as_of
    ORDER BY x.source_date DESC, x.occurrence_id DESC
    LIMIT 1;

    RETURN investment_os_internal.br_bronze_nbp_enqueue_pair_v1(
        p_as_of, v_slot, v_occurrence, TRUE, p_smoke
    );
END
$$;

REVOKE ALL ON FUNCTION investment_os_internal.br_bronze_nbp_dispatch_authorized_v1(
    timestamptz, boolean
) FROM PUBLIC, anon, authenticated, service_role;
