-- Exact worker candidates; all external transport and Gold calculations are synthetic.
BEGIN;
SET LOCAL ci_adapter.fail_second = 'false';
DO $$
DECLARE
    t constant timestamptz := '2026-01-02T08:05:00+01:00';
    s constant timestamptz := '2026-01-02T08:00:00+01:00';
    h constant text := '<h1>Tabela nr 001/A/NBP/2026 z dnia 2026-01-02</h1>'
        '<tr><td>dolar amerykański</td><td>1 USD</td><td>4,0123</td></tr>';
    a constant text := '{"table":"A","code":"USD","rates":[{"no":"001/A/NBP/2026",'
        '"effectiveDate":"2026-01-02","mid":4.0123}]}';
    scenario text;
    j record;
    r jsonb;
    expected text;
BEGIN
    FOR scenario IN SELECT unnest(ARRAY['success','conflict','unknown_fault','archive_fault','smoke']) LOOP
        TRUNCATE radar_runtime.nbp_fetch_log, net.mock_queue, net._http_response,
            radar_runtime.ci_receipt, radar_runtime.mock_occurrence, public.decision_radar_global_runs,
            radar_runtime.ci_attempt, public.market_observations, public.market_source_candidates RESTART IDENTITY;
        PERFORM set_config('ci_adapter.as_of', t::text, TRUE);
        PERFORM set_config('ci_adapter.writer_conflict', (scenario = 'conflict')::text, TRUE);
        PERFORM set_config('ci_adapter.writer_fault', (scenario = 'unknown_fault')::text, TRUE);
        PERFORM set_config('ci_adapter.archive_fault', (scenario = 'archive_fault')::text, TRUE);
        INSERT INTO public.market_source_candidates
        VALUES ('DR_RAW_NBP_USDPLN_MID', 'NBP official Table A HTML manual', 'APPROVED', 0, 'NBP_AUTO_DUAL_V1');
        IF scenario <> 'smoke' THEN
            INSERT INTO radar_runtime.mock_occurrence
            VALUES (1, 'NBP_FX', DATE '2026-01-02', 'DUE', t, ARRAY[DATE '2026-01-02']);
        ELSE
            INSERT INTO public.market_observations VALUES (
                'DR_RAW_NBP_USDPLN_MID', 'NBP official Table A HTML manual', DATE '2026-01-02',
                4.0123, '{"release_reference":"001/A/NBP/2026"}', 'VERIFIED'
            );
        END IF;
        r := investment_os_internal.br_bronze_nbp_worker_tick_v1(t, scenario = 'smoke');
        expected := CASE WHEN scenario = 'smoke' THEN 'SMOKE_REQUESTED' ELSE 'REQUESTED' END;
        IF r ->> 'status' IS DISTINCT FROM expected OR (SELECT COUNT(*) FROM net.mock_queue) <> 2 THEN
            RAISE EXCEPTION 'Worker dispatch failed: %', scenario;
        END IF;
        SELECT * INTO STRICT j FROM radar_runtime.nbp_fetch_log;
        r := investment_os_internal.br_bronze_nbp_worker_tick_v1(t + interval '1 second', FALSE);
        IF r ->> 'status' IS DISTINCT FROM 'PENDING_HTTP' THEN
            RAISE EXCEPTION 'Worker pending priority failed';
        END IF;
        INSERT INTO net._http_response VALUES
            (j.html_request_id, 200, FALSE, NULL, h), (j.api_request_id, 200, FALSE, NULL, a);
        IF scenario = 'unknown_fault' THEN
            BEGIN
                PERFORM investment_os_internal.br_bronze_nbp_worker_tick_v1(t + interval '600 seconds', FALSE);
                RAISE EXCEPTION 'Unknown failure was swallowed';
            EXCEPTION WHEN raise_exception THEN
                IF SQLERRM <> 'Unexpected writer fault' THEN
                    RAISE;
                END IF;
            END;
            IF EXISTS (SELECT 1 FROM radar_runtime.ci_receipt)
                OR EXISTS (SELECT 1 FROM radar_runtime.nbp_fetch_log WHERE status <> 'REQUESTED') THEN
                RAISE EXCEPTION 'Unknown fault did not roll back';
            END IF;
            CONTINUE;
        END IF;
        r := investment_os_internal.br_bronze_nbp_worker_tick_v1(t + interval '600 seconds', FALSE);
        expected := CASE scenario WHEN 'smoke' THEN 'SMOKE_PASS' WHEN 'conflict' THEN 'FAILED' ELSE 'VERIFIED' END;
        IF r ->> 'status' IS DISTINCT FROM expected THEN
            RAISE EXCEPTION 'Worker completion failed: %, %', scenario, r;
        END IF;
        IF scenario = 'smoke' THEN
            IF EXISTS (SELECT 1 FROM radar_runtime.ci_receipt)
                OR EXISTS (SELECT 1 FROM public.decision_radar_global_runs) THEN
                RAISE EXCEPTION 'Smoke created canonical writes';
            END IF;
            CONTINUE;
        END IF;
        IF scenario = 'conflict' AND NOT EXISTS (
            SELECT 1 FROM radar_runtime.ci_receipt WHERE status = 'FAILED' AND reason = 'CONFLICTING_VALUES'
                AND fact IS NULL
        ) THEN
            RAISE EXCEPTION 'Conflict not recorded as failure';
        END IF;
        r := investment_os_internal.br_bronze_nbp_worker_tick_v1(t + interval '602 seconds', FALSE);
        IF scenario = 'archive_fault' THEN
            IF r ->> 'status' IS DISTINCT FROM 'ARCHIVE_FAILED'
                OR EXISTS (SELECT 1 FROM public.decision_radar_global_runs)
                OR NOT EXISTS (
                    SELECT 1 FROM radar_runtime.nbp_fetch_log
                    WHERE archive_attempts = 1 AND archived_at IS NULL AND archive_error IS NOT NULL
                ) THEN
                RAISE EXCEPTION 'Archive fault handling failed';
            END IF;
            PERFORM set_config('ci_adapter.archive_fault', 'false', TRUE);
            r := investment_os_internal.br_bronze_nbp_worker_tick_v1(t + interval '603 seconds', FALSE);
        END IF;
        IF r ->> 'status' IS DISTINCT FROM 'FINALIZED'
            OR (SELECT COUNT(*) FROM public.decision_radar_global_runs) <> 1
            OR NOT EXISTS (SELECT 1 FROM radar_runtime.nbp_fetch_log WHERE archived_at IS NOT NULL)
            OR (SELECT COUNT(*) FROM net.mock_queue) <> 2 THEN
            RAISE EXCEPTION 'Worker archive priority failed: %, %', scenario, r;
        END IF;
        IF scenario = 'conflict' AND (SELECT COUNT(*) FROM radar_runtime.ci_attempt) <> 1 THEN
            RAISE EXCEPTION 'Failed occurrence attempt not recorded';
        END IF;
        r := investment_os_internal.br_bronze_nbp_worker_tick_v1(t + interval '604 seconds', FALSE);
        IF r ->> 'status' IS DISTINCT FROM 'SLOT_ALREADY_ATTEMPTED'
            OR (SELECT COUNT(*) FROM public.decision_radar_global_runs) <> 1
            OR (SELECT COUNT(*) FROM net.mock_queue) <> 2 THEN
            RAISE EXCEPTION 'Worker replay created duplicate effects';
        END IF;
    END LOOP;
    RAISE NOTICE 'PASS: worker dispatch, pending, success, conflict, unknown fault, archive recovery and smoke';
END $$;
ROLLBACK;
