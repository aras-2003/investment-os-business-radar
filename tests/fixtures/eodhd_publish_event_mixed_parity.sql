-- Shared-event four-variant regression: exact legacy dependencies; synthetic transport only.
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
    ts timestamptz := statement_timestamp()-interval '20 seconds';
    cap uuid;
    eid uuid;
    retrieved timestamptz;
    sha text;
    original_available timestamptz;
    variant int;
    body bytea;
    raw_rows jsonb;
    adj_rows jsonb;
    selected jsonb;
    proof jsonb;
    saved_count bigint;
    rejected boolean;
    signature text := 'investment_os_internal.br_silver_eodhd_publish_event_v1(uuid,jsonb)';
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
    FOR variant IN 1..4 LOOP
        cap := gen_random_uuid();
        eid := gen_random_uuid();
        retrieved := ts+variant*interval '2 seconds';
        SELECT convert_to(jsonb_agg(jsonb_build_object('date',d,'open',10,'high',12,'low',9,
            'close',CASE WHEN ord=n AND variant=3 THEN 11.00005
                WHEN ord=n AND variant=4 THEN 11.1 ELSE 11 END,
            'adjusted_close',CASE WHEN ord=n AND variant=4 THEN 11.1 ELSE 11 END,
            'volume',100+variant) ORDER BY ord)::text,'UTF8'),
            jsonb_agg(jsonb_build_object('date',d,'value',CASE WHEN ord=n AND variant=3 THEN 11.00005
                WHEN ord=n AND variant=4 THEN 11.1 ELSE 11 END) ORDER BY ord),
            jsonb_agg(jsonb_build_object('date',d,'value',CASE WHEN ord=n AND variant=4 THEN 11.1
                ELSE 11 END) ORDER BY ord)
        INTO body,raw_rows,adj_rows FROM unnest(days) WITH ORDINALITY AS s(d,ord);
        selected := jsonb_build_object('DR_SCOPE_ETF_DAILY_CLOSE_RAW',raw_rows,
            'DR_SCOPE_ETF_DAILY_CLOSE_ADJUSTED',adj_rows);
        sha := encode(sha256(body),'hex');
        INSERT INTO investment_os_internal.br_bronze_capture_v1 VALUES(
            cap,'EODHD_CURRENT_EOD_V1','https://eodhd.com/api/eod/'||sym||'?from='||first_day::text
            ||'&to='||target::text||'&period=d&order=a&fmt=json',
            retrieved,retrieved+interval '1 second','application/json','1.0.0',body,sha);
        INSERT INTO investment_os_internal.br_control_execution_v1 VALUES(
            eid,'SUCCEEDED','EDGE_CLAIM',retrieved-interval '1 second',retrieved+interval '5 seconds',
            retrieved+interval '2 seconds',cap,NULL,
            variant,retrieved-interval '2 seconds','B.SYNTH.CAPTURE.001');
        IF investment_os_internal.br_eodhd_record_retrieval_v1(
            eid,sym,first_day,target,retrieved,sha)<>1 THEN RAISE EXCEPTION 'record event'; END IF;
        -- Synthetic cutoff alignment within one isolated multi-statement transaction.
        UPDATE investment_os_internal.br_bronze_retrieval_event_v1
            SET recorded_at=retrieved+interval '3 seconds' WHERE execution_id=eid;
        IF variant=3 THEN
            rejected := false;
            BEGIN
                PERFORM investment_os_internal.br_silver_eodhd_publish_event_v1(eid,selected);
            EXCEPTION WHEN raise_exception THEN
                IF SQLERRM<>'EODHD_EVENT_READBACK_REJECTED' THEN RAISE; END IF;
                rejected := true;
            END;
            IF NOT rejected OR (SELECT count(*) FROM public.decision_radar_scoped_raw_facts)<>2*n
                OR (SELECT count(*) FROM investment_os_internal.eodhd_vintage_receipts)<>2
                OR (SELECT count(*) FROM public.decision_radar_ingestion_receipts)<>2
                OR (SELECT max(recorded_at) FROM investment_os_internal.eodhd_vintage_receipts)<>original_available
                OR EXISTS(SELECT 1 FROM investment_os_internal.br_eodhd_current_result_v1 s
                    WHERE s.execution_id=eid)
                OR NOT EXISTS(SELECT 1 FROM investment_os_internal.br_bronze_retrieval_event_v1 r
                    WHERE r.execution_id=eid)
                THEN RAISE EXCEPTION 'mixed pair did not roll back'; END IF;
        ELSE
            proof := investment_os_internal.br_silver_eodhd_publish_event_v1(eid,selected);
            IF variant=2 THEN
                IF proof->>'status' IS DISTINCT FROM 'VERIFIED_NO_CHANGE'
                    OR (proof->>'facts_written')::int IS DISTINCT FROM 0
                    OR (proof#>>'{series,DR_SCOPE_ETF_DAILY_CLOSE_RAW,original_retrieved_at}')::timestamptz
                        IS DISTINCT FROM ts+interval '2 seconds'
                    OR (SELECT count(*) FROM public.decision_radar_scoped_raw_facts)<>2*n
                    OR (SELECT count(*) FROM investment_os_internal.eodhd_vintage_receipts)<>2
                    THEN RAISE EXCEPTION 'no-change altered history'; END IF;
            ELSE
                IF proof->>'status' IS DISTINCT FROM 'VERIFIED_WRITTEN'
                    OR (proof->>'facts_written')::int IS DISTINCT FROM 2*n
                    THEN RAISE EXCEPTION 'write not verified'; END IF;
            END IF;
            IF variant=1 THEN
                SELECT max(recorded_at) INTO original_available FROM investment_os_internal.eodhd_vintage_receipts;
            END IF;
            proof := investment_os_internal.br_silver_eodhd_publish_event_v1(eid,selected);
            IF proof->>'status' IS DISTINCT FROM 'ALREADY_RECORDED'
                OR (proof->>'facts_written')::int<>0 THEN RAISE EXCEPTION 'same-event replay'; END IF;
        END IF;
    END LOOP;
    SELECT count(*) INTO saved_count FROM public.decision_radar_scoped_raw_facts;
    IF saved_count<>4*n OR (SELECT count(*) FROM investment_os_internal.eodhd_vintage_receipts)<>4
        OR (SELECT count(*) FROM public.decision_radar_ingestion_receipts)<>4
        OR (SELECT count(*) FROM investment_os_internal.br_bronze_capture_v1)<>4
        OR (SELECT count(*) FROM investment_os_internal.br_bronze_retrieval_event_v1)<>4
        OR (SELECT count(*) FROM investment_os_internal.br_eodhd_current_result_v1)<>3
        OR (SELECT count(*) FROM investment_os_internal.br_eodhd_current_result_v1
            WHERE status='VERIFIED_WRITTEN')<>2
        OR (SELECT count(*) FROM investment_os_internal.br_eodhd_current_result_v1
            WHERE status='VERIFIED_NO_CHANGE')<>1
        THEN RAISE EXCEPTION 'final revision cardinality'; END IF;
    IF EXISTS (SELECT 1 FROM unnest(ARRAY['anon','authenticated','service_role']) r
        WHERE has_function_privilege(r,signature,'EXECUTE')) THEN RAISE EXCEPTION 'ACL'; END IF;
END;
$test$;
