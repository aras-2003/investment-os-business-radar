-- Offline completion candidate using the existing parser and synthetic writer relations.
CREATE FUNCTION bls_fixture.finish_due_v1(p_run_key text, p_as_of timestamptz)
RETURNS text
LANGUAGE plpgsql
VOLATILE
SECURITY INVOKER
SET search_path = pg_catalog
AS $$
DECLARE
    a bls_fixture.attempt%ROWTYPE;
    r bls_fixture.response%ROWTYPE;
    rows jsonb;
    failure_reason text;
    active_count int;
    digest text;
BEGIN
    IF p_run_key IS NULL OR p_as_of IS NULL THEN
        RAISE EXCEPTION 'Missing completion identity';
    END IF;
    IF NOT pg_try_advisory_xact_lock(hashtextextended('bls_fixture.finish_due_v1', 0)) THEN
        RETURN 'BUSY';
    END IF;
    SELECT * INTO STRICT a FROM bls_fixture.attempt WHERE run_key = p_run_key FOR UPDATE;
    IF a.status <> 'REQUESTED' THEN
        RETURN a.status;
    END IF;
    IF p_as_of < a.dispatched_at THEN
        RAISE EXCEPTION 'Invalid completion time';
    END IF;
    SELECT * INTO r FROM bls_fixture.response WHERE request_id = a.request_id AND received_at <= p_as_of;
    IF NOT FOUND AND p_as_of < a.dispatched_at + interval '10 minutes' THEN
        RETURN 'PENDING';
    END IF;
    SELECT count(*) INTO active_count FROM bls_fixture.occurrence
    WHERE release_date = a.release_date AND approved AND status IN ('DUE', 'RETRY_DUE');
    IF active_count <> 3
        OR (p_as_of AT TIME ZONE 'America/New_York')::date - a.release_date NOT BETWEEN 0 AND 7
        OR EXISTS (
            SELECT 1 FROM bls_fixture.occurrence WHERE release_date > a.release_date
            AND release_date <= (p_as_of AT TIME ZONE 'America/New_York')::date
        ) THEN
        UPDATE bls_fixture.attempt SET status = 'SKIPPED', reason = 'SCOPE_CHANGED' WHERE run_key = p_run_key;
        RETURN 'SKIPPED';
    END IF;
    digest := md5(r.body);
    IF r.http_status IS DISTINCT FROM 200 OR coalesce(r.timed_out, false) OR r.error_msg IS NOT NULL
        OR r.received_at < a.dispatched_at THEN
        failure_reason := 'SOURCE_UNAVAILABLE';
    ELSE
        BEGIN
            rows := bls_fixture.parse_employment_v1(r.body, a.period_end);
            IF jsonb_array_length(rows) IS DISTINCT FROM 7 THEN
                RAISE EXCEPTION 'Incomplete parsed scope';
            END IF;
        EXCEPTION WHEN OTHERS THEN
            failure_reason := 'INVALID_SCHEMA';
        END;
    END IF;
    IF failure_reason IS NULL THEN
        BEGIN
            IF EXISTS (
                SELECT 1 FROM jsonb_array_elements(rows) z JOIN bls_fixture.fact f
                ON f.release_date = a.release_date AND f.code = z ->> 'code'
                    AND f.period_end = (z ->> 'date')::date
                WHERE f.value IS DISTINCT FROM (z ->> 'value')::numeric
            ) THEN
                RAISE EXCEPTION 'Same release conflict';
            END IF;
            INSERT INTO bls_fixture.fact (release_date, code, period_end, value, first_observed_at, evidence_hash)
            SELECT a.release_date, z ->> 'code', (z ->> 'date')::date, (z ->> 'value')::numeric,
                p_as_of, digest FROM jsonb_array_elements(rows) z
            ON CONFLICT (release_date, code, period_end) DO NOTHING;
            INSERT INTO bls_fixture.receipt (run_key, code, status, row_count)
            SELECT p_run_key, z ->> 'code', 'VERIFIED', count(*)
            FROM jsonb_array_elements(rows) z GROUP BY z ->> 'code';
            UPDATE bls_fixture.occurrence SET status = 'RESOLVED'
            WHERE release_date = a.release_date AND approved AND status IN ('DUE', 'RETRY_DUE');
            GET DIAGNOSTICS active_count = ROW_COUNT;
            IF active_count <> 3 THEN
                RAISE EXCEPTION 'Receipt scope not resolved';
            END IF;
            UPDATE bls_fixture.attempt SET status = 'VERIFIED', response_hash = digest WHERE run_key = p_run_key;
            RETURN 'VERIFIED';
        EXCEPTION WHEN OTHERS THEN
            failure_reason := 'CONFLICTING_VALUES';
        END;
    END IF;
    INSERT INTO bls_fixture.receipt (run_key, code, status, row_count)
    SELECT p_run_key, code, 'FAILED', 0 FROM bls_fixture.occurrence
    WHERE release_date = a.release_date AND approved AND status IN ('DUE', 'RETRY_DUE');
    UPDATE bls_fixture.attempt SET status = 'FAILED', response_hash = digest, reason = failure_reason
    WHERE run_key = p_run_key;
    RETURN 'FAILED';
END
$$;
REVOKE ALL ON FUNCTION bls_fixture.finish_due_v1(text, timestamptz) FROM PUBLIC, anon, authenticated, service_role;
