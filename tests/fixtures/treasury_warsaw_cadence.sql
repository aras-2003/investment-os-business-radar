DO $test$
DECLARE
    am timestamptz := timestamp '2026-03-29 08:00' AT TIME ZONE 'Europe/Warsaw';
    pm timestamptz := timestamp '2026-03-29 20:00' AT TIME ZONE 'Europe/Warsaw';
    before_am timestamptz := am-interval '1 second';
    legacy_slot timestamptz := date_trunc('day',am,'UTC');
    process_code constant text := 'B.TREASURY.CAPTURE.001';
BEGIN
    IF EXISTS (
        WITH days AS (
            SELECT d::date AS d
            FROM generate_series(date '2026-01-01',date '2027-12-31',interval '1 day') AS d
        ), slots AS (
            SELECT (d+h) AT TIME ZONE 'Europe/Warsaw' AS slot
            FROM days CROSS JOIN (VALUES(time '08:00'),(time '20:00')) t(h)
        ), ordered AS (
            SELECT slot,lag(slot) OVER (ORDER BY slot) AS prior_slot,
                lead(slot) OVER (ORDER BY slot) AS next_slot FROM slots
        )
        SELECT 1 FROM ordered
        WHERE public.decision_radar_warsaw_slot_v1(slot,'FLOOR') IS DISTINCT FROM slot
           OR public.decision_radar_warsaw_slot_v1(slot,'CEIL') IS DISTINCT FROM slot
           OR public.decision_radar_warsaw_slot_v1(slot-interval '1 second','CEIL')
                IS DISTINCT FROM slot
           OR public.decision_radar_warsaw_slot_v1(slot+interval '1 second','FLOOR')
                IS DISTINCT FROM slot
           OR (prior_slot IS NOT NULL AND
                public.decision_radar_warsaw_slot_v1(slot-interval '1 second','FLOOR')
                    IS DISTINCT FROM prior_slot)
           OR (next_slot IS NOT NULL AND
                public.decision_radar_warsaw_slot_v1(slot+interval '1 second','CEIL')
                    IS DISTINCT FROM next_slot)
    ) THEN RAISE EXCEPTION 'TREASURY_WARSAW_BOUNDARY'; END IF;
    IF public.decision_radar_warsaw_slot_v1(before_am,'FLOOR') AT TIME ZONE 'Europe/Warsaw'
       IS DISTINCT FROM timestamp '2026-03-28 20:00'
       OR am IS DISTINCT FROM timestamptz '2026-03-29 06:00+00'
       OR pm IS DISTINCT FROM timestamptz '2026-03-29 18:00+00'
       OR public.decision_radar_warsaw_slot_v1(timestamptz '2026-10-25 07:00+00','FLOOR')
          IS DISTINCT FROM timestamptz '2026-10-25 07:00+00'
    THEN RAISE EXCEPTION 'TREASURY_WARSAW_DST'; END IF;

    -- The prior daily UTC reservation identity remains immutable.
    INSERT INTO investment_os_internal.br_control_execution_v1
        (process_id,slot_at,request_id,claim_sha256,requested_at,expires_at,
         finished_at,state,reason)
    VALUES (process_code,legacy_slot,91001,repeat('a',64),am,am+interval '2 minutes',
        am+interval '1 second','FAILED','RESPONSE_INVALID');
    IF investment_os_internal.br_control_plan_treasury_slot_v1(am)->>'status'
            IS DISTINCT FROM 'SLOT_USED'
       OR investment_os_internal.br_control_plan_treasury_slot_v1(pm)->>'status'
            IS DISTINCT FROM 'DISPATCH'
       OR investment_os_internal.br_control_plan_treasury_slot_v1(before_am)->>'status'
            IS DISTINCT FROM 'NOT_DUE'
       OR investment_os_internal.br_control_plan_treasury_slot_v1(am+interval '1 day')->>'status'
            IS DISTINCT FROM 'DISPATCH'
    THEN RAISE EXCEPTION 'TREASURY_LEGACY_SLOT_MAPPING'; END IF;
    IF investment_os_internal.br_control_plan_next_action_v1(true,true,true,false,true)
        IS DISTINCT FROM 'SLOT_USED'
       OR investment_os_internal.br_control_plan_next_action_v1(true,true,true,true,false)
        IS DISTINCT FROM 'FINALIZE'
       OR investment_os_internal.br_control_plan_next_action_v1(true,true,true,false,false)
        IS DISTINCT FROM 'DISPATCH'
    THEN RAISE EXCEPTION 'TREASURY_SLOT_PLAN'; END IF;

    -- An evening reservation is distinct from the morning legacy reservation.
    INSERT INTO investment_os_internal.br_control_execution_v1
        (process_id,slot_at,request_id,claim_sha256,requested_at,expires_at)
    VALUES (process_code,pm,91002,repeat('b',64),pm,pm+interval '2 minutes');
    BEGIN
        INSERT INTO investment_os_internal.br_control_execution_v1
            (process_id,slot_at,request_id,claim_sha256,requested_at,expires_at)
        VALUES (process_code,pm,91003,repeat('c',64),pm,pm+interval '2 minutes');
        RAISE EXCEPTION 'TREASURY_DUPLICATE_SLOT_ACCEPTED';
    EXCEPTION WHEN unique_violation THEN NULL;
    END;
    IF (SELECT count(*) FROM investment_os_internal.br_control_execution_v1
            WHERE process_id=process_code
              AND (requested_at AT TIME ZONE 'Europe/Warsaw')::date=date '2026-03-29')<>2
       OR (SELECT count(*) FROM investment_os_internal.br_control_execution_v1
            WHERE state='REQUESTED' AND process_id=process_code)<>1
       OR investment_os_internal.br_control_plan_treasury_slot_v1(pm)->>'status'
            IS DISTINCT FROM 'FINALIZE'
    THEN RAISE EXCEPTION 'TREASURY_SLOT_LEDGER'; END IF;
    UPDATE investment_os_internal.br_control_execution_v1
    SET state='FAILED',finished_at=pm+interval '1 second',reason='RESPONSE_INVALID'
    WHERE process_id=process_code AND slot_at=pm;
    IF investment_os_internal.br_control_plan_treasury_slot_v1(pm)->>'status'
            IS DISTINCT FROM 'SLOT_USED'
       OR investment_os_internal.br_control_plan_treasury_slot_v1(pm+interval '1 day')->>'status'
            IS DISTINCT FROM 'DISPATCH'
    THEN RAISE EXCEPTION 'TREASURY_TERMINAL_SLOT_USED'; END IF;
    -- The daily ceiling also covers old attempts before the first Warsaw slot.
    INSERT INTO investment_os_internal.br_control_execution_v1
        (process_id,slot_at,request_id,claim_sha256,requested_at,expires_at,
         finished_at,state,reason)
    VALUES (process_code,date_trunc('day',am+interval '1 day','UTC'),91004,repeat('d',64),
        am+interval '18 hours',am+interval '18 hours 2 minutes',
        am+interval '18 hours 1 second','FAILED','RESPONSE_INVALID');
    INSERT INTO investment_os_internal.br_control_execution_v1
        (process_id,slot_at,request_id,claim_sha256,requested_at,expires_at,
         finished_at,state,reason)
    VALUES (process_code,am+interval '1 day',91005,repeat('e',64),
        am+interval '1 day',am+interval '1 day 2 minutes',
        am+interval '1 day 1 second','FAILED','RESPONSE_INVALID');
    IF investment_os_internal.br_control_plan_treasury_slot_v1(pm+interval '1 day')->>'status'
            IS DISTINCT FROM 'SLOT_USED'
    THEN RAISE EXCEPTION 'TREASURY_DAILY_CAP'; END IF;
