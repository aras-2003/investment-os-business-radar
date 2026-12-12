CREATE FUNCTION investment_os_internal.br_bronze_nbp_finish_due_v1(
    p_slot timestamptz,
    p_as_of timestamptz
)
RETURNS text
LANGUAGE plpgsql
VOLATILE
SECURITY INVOKER
SET search_path = pg_catalog
AS $$
DECLARE
    j record;
    h record;
    a record;
    e record;
    q record;
    v_transport text;
    v_parsed jsonb;
    v_failure text;
    v_detail text;
    v_status text;
    v_receipt_at timestamptz;
BEGIN
    IF p_slot IS NULL OR p_as_of IS NULL THEN
        RETURN 'INVALID_INPUT';
    END IF;
    IF NOT pg_catalog.pg_try_advisory_xact_lock(
        pg_catalog.hashtextextended('radar_runtime.nbp_tick_v1', 0)
    ) THEN
        RETURN 'BUSY';
    END IF;

    SELECT * INTO j
    FROM radar_runtime.nbp_fetch_log
    WHERE slot_at = p_slot AND status = 'REQUESTED'
    FOR UPDATE;
    IF NOT FOUND THEN
        RETURN 'NOT_REQUESTED';
    END IF;
    IF j.mode <> 'DUE' THEN
        RETURN 'SMOKE_REQUIRES_LEGACY';
    END IF;
    IF p_as_of < j.dispatched_at OR j.occurrence_id IS NULL OR j.run_key IS NULL THEN
        RETURN 'INVALID_INPUT';
    END IF;

    SELECT * INTO h FROM net._http_response WHERE id = j.html_request_id;
    SELECT * INTO a FROM net._http_response WHERE id = j.api_request_id;
    v_transport := investment_os_internal.br_bronze_nbp_transport_status_v1(
        h.id IS NOT NULL, a.id IS NOT NULL, EXTRACT(EPOCH FROM p_as_of - j.dispatched_at),
        h.status_code, a.status_code, h.timed_out, a.timed_out,
        h.error_msg IS NOT NULL, a.error_msg IS NOT NULL
    );
    IF v_transport = 'PENDING_HTTP' THEN
        RETURN v_transport;
    END IF;
    SELECT * INTO STRICT e
    FROM investment_os_internal.br_bronze_nbp_capture_evidence_v1(
        v_transport, j.html_request_id, j.api_request_id, j.dispatched_at, p_as_of,
        h.status_code, a.status_code, h.content, a.content
    );

    IF v_transport = 'SOURCE_UNAVAILABLE' THEN
        v_failure := 'SOURCE_UNAVAILABLE';
        v_detail := 'NBP paired request failed';
    ELSE
        BEGIN
            v_parsed := radar_runtime.parse_nbp_usd_v1(h.content, a.content);
            IF (v_parsed ->> 'date')::date > (p_as_of AT TIME ZONE 'Europe/Warsaw')::date THEN
                RAISE EXCEPTION 'Future NBP release';
            END IF;
        EXCEPTION WHEN data_exception OR raise_exception THEN
            v_failure := 'INVALID_SCHEMA';
            v_detail := 'NBP source parsing or crosscheck failed';
        END;
    END IF;

    SELECT * INTO q
    FROM public.decision_radar_occurrence_queue_v1(p_as_of) x
    WHERE x.occurrence_id = j.occurrence_id AND x.status IN ('DUE', 'RETRY_DUE');
    IF NOT FOUND THEN
        v_status := 'SKIPPED';
        v_detail := 'Occurrence no longer due';
    END IF;
    IF v_status IS NULL AND v_failure IS NULL
        AND q.expected_dates IS DISTINCT FROM ARRAY[(v_parsed ->> 'date')::date] THEN
        v_failure := 'STALE_VINTAGE';
        v_detail := 'NBP release date differs from due occurrence';
    END IF;
    IF v_status IS NULL AND v_failure IS NULL AND NOT EXISTS (
        SELECT 1 FROM public.market_source_candidates
        WHERE indicator_code = 'DR_RAW_NBP_USDPLN_MID'
            AND provider = 'NBP official Table A HTML manual'
            AND automation_status = 'APPROVED' AND access_cost_pln = 0
            AND restriction_note LIKE '%NBP_AUTO_DUAL_V1%'
    ) THEN
        v_failure := 'CONFLICTING_VALUES';
        v_detail := 'Automatic profile not authorized';
    END IF;
    IF v_status IS NULL AND v_failure IS NULL THEN
        BEGIN
            PERFORM public.decision_radar_ingest_qualified_global_v1(
                j.run_key, 'NBP_FX', pg_catalog.jsonb_build_array(v_parsed)
            );
            SELECT r.recorded_at INTO STRICT v_receipt_at
            FROM public.decision_radar_ingestion_receipts r
            WHERE r.run_key = j.run_key AND r.indicator_code = 'DR_RAW_NBP_USDPLN_MID'
                AND r.source_provider = 'NBP official Table A HTML manual'
                AND r.status IN ('SAVED_VERIFIED', 'NO_NEW_DATA');
            IF v_receipt_at IS NULL OR NOT EXISTS (
                SELECT 1 FROM public.decision_radar_occurrence_queue_v1(GREATEST(p_as_of, v_receipt_at)) x
                WHERE x.occurrence_id = j.occurrence_id AND x.status = 'RESOLVED'
            ) THEN
                RAISE EXCEPTION 'Receipt did not resolve occurrence';
            END IF;
            v_status := 'VERIFIED';
            v_detail := 'Qualified NBP observation and receipt recorded';
        EXCEPTION WHEN raise_exception THEN
            IF SQLERRM NOT LIKE 'Existing value or provenance conflict %'
                AND SQLERRM NOT LIKE 'Existing metric metadata mismatch %' THEN
                RAISE;
            END IF;
            v_failure := 'CONFLICTING_VALUES';
            v_detail := 'Existing canonical observation conflicts with NBP release';
            v_receipt_at := NULL;
        END;
    END IF;
    IF v_status IS NULL AND v_failure IS NOT NULL THEN
        PERFORM public.decision_radar_record_due_failure_v1(
            j.run_key, ARRAY[j.occurrence_id],
            'https://nbp.pl/statystyka-i-sprawozdawczosc/kursy/tabela-a/',
            v_failure, v_detail
        );
        SELECT r.recorded_at INTO STRICT v_receipt_at
        FROM public.decision_radar_ingestion_receipts r
        WHERE r.run_key = j.run_key AND r.indicator_code = 'DR_RAW_NBP_USDPLN_MID'
            AND r.source_provider = 'NBP official Table A HTML manual' AND r.status = 'FAILED';
        IF v_receipt_at IS NULL THEN
            RAISE EXCEPTION 'Missing failure receipt timestamp';
        END IF;
        v_status := 'FAILED';
    END IF;

    UPDATE radar_runtime.nbp_fetch_log
    SET finished_at = GREATEST(e.finished_at, v_receipt_at), status = v_status,
        html_status = e.html_status, api_status = e.api_status,
        html_hash = e.html_hash, api_hash = e.api_hash, parsed = v_parsed, detail = v_detail
    WHERE slot_at = p_slot AND status = 'REQUESTED';
    IF NOT FOUND THEN
        RAISE EXCEPTION 'Completion log changed';
    END IF;
    RETURN v_status;
END
$$;

REVOKE ALL ON FUNCTION investment_os_internal.br_bronze_nbp_finish_due_v1(timestamptz, timestamptz)
FROM PUBLIC, anon, authenticated, service_role;
