-- Exercise the exact candidate through the previously verified enqueue adapter.
BEGIN;
SET LOCAL ci_adapter.as_of = '2026-03-29T08:05:00+02:00';
SET LOCAL ci_adapter.fail_second = 'false';

DO $$
DECLARE
    t constant timestamptz := '2026-03-29T08:05:00+02:00';
    result text;
BEGIN
    result := investment_os_internal.br_bronze_nbp_dispatch_authorized_v1(t, FALSE);
    IF result IS DISTINCT FROM 'BLOCKED_SOURCE_APPROVAL' THEN
        RAISE EXCEPTION 'Missing approval was accepted';
    END IF;
    INSERT INTO public.market_source_candidates
    VALUES ('DR_RAW_NBP_USDPLN_MID', 'NBP official Table A HTML manual', 'APPROVED', 1, 'NBP_AUTO_DUAL_V1');
    result := investment_os_internal.br_bronze_nbp_dispatch_authorized_v1(t, FALSE);
    IF result IS DISTINCT FROM 'BLOCKED_SOURCE_APPROVAL' THEN
        RAISE EXCEPTION 'Paid profile was accepted';
    END IF;
    UPDATE public.market_source_candidates SET access_cost_pln = 0, restriction_note = 'OTHER';
    result := investment_os_internal.br_bronze_nbp_dispatch_authorized_v1(t, FALSE);
    IF result IS DISTINCT FROM 'BLOCKED_SOURCE_APPROVAL' THEN
        RAISE EXCEPTION 'Missing automation profile was accepted';
    END IF;
    UPDATE public.market_source_candidates SET restriction_note = 'NBP_AUTO_DUAL_V1', automation_status = 'HOLD';
    result := investment_os_internal.br_bronze_nbp_dispatch_authorized_v1(t, FALSE);
    IF result IS DISTINCT FROM 'BLOCKED_SOURCE_APPROVAL' THEN
        RAISE EXCEPTION 'Held profile was accepted';
    END IF;
    UPDATE public.market_source_candidates SET automation_status = 'APPROVED';
    result := investment_os_internal.br_bronze_nbp_dispatch_authorized_v1(t, FALSE);
    IF result IS DISTINCT FROM 'NOT_DUE' OR EXISTS (SELECT 1 FROM net.mock_queue) THEN
        RAISE EXCEPTION 'No due occurrence or authorization test failed';
    END IF;
    RAISE NOTICE 'PASS: authority absence, paid, marker, held and no-due cases';
END $$;

DO $$
DECLARE
    t constant timestamptz := '2026-03-29T08:05:00+02:00';
    result text;
BEGIN
    INSERT INTO radar_runtime.mock_occurrence VALUES
        (1, 'NBP_FX', '2026-03-26', 'DUE', t),
        (2, 'NBP_FX', '2026-03-27', 'RETRY_DUE', t),
        (3, 'NBP_FX', '2026-03-27', 'DUE', t),
        (4, 'NBP_FX', '2026-03-28', 'DUE', t + interval '1 hour'),
        (5, 'OTHER', '2026-03-29', 'DUE', t),
        (6, 'NBP_FX', '2026-03-29', 'RESOLVED', t);
    result := investment_os_internal.br_bronze_nbp_dispatch_authorized_v1(t, FALSE);
    IF result IS DISTINCT FROM 'REQUESTED' OR NOT EXISTS (
        SELECT 1 FROM radar_runtime.nbp_fetch_log
        WHERE occurrence_id = 3 AND slot_at = '2026-03-29T08:00:00+02:00'
            AND run_key = 'AUTO-NBP-20260329-0800'
    ) OR (SELECT COUNT(*) FROM net.mock_queue) <> 2 THEN
        RAISE EXCEPTION 'Wrong occurrence or Warsaw slot';
    END IF;
    result := investment_os_internal.br_bronze_nbp_dispatch_authorized_v1(t, FALSE);
    IF result IS DISTINCT FROM 'PENDING_WORK' THEN
        RAISE EXCEPTION 'Pending attempt did not block';
    END IF;
    UPDATE radar_runtime.nbp_fetch_log SET status = 'VERIFIED', finished_at = t - interval '1 second';
    result := investment_os_internal.br_bronze_nbp_dispatch_authorized_v1(t, FALSE);
    IF result IS DISTINCT FROM 'FINALIZATION_REQUIRED' THEN
        RAISE EXCEPTION 'Finalization did not block';
    END IF;
    UPDATE radar_runtime.nbp_fetch_log SET archived_at = t;
    result := investment_os_internal.br_bronze_nbp_dispatch_authorized_v1(t, TRUE);
    IF result IS DISTINCT FROM 'SLOT_ALREADY_ATTEMPTED' THEN
        RAISE EXCEPTION 'Smoke bypassed slot cap';
    END IF;
    RAISE NOTICE 'PASS: deterministic due selection, Warsaw DST slot, pending and archive priority';
END $$;

DO $$
DECLARE
    t constant timestamptz := '2026-03-29T20:05:00+02:00';
    result text;
BEGIN
    INSERT INTO radar_runtime.nbp_fetch_log (
        slot_at, mode, html_request_id, api_request_id, dispatched_at, status, finished_at, archived_at
    ) VALUES (
        '2026-03-28T20:00:00+01:00', 'DUE', 101, 102, '2026-03-29T01:00:00+01:00',
        'VERIFIED', t - interval '1 hour', t - interval '1 hour'
    );
    PERFORM set_config('ci_adapter.as_of', t::text, TRUE);
    result := investment_os_internal.br_bronze_nbp_dispatch_authorized_v1(t, TRUE);
    IF result IS DISTINCT FROM 'DAILY_REQUEST_CAP' OR (SELECT COUNT(*) FROM net.mock_queue) <> 2 THEN
        RAISE EXCEPTION 'Smoke bypassed approved daily cap';
    END IF;
    IF public.decision_radar_warsaw_slot_v1('2026-10-25T02:30:00+02:00', 'FLOOR')
        IS DISTINCT FROM '2026-10-24T20:00:00+02:00'::timestamptz
        OR public.decision_radar_warsaw_slot_v1('2026-10-25T02:30:00+01:00', 'FLOOR')
        IS DISTINCT FROM '2026-10-24T20:00:00+02:00'::timestamptz THEN
        RAISE EXCEPTION 'Autumn DST fold mismatch';
    END IF;
    RAISE NOTICE 'PASS: approved daily cap includes smoke; DST fold';
END $$;

DO $$
DECLARE
    signature regprocedure := 'investment_os_internal.br_bronze_nbp_dispatch_authorized_v1(timestamptz,boolean)';
BEGIN
    IF has_function_privilege('anon', signature::oid, 'EXECUTE')
        OR has_function_privilege('authenticated', signature::oid, 'EXECUTE')
        OR has_function_privilege('service_role', signature::oid, 'EXECUTE') THEN
        RAISE EXCEPTION 'Unauthorized API role';
    END IF;
    RAISE NOTICE 'PASS: authority candidate ACL';
END $$;
ROLLBACK;
