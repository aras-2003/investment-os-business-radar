-- After v2 parity: wrong later transport must stop before any adapter call.
DO $test$
DECLARE
    t timestamptz:=clock_timestamp();
    edge uuid;
    incompatible uuid;
    queued bigint;
BEGIN
    SELECT count(*) INTO queued FROM net.mock_queue;
    IF EXISTS(SELECT 1 FROM investment_os_internal.br_control_execution_v1
        WHERE state='REQUESTED') THEN RAISE EXCEPTION 'TICK_V3_FIXTURE_PENDING'; END IF;
    INSERT INTO investment_os_internal.br_control_execution_v1
        (process_id,slot_at,request_id,claim_sha256,requested_at,expires_at)
    VALUES ('B.TREASURY.CAPTURE.001',t-interval '4 days',920011,repeat('c',64),
        t-interval '4 days',t-interval '4 days'+interval '2 minutes')
    RETURNING execution_id INTO edge;
    INSERT INTO investment_os_internal.br_control_execution_v1
        (process_id,slot_at,request_id,claim_sha256,requested_at,expires_at)
    VALUES ('B.NBP.CAPTURE.001',t-interval '3 days',920012,repeat('d',64),
        t-interval '3 days',t-interval '3 days'+interval '2 minutes')
    RETURNING execution_id INTO incompatible;
    BEGIN
        PERFORM investment_os_internal.br_control_tick_v1();
        RAISE EXCEPTION USING ERRCODE='Z9019',MESSAGE='WRONG_LATER_TRANSPORT_ACCEPTED';
    EXCEPTION WHEN raise_exception THEN
        IF SQLERRM<>'CONTROL_TICK_WRONG_TRANSPORT' THEN RAISE; END IF;
    END;
    IF (SELECT count(*) FROM investment_os_internal.br_control_execution_v1
        WHERE execution_id IN (edge,incompatible) AND state='REQUESTED')<>2
       OR (SELECT count(*) FROM net.mock_queue)<>queued
    THEN RAISE EXCEPTION 'TICK_V3_WRONG_TRANSPORT_SIDE_EFFECT'; END IF;
    DELETE FROM investment_os_internal.br_control_execution_v1
    WHERE execution_id IN (edge,incompatible);
    IF (investment_os_internal.br_control_tick_v1()->>'status') IS DISTINCT FROM 'IDLE'
    THEN RAISE EXCEPTION 'TICK_V3_IDLE_REGRESSION'; END IF;
END
$test$;
