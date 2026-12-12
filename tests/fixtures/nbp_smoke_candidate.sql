CREATE FUNCTION investment_os_internal.br_bronze_nbp_finish_smoke_v1(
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
    v_transport text;
    v_parsed jsonb;
    v_status text := 'FAILED';
    v_detail text;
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
    WHERE slot_at = p_slot AND mode = 'SMOKE' AND status = 'REQUESTED'
    FOR UPDATE;
    IF NOT FOUND THEN
        RETURN 'NOT_REQUESTED';
    END IF;
    IF p_as_of < j.dispatched_at THEN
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
        v_detail := 'NBP paired request failed';
    ELSE
        BEGIN
            v_parsed := radar_runtime.parse_nbp_usd_v1(h.content, a.content);
            IF (v_parsed ->> 'date')::date > (p_as_of AT TIME ZONE 'Europe/Warsaw')::date THEN
                RAISE EXCEPTION 'Future NBP release';
            END IF;
            IF EXISTS (
                SELECT 1 FROM public.market_observations o
                WHERE o.indicator_code = 'DR_RAW_NBP_USDPLN_MID'
                    AND o.source_provider = 'NBP official Table A HTML manual'
                    AND o.observation_date = (v_parsed ->> 'date')::date
                    AND o.observed_value = (v_parsed ->> 'value')::numeric
                    AND o.metadata ->> 'release_reference' = v_parsed ->> 'release_reference'
                    AND o.quality_status = 'VERIFIED'
            ) THEN
                v_status := 'SMOKE_PASS';
                v_detail := 'Exact HTML/API and canonical observation match; no market writes';
            ELSE
                v_detail := 'No identical canonical observation for smoke test';
            END IF;
        EXCEPTION WHEN data_exception OR raise_exception THEN
            v_detail := 'NBP source parsing or crosscheck failed';
        END;
    END IF;
    UPDATE radar_runtime.nbp_fetch_log
    SET finished_at = e.finished_at, status = v_status,
        html_status = e.html_status, api_status = e.api_status,
        html_hash = e.html_hash, api_hash = e.api_hash, parsed = v_parsed, detail = v_detail
    WHERE slot_at = p_slot AND status = 'REQUESTED';
    IF NOT FOUND THEN
        RAISE EXCEPTION 'Smoke completion log changed';
    END IF;
    RETURN v_status;
END
$$;

REVOKE ALL ON FUNCTION investment_os_internal.br_bronze_nbp_finish_smoke_v1(timestamptz, timestamptz)
FROM PUBLIC, anon, authenticated, service_role;
