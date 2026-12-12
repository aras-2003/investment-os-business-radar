-- Actual dispatch, completion, parser and capture; synthetic responses and receipt dependency.
-- Every case runs with isolated fixture state and explicitly controlled time.
BEGIN;
SET LOCAL ci_adapter.fail_second = 'false';
DO $$
DECLARE
    t constant timestamptz := '2026-01-02T08:05:00+01:00';
    s constant timestamptz := '2026-01-02T08:00:00+01:00';
    html constant text := '<h1>Tabela nr 001/A/NBP/2026 z dnia 2026-01-02</h1>'
        '<tr><td>dolar amerykański</td><td>1 USD</td><td>4,0123</td></tr>';
    api constant text := '{"table":"A","code":"USD","rates":[{"no":"001/A/NBP/2026",'
        '"effectiveDate":"2026-01-02","mid":4.0123}]}';
    scenario text;
    expected text;
    result text;
    j record;
BEGIN
    FOR scenario IN SELECT unnest(ARRAY[
        'success','timeout','mismatch','stale','revoked','resolved','log_failure'
    ]) LOOP
        TRUNCATE radar_runtime.nbp_fetch_log, net.mock_queue, net._http_response,
            radar_runtime.ci_receipt, radar_runtime.mock_occurrence RESTART IDENTITY;
        DELETE FROM public.market_source_candidates WHERE indicator_code = 'DR_RAW_NBP_USDPLN_MID';
        INSERT INTO public.market_source_candidates
            (indicator_code, provider, automation_status, access_cost_pln, restriction_note)
        VALUES ('DR_RAW_NBP_USDPLN_MID', 'NBP official Table A HTML manual',
            'APPROVED', 0, 'NBP_AUTO_DUAL_V1');
        INSERT INTO radar_runtime.mock_occurrence
            (occurrence_id, source_group, source_date, status, next_check_at, expected_dates)
        VALUES (1, 'NBP_FX', DATE '2026-01-02', 'DUE', t,
            ARRAY[CASE WHEN scenario='stale' THEN DATE '2026-01-01' ELSE DATE '2026-01-02' END]);
        PERFORM set_config('ci_adapter.as_of', t::text, TRUE);
        result := investment_os_internal.br_bronze_nbp_dispatch_authorized_v1(t, FALSE);
        IF result IS DISTINCT FROM 'REQUESTED' OR (SELECT COUNT(*) FROM net.mock_queue) <> 2 THEN
            RAISE EXCEPTION 'Dispatch failed in %', scenario;
        END IF;
        SELECT * INTO STRICT j FROM radar_runtime.nbp_fetch_log WHERE slot_at=s;
        INSERT INTO net._http_response VALUES (j.html_request_id,200,FALSE,NULL,html);
        result := investment_os_internal.br_bronze_nbp_finish_due_v1(s,t+interval '599 seconds');
        IF result IS DISTINCT FROM 'PENDING_HTTP' OR EXISTS (SELECT 1 FROM radar_runtime.ci_receipt)
            OR EXISTS (SELECT 1 FROM radar_runtime.nbp_fetch_log WHERE finished_at IS NOT NULL) THEN
            RAISE EXCEPTION 'Pending response caused effects';
        END IF;

        IF scenario <> 'timeout' THEN
            INSERT INTO net._http_response VALUES (
                j.api_request_id,200,FALSE,NULL,
                CASE WHEN scenario='mismatch' THEN replace(api,'4.0123','4.1234') ELSE api END
            );
        END IF;
        IF scenario='revoked' THEN
            UPDATE public.market_source_candidates SET automation_status='NEEDS_PERMISSION'
            WHERE indicator_code='DR_RAW_NBP_USDPLN_MID';
        ELSIF scenario='resolved' THEN
            UPDATE radar_runtime.mock_occurrence SET status='RESOLVED';
        END IF;

        IF scenario='log_failure' THEN
            ALTER TABLE radar_runtime.nbp_fetch_log ADD CONSTRAINT ci_no_verified CHECK (status <> 'VERIFIED');
            BEGIN
                PERFORM investment_os_internal.br_bronze_nbp_finish_due_v1(s,t+interval '600 seconds');
                RAISE EXCEPTION 'Injected log failure did not fail';
            EXCEPTION WHEN check_violation THEN
                NULL;
            END;
            IF EXISTS (SELECT 1 FROM radar_runtime.ci_receipt)
                OR EXISTS (SELECT 1 FROM radar_runtime.mock_occurrence WHERE status <> 'DUE')
                OR EXISTS (SELECT 1 FROM radar_runtime.nbp_fetch_log WHERE status <> 'REQUESTED') THEN
                RAISE EXCEPTION 'Receipt or occurrence survived log rollback';
            END IF;
            ALTER TABLE radar_runtime.nbp_fetch_log DROP CONSTRAINT ci_no_verified;
        END IF;

        expected := CASE WHEN scenario IN ('success','log_failure') THEN 'VERIFIED'
            WHEN scenario='resolved' THEN 'SKIPPED' ELSE 'FAILED' END;
        result := investment_os_internal.br_bronze_nbp_finish_due_v1(s,t+interval '600 seconds');
        IF result IS DISTINCT FROM expected THEN
            RAISE EXCEPTION 'Unexpected outcome % in %',result,scenario;
        END IF;
        IF NOT EXISTS (
            SELECT 1 FROM radar_runtime.nbp_fetch_log l
            WHERE l.slot_at=s AND l.status=expected
                AND l.finished_at=t+CASE WHEN expected IN ('VERIFIED','FAILED') THEN interval '601 seconds'
                    ELSE interval '600 seconds' END
                AND l.html_hash=md5(html)
                AND l.api_hash IS NOT DISTINCT FROM CASE WHEN scenario='timeout' THEN NULL
                    WHEN scenario='mismatch' THEN md5(replace(api,'4.0123','4.1234')) ELSE md5(api) END
        ) THEN
            RAISE EXCEPTION 'Completion evidence mismatch in %', scenario;
        END IF;
        IF expected='VERIFIED' THEN
            IF NOT EXISTS (
                SELECT 1 FROM public.decision_radar_occurrence_queue_v1(t+interval '600 seconds')
                WHERE occurrence_id=1 AND status='DUE'
            ) OR NOT EXISTS (
                SELECT 1 FROM public.decision_radar_occurrence_queue_v1(t+interval '601 seconds')
                WHERE occurrence_id=1 AND status='RESOLVED'
            ) THEN
                RAISE EXCEPTION 'Receipt visibility must respect persisted timestamp';
            END IF;
            IF NOT EXISTS (
                SELECT 1 FROM radar_runtime.ci_receipt r
                JOIN radar_runtime.nbp_fetch_log l ON l.run_key=r.run_key
                JOIN radar_runtime.mock_occurrence o ON o.occurrence_id=r.occurrence_id
                WHERE r.status='VERIFIED' AND r.fact=l.parsed AND r.fact->>'value'='4.0123'
                    AND r.fact->>'release_reference'='001/A/NBP/2026' AND o.status='RESOLVED'
            ) THEN
                RAISE EXCEPTION 'Missing fact/receipt/occurrence binding';
            END IF;
        ELSIF expected='FAILED' THEN
            IF NOT EXISTS (
                SELECT 1 FROM radar_runtime.ci_receipt
                WHERE status='FAILED' AND fact IS NULL AND reason = CASE scenario
                    WHEN 'timeout' THEN 'SOURCE_UNAVAILABLE' WHEN 'mismatch' THEN 'INVALID_SCHEMA'
                    WHEN 'stale' THEN 'STALE_VINTAGE' WHEN 'revoked' THEN 'CONFLICTING_VALUES' END
            ) THEN
                RAISE EXCEPTION 'Failure receipt mismatch in %',scenario;
            END IF;
        ELSIF EXISTS (SELECT 1 FROM radar_runtime.ci_receipt) THEN
            RAISE EXCEPTION 'Skipped occurrence wrote a receipt';
        END IF;
        result := investment_os_internal.br_bronze_nbp_finish_due_v1(s,t+interval '601 seconds');
        IF result IS DISTINCT FROM 'NOT_REQUESTED'
            OR (SELECT COUNT(*) FROM radar_runtime.ci_receipt) <> (CASE WHEN expected='SKIPPED' THEN 0 ELSE 1 END)
            OR (SELECT COUNT(*) FROM net.mock_queue) <> 2 THEN
            RAISE EXCEPTION 'Completion replay created an effect';
        END IF;
        RAISE NOTICE 'PASS: NBP lifecycle %',scenario;
    END LOOP;
END $$;
DO $$
DECLARE
    signature regprocedure := 'investment_os_internal.br_bronze_nbp_finish_due_v1(timestamptz,timestamptz)';
BEGIN
    IF has_function_privilege('anon',signature::oid,'EXECUTE')
        OR has_function_privilege('authenticated',signature::oid,'EXECUTE')
        OR has_function_privilege('service_role',signature::oid,'EXECUTE') THEN
        RAISE EXCEPTION 'Unexpected completion API privilege';
    END IF;
END $$;
ROLLBACK;
