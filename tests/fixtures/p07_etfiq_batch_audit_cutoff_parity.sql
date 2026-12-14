-- Exact audit and admitted batch-scope functions must be installed over synthetic dependencies.
DO $test$
DECLARE
    t timestamptz:='2026-01-01 10:00:00+00';
    k text:='AUTO-ETFIQ-20260101-1100';
    v jsonb;
    cutoff timestamptz;
BEGIN
    INSERT INTO radar_runtime.etfiq_fetch_log VALUES(k,'DUE','REQUESTED',t,t,
        '[{"kind":"SPY","url":"https://etfiq.com/funds/spy/technical/","request_id":101},
          {"kind":"VOO","url":"https://etfiq.com/markets/","request_id":102}]',
        ARRAY[1,2],ARRAY[1,2],NULL,NULL,NULL);
    INSERT INTO investment_os_internal.br_control_execution_v1 VALUES
        (k,'B.ETFIQ.SPY.001',101,'DIRECT_ETFIQ_PAGE',t,t,t+interval '10 minutes',NULL,
            'REQUESTED','[{"occurrence_id":1}]'),
        (k,'B.ETFIQ.VOO.001',102,'DIRECT_ETFIQ_PAGE',t,t,t+interval '10 minutes',NULL,
            'REQUESTED','[{"occurrence_id":2}]');
    v:=investment_os_internal.br_etfiq_batch_audit_v1(k,t);
    IF v->>'status'<>'PENDING' OR v#>>'{scope,pending}'<>'2' THEN RAISE EXCEPTION 'P07_PENDING_BOUNDARY'; END IF;
    UPDATE investment_os_internal.br_control_execution_v1 SET state='FAILED',finished_at=t+interval '2 minutes'
    WHERE request_id=101;
    FOREACH cutoff IN ARRAY ARRAY[t-interval '1 microsecond',t+interval '1 minute',NULL,'infinity'::timestamptz]
    LOOP
        BEGIN
            PERFORM investment_os_internal.br_etfiq_batch_audit_v1(k,cutoff);
            RAISE EXCEPTION 'P07_FUTURE_STATE_ACCEPTED';
        EXCEPTION WHEN raise_exception THEN
            IF SQLERRM<>'ETFIQ_AUDIT_CUTOFF' THEN RAISE; END IF;
        END;
    END LOOP;
    v:=investment_os_internal.br_etfiq_batch_audit_v1(k,t+interval '2 minutes');
    IF v->>'status'<>'PENDING' OR v#>>'{scope,pending}'<>'1' OR v#>>'{scope,failed}'<>'1'
    THEN RAISE EXCEPTION 'P07_PAGE_BOUNDARY'; END IF;
    IF has_function_privilege('service_role',
        'investment_os_internal.br_etfiq_batch_audit_v1(text,timestamptz)','EXECUTE')
    THEN RAISE EXCEPTION 'P07_AUDIT_ACL'; END IF;
END;
$test$;
