-- Exact legacy and P01 functions installed in disposable schemas; synthetic transport metadata.
SET LOCAL TimeZone = 'UTC';
SET LOCAL DateStyle = 'ISO, YMD';
CREATE TRIGGER enforce_gate BEFORE INSERT OR UPDATE ON public.decision_radar_scoped_raw_facts
    FOR EACH ROW EXECUTE FUNCTION investment_os_internal.enforce_eodhd_series_gate_v1();
DO $test$
DECLARE
    sym text := 'SYNTH.LSE';
    target date := (statement_timestamp() AT TIME ZONE 'UTC')::date-1;
    first_day date := target-364;
    days date[];
    n int;
    ts timestamptz := statement_timestamp()-interval '30 seconds';
    cap uuid := gen_random_uuid();
    e1 uuid := gen_random_uuid();
    e2 uuid := gen_random_uuid();
    body bytea;
    raw_rows jsonb;
    selected jsonb;
    proof jsonb;
    sha text;
    old_available timestamptz;
    old_recorded timestamptz;
    variant int;
    eid uuid;
    retrieved timestamptz;
BEGIN
    days := investment_os_internal.eodhd_expected_sessions_v1(sym,first_day,target);
    n := cardinality(days);
    IF n IS NULL OR n NOT BETWEEN 200 AND 260 THEN RAISE EXCEPTION 'fixture calendar'; END IF;
    INSERT INTO investment_os_internal.eodhd_series_gate
    SELECT '00000000-0000-0000-0000-000000000001',sym,indicator_code,candidate_id,'USD',
        'APPROVED',jsonb_build_object('production_approved',true,
        'price_anchors',jsonb_build_array(jsonb_build_object('date',days[1],'raw_close',11)),
        'capture_adjustment_policy',jsonb_build_object('mode','ACCUMULATION_EQUALITY')),ts
    FROM public.market_source_candidates;
    SELECT convert_to(jsonb_agg(jsonb_build_object('date',d,'open',10,'high',12,'low',9,
        'close',11,'adjusted_close',11,'volume',100) ORDER BY d)::text,'UTF8'),
        jsonb_agg(jsonb_build_object('date',d,'value',11) ORDER BY d)
    INTO body,raw_rows FROM unnest(days) d;
    sha := encode(sha256(body),'hex');
    selected := jsonb_build_object('DR_SCOPE_ETF_DAILY_CLOSE_RAW',raw_rows,
        'DR_SCOPE_ETF_DAILY_CLOSE_ADJUSTED',raw_rows);
    INSERT INTO investment_os_internal.br_bronze_capture_v1 VALUES(
        cap,'EODHD_CURRENT_EOD_V1','https://eodhd.com/api/eod/'||sym||'?from='||first_day::text
        ||'&to='||target::text||'&period=d&order=a&fmt=json',
        ts,ts+interval '1 second','application/json','1.0.0',body,sha);
    FOR variant IN 1..2 LOOP
        eid := CASE WHEN variant=1 THEN e1 ELSE e2 END;
        retrieved := ts+(variant-1)*interval '10 seconds';
        INSERT INTO investment_os_internal.br_control_execution_v1 VALUES(
            eid,'SUCCEEDED','EDGE_CLAIM',retrieved-interval '1 second',retrieved+interval '5 seconds',
            retrieved+interval '2 seconds',cap,NULL,
            variant,retrieved-interval '2 seconds','B.SYNTH.CAPTURE.001');
        IF investment_os_internal.br_eodhd_record_retrieval_v1(
            eid,sym,first_day,target,retrieved,sha)<>1 THEN RAISE EXCEPTION 'record event'; END IF;
        -- Synthetic cutoff alignment inside one multi-statement rollback transaction.
        UPDATE investment_os_internal.br_bronze_retrieval_event_v1
            SET recorded_at=retrieved+interval '3 seconds' WHERE execution_id=eid;
        proof := investment_os_internal.br_silver_eodhd_publish_event_v1(eid,selected);
        IF variant=1 THEN
            IF proof->>'status' IS DISTINCT FROM 'VERIFIED_WRITTEN'
                OR (proof->>'facts_written')::int<>2*n THEN RAISE EXCEPTION 'first write'; END IF;
            SELECT max(recorded_at) INTO old_available FROM investment_os_internal.eodhd_vintage_receipts;
        ELSE
            IF proof->>'status' IS DISTINCT FROM 'VERIFIED_NO_CHANGE'
                OR (proof->>'facts_written')::int<>0
                OR (proof->>'request_retrieved_at')::timestamptz IS DISTINCT FROM retrieved
                OR (proof#>>'{series,DR_SCOPE_ETF_DAILY_CLOSE_RAW,original_retrieved_at}')::timestamptz
                    IS DISTINCT FROM ts THEN RAISE EXCEPTION 'no-change event'; END IF;
        END IF;
        SELECT recorded_at INTO old_recorded FROM investment_os_internal.br_eodhd_current_result_v1
            WHERE execution_id=eid;
        proof := investment_os_internal.br_silver_eodhd_publish_event_v1(eid,selected);
        IF proof->>'status' IS DISTINCT FROM 'ALREADY_RECORDED'
            OR (proof->>'facts_written')::int<>0
            OR (proof->>'recorded_at')::timestamptz IS DISTINCT FROM old_recorded
            THEN RAISE EXCEPTION 'publication replay'; END IF;
    END LOOP;
    IF (SELECT count(*) FROM investment_os_internal.br_bronze_capture_v1)<>1
        OR (SELECT count(*) FROM investment_os_internal.br_bronze_retrieval_event_v1)<>2
        OR (SELECT count(*) FROM investment_os_internal.br_eodhd_current_result_v1)<>2
        OR (SELECT count(*) FROM public.decision_radar_scoped_raw_facts)<>2*n
        OR (SELECT count(*) FROM investment_os_internal.eodhd_vintage_receipts)<>2
        OR (SELECT max(recorded_at) FROM investment_os_internal.eodhd_vintage_receipts)<>old_available
        OR (SELECT count(*) FROM public.decision_radar_ingestion_receipts)<>2
        THEN RAISE EXCEPTION 'deduplication cardinality or original availability'; END IF;
    IF EXISTS (SELECT 1 FROM unnest(ARRAY['anon','authenticated','service_role']) r
        WHERE has_table_privilege(r,'investment_os_internal.br_eodhd_current_result_v1',
            'SELECT,INSERT,UPDATE,DELETE')
        OR has_function_privilege(r,'investment_os_internal.br_silver_eodhd_publish_event_v1(uuid,jsonb)',
            'EXECUTE')) THEN RAISE EXCEPTION 'ACL'; END IF;
END;
$test$;