END;
$test$;

-- Exact new dispatcher with existing synthetic route and shared active scheduler.
DO $dispatch_test$
DECLARE
    process_code constant text := 'B.TREASURY.CAPTURE.001';
    cfg jsonb;
    before_count bigint;
    outcome jsonb;
    planned jsonb;
BEGIN
    SELECT decrypted_secret::jsonb INTO STRICT cfg FROM vault.decrypted_secrets
    WHERE name='br_control_treasury_route_v1';
    SELECT count(*) INTO before_count FROM net.mock_queue;
    IF investment_os_internal.br_control_dispatch_execution_v1(process_code)->>'status'
        IS DISTINCT FROM 'BLOCKED_AUTHORIZATION'
    THEN RAISE EXCEPTION 'WARSAW_DISABLED_DISPATCH'; END IF;
    UPDATE vault.decrypted_secrets
    SET decrypted_secret=jsonb_set(cfg,'{enabled}','true')::text
    WHERE name='br_control_treasury_route_v1';
    IF investment_os_internal.br_control_dispatch_execution_v1(process_code)->>'status'
        IS DISTINCT FROM 'BLOCKED_CONFIGURATION'
    THEN RAISE EXCEPTION 'WARSAW_LEGACY_CONFIGURATION'; END IF;
    UPDATE vault.decrypted_secrets SET decrypted_secret=(
        jsonb_set(cfg,'{enabled}','true')-'due_hour_utc'
        ||jsonb_build_object('cadence','WARSAW_08_20'))::text
    WHERE name='br_control_treasury_route_v1';
    -- The disposable ledger may be cleared inside this rollback-only test.
    DELETE FROM investment_os_internal.br_control_execution_v1 WHERE process_id=process_code;
    planned:=investment_os_internal.br_control_plan_treasury_slot_v1(clock_timestamp());
    outcome:=investment_os_internal.br_control_dispatch_execution_v1(process_code);
    IF planned->>'status'='DISPATCH' THEN
        IF outcome->>'status' IS DISTINCT FROM 'REQUESTED'
           OR (SELECT count(*) FROM net.mock_queue)<>before_count+1
           OR NOT EXISTS (
               SELECT 1 FROM investment_os_internal.br_control_execution_v1 e
               JOIN net.mock_queue q ON q.id=e.request_id
               WHERE e.execution_id=(outcome->>'execution_id')::uuid
                 AND e.slot_at=(planned->>'slot_at')::timestamptz
                 AND q.body->>'execution_id'=e.execution_id::text)
           OR investment_os_internal.br_control_dispatch_execution_v1(process_code)->>'status'
               IS DISTINCT FROM 'FINALIZE'
        THEN RAISE EXCEPTION 'WARSAW_DISPATCH_BINDING'; END IF;
    ELSIF planned->>'status' IS DISTINCT FROM 'NOT_DUE'
       OR outcome->>'status' IS DISTINCT FROM 'NOT_DUE'
       OR (SELECT count(*) FROM net.mock_queue)<>before_count
    THEN RAISE EXCEPTION 'WARSAW_NOT_DUE'; END IF;
    IF has_function_privilege('anon',
        'investment_os_internal.br_control_plan_treasury_slot_v1(timestamptz)','EXECUTE')
       OR has_function_privilege('authenticated',
        'investment_os_internal.br_control_dispatch_execution_v1(text)','EXECUTE')
       OR has_function_privilege('service_role',
        'investment_os_internal.br_control_dispatch_execution_v1(text)','EXECUTE')
    THEN RAISE EXCEPTION 'WARSAW_ACL'; END IF;
END;
$dispatch_test$;
