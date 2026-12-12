CREATE FUNCTION investment_os_internal.br_bronze_nbp_finalize_v1(
    p_as_of timestamptz
)
RETURNS jsonb
LANGUAGE plpgsql
VOLATILE
SECURITY INVOKER
SET search_path = pg_catalog
AS $$
DECLARE
    j record;
    v_saved boolean;
    v_receipt_id uuid;
    v_archive_at timestamptz;
BEGIN
    IF p_as_of IS NULL THEN
        RETURN jsonb_build_object('status', 'INVALID_INPUT');
    END IF;
    IF NOT pg_catalog.pg_try_advisory_xact_lock(
        pg_catalog.hashtextextended('radar_runtime.nbp_tick_v1', 0)
    ) THEN
        RETURN jsonb_build_object('status', 'BUSY');
    END IF;
    v_archive_at := LEAST(p_as_of, transaction_timestamp());
    SELECT * INTO j
    FROM radar_runtime.nbp_fetch_log
    WHERE mode = 'DUE' AND status IN ('VERIFIED', 'FAILED', 'SKIPPED')
        AND archived_at IS NULL AND archive_attempts < 3 AND finished_at < v_archive_at
    ORDER BY slot_at
    LIMIT 1
    FOR UPDATE;
    IF NOT FOUND THEN
        RETURN jsonb_build_object('status', 'NO_ARCHIVE');
    END IF;
    UPDATE radar_runtime.nbp_fetch_log
    SET archive_attempts = archive_attempts + 1
    WHERE slot_at = j.slot_at;
    BEGIN
        IF EXISTS (
            SELECT 1 FROM public.decision_radar_ingestion_receipts r WHERE r.run_key = j.run_key
        ) THEN
            v_saved := public.decision_radar_record_global_run_v1(j.run_key, v_archive_at);
            IF NOT EXISTS (
                SELECT 1 FROM public.decision_radar_global_runs g
                WHERE g.run_key = j.run_key AND jsonb_array_length(g.results) = 10
            ) THEN
                RAISE EXCEPTION 'Canonical snapshot not saved';
            END IF;
            SELECT r.receipt_id INTO v_receipt_id
            FROM public.decision_radar_ingestion_receipts r
            WHERE r.run_key = j.run_key AND r.status = 'FAILED';
            IF v_receipt_id IS NOT NULL AND EXISTS (
                SELECT 1 FROM public.decision_radar_occurrence_queue_v1(p_as_of) x
                WHERE x.occurrence_id = j.occurrence_id AND x.status IN ('DUE', 'RETRY_DUE')
            ) THEN
                PERFORM public.decision_radar_record_occurrence_attempt_v1(
                    j.occurrence_id, j.run_key, v_receipt_id, 'AUTO_NBP_SOURCE_FAILURE'
                );
            END IF;
        END IF;
        UPDATE radar_runtime.nbp_fetch_log
        SET archived_at = clock_timestamp(), archive_error = NULL
        WHERE slot_at = j.slot_at;
        RETURN jsonb_build_object(
            'status', 'FINALIZED', 'run_key', j.run_key, 'archive_created', COALESCE(v_saved, FALSE)
        );
    EXCEPTION WHEN OTHERS THEN
        UPDATE radar_runtime.nbp_fetch_log
        SET archive_error = LEFT(SQLERRM, 500)
        WHERE slot_at = j.slot_at;
        RETURN jsonb_build_object('status', 'ARCHIVE_FAILED', 'run_key', j.run_key, 'error', LEFT(SQLERRM, 500));
    END;
END
$$;

REVOKE ALL ON FUNCTION investment_os_internal.br_bronze_nbp_finalize_v1(timestamptz)
FROM PUBLIC, anon, authenticated, service_role;
