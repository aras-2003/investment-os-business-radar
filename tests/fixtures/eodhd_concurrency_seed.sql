-- Synthetic shared event seed for disposable local database only.
SET LOCAL TimeZone='UTC';
SET LOCAL DateStyle='ISO, YMD';
CREATE TRIGGER enforce_gate BEFORE INSERT OR UPDATE ON public.decision_radar_scoped_raw_facts
    FOR EACH ROW EXECUTE FUNCTION investment_os_internal.enforce_eodhd_series_gate_v1();
CREATE TABLE investment_os_internal.p01_case_input(case_no int PRIMARY KEY,execution_id uuid,selected jsonb);
DO $test$
DECLARE
    sym text := 'SYNTH.LSE';
    target date := (statement_timestamp() AT TIME ZONE 'UTC')::date-1;
    first_day date := target-364;
    days date[];
    ts timestamptz := statement_timestamp()-interval '30 seconds';
    cap uuid := gen_random_uuid();
    body bytea;
    raw_rows jsonb;
    selected jsonb;
    sha text;
    variant int;
    eid uuid;
    retrieved timestamptz;
BEGIN
    days := investment_os_internal.eodhd_expected_sessions_v1(sym,first_day,target);
    IF cardinality(days) NOT BETWEEN 200 AND 260 THEN RAISE EXCEPTION 'fixture calendar'; END IF;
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
    FOR variant IN 1..4 LOOP
        eid := gen_random_uuid();
        retrieved := ts+CASE WHEN variant=1 THEN interval '0 seconds' ELSE interval '10 seconds' END;
        INSERT INTO investment_os_internal.br_control_execution_v1 VALUES(
            eid,'SUCCEEDED','EDGE_CLAIM',retrieved-interval '1 second',retrieved+interval '5 seconds',
            retrieved+interval '2 seconds',cap,NULL,
            variant,retrieved-interval '2 seconds','B.SYNTH.CAPTURE.001');
        IF investment_os_internal.br_eodhd_record_retrieval_v1(
            eid,sym,first_day,target,retrieved,sha)<>1 THEN RAISE EXCEPTION 'record event'; END IF;
        INSERT INTO investment_os_internal.p01_case_input VALUES(variant,eid,selected);
    END LOOP;
END;
$test$;
