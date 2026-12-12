CREATE FUNCTION investment_os_internal.br_bronze_nbp_enqueue_pair_v1(
    p_as_of timestamptz,
    p_slot timestamptz,
    p_occurrence_id bigint,
    p_authorized boolean,
    p_smoke boolean
)
RETURNS text
LANGUAGE plpgsql
VOLATILE
SECURITY INVOKER
SET search_path = pg_catalog
AS $$
DECLARE
    v_decision text;
    v_mode text;
    v_slot timestamptz;
    v_run_key text;
    v_html_id bigint;
    v_api_id bigint;
BEGIN
    IF p_as_of IS NULL OR p_slot IS NULL OR p_slot > p_as_of
        OR p_authorized IS NULL OR p_smoke IS NULL
        OR (p_occurrence_id IS NOT NULL AND p_occurrence_id <= 0) THEN
        RETURN 'INVALID_INPUT';
    END IF;

    IF NOT pg_catalog.pg_try_advisory_xact_lock(
        pg_catalog.hashtextextended('radar_runtime.nbp_tick_v1', 0)
    ) THEN
        RETURN 'BUSY';
    END IF;

    v_decision := investment_os_internal.br_bronze_nbp_dispatch_status_v1(
        p_authorized,
        p_smoke,
        EXISTS (SELECT 1 FROM radar_runtime.nbp_fetch_log WHERE mode = 'SMOKE'),
        EXISTS (SELECT 1 FROM radar_runtime.nbp_fetch_log WHERE slot_at = p_slot AND mode = 'DUE'),
        (
            SELECT pg_catalog.count(*)
            FROM radar_runtime.nbp_fetch_log
            WHERE (dispatched_at AT TIME ZONE 'Europe/Warsaw')::date
                = (p_as_of AT TIME ZONE 'Europe/Warsaw')::date
        ),
        p_occurrence_id IS NOT NULL
    );

    IF v_decision IS NULL OR v_decision NOT IN ('REQUEST_SMOKE', 'REQUEST_DUE') THEN
        RETURN COALESCE(v_decision, 'INVALID_INPUT');
    END IF;

    IF v_decision = 'REQUEST_SMOKE' THEN
        v_mode := 'SMOKE';
        v_slot := p_as_of;
        p_occurrence_id := NULL;
    ELSE
        v_mode := 'DUE';
        v_slot := p_slot;
        v_run_key := 'AUTO-NBP-' || pg_catalog.to_char(
            v_slot AT TIME ZONE 'Europe/Warsaw', 'YYYYMMDD-HH24MI'
        );
    END IF;

    v_html_id := net.http_get(
        url := 'https://nbp.pl/statystyka-i-sprawozdawczosc/kursy/tabela-a/',
        timeout_milliseconds := 15000
    );
    v_api_id := net.http_get(
        url := 'https://api.nbp.pl/api/exchangerates/rates/a/usd/?format=json',
        timeout_milliseconds := 15000
    );

    IF v_html_id IS NULL OR v_api_id IS NULL OR v_html_id = v_api_id THEN
        RAISE EXCEPTION 'Invalid paired request IDs';
    END IF;

    INSERT INTO radar_runtime.nbp_fetch_log (
        slot_at, mode, html_request_id, api_request_id, status, occurrence_id, run_key
    )
    VALUES (v_slot, v_mode, v_html_id, v_api_id, 'REQUESTED', p_occurrence_id, v_run_key);

    RETURN CASE WHEN v_mode = 'SMOKE' THEN 'SMOKE_REQUESTED' ELSE 'REQUESTED' END;
END
$$;

REVOKE ALL ON FUNCTION investment_os_internal.br_bronze_nbp_enqueue_pair_v1(
    timestamptz, timestamptz, bigint, boolean, boolean
) FROM PUBLIC, anon, authenticated, service_role;
