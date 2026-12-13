-- Disposable CI only: reproduce the existing Warsaw slot dependency's semantics.
-- This fixture is not a migration or a production scheduling implementation.
BEGIN;
CREATE FUNCTION public.decision_radar_warsaw_slot_v1(p_time timestamptz,p_direction text)
RETURNS timestamptz LANGUAGE sql IMMUTABLE STRICT SET search_path=''
AS $fixture$
    WITH x AS (SELECT p_time AT TIME ZONE 'Europe/Warsaw' AS t)
    SELECT (CASE WHEN p_direction='CEIL' THEN
        CASE WHEN t::time<=time '08:00' THEN t::date+time '08:00'
             WHEN t::time<=time '20:00' THEN t::date+time '20:00'
             ELSE (t::date+1)+time '08:00' END
        WHEN p_direction='FLOOR' THEN
        CASE WHEN t::time>=time '20:00' THEN t::date+time '20:00'
             WHEN t::time>=time '08:00' THEN t::date+time '08:00'
             ELSE (t::date-1)+time '20:00' END END) AT TIME ZONE 'Europe/Warsaw'
    FROM x
$fixture$;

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
    IF NOT EXISTS (
        SELECT 1 FROM investment_os_internal.br_control_execution_v1
        WHERE process_id=process_code
          AND public.decision_radar_warsaw_slot_v1(requested_at,'FLOOR')=am
    ) THEN RAISE EXCEPTION 'TREASURY_LEGACY_SLOT_MAPPING'; END IF;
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
            WHERE state='REQUESTED')<>1
       OR EXISTS (SELECT 1 FROM net.mock_queue)
    THEN RAISE EXCEPTION 'TREASURY_SLOT_LEDGER'; END IF;
END;
$test$;
ROLLBACK;
