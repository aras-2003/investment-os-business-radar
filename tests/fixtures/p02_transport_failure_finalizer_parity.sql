-- Actual reservation, capture, failure scope/binder and proof; synthetic application relations.
CREATE TRIGGER p02_transport_failure_receipt BEFORE INSERT ON decision_radar_ingestion_receipts
FOR EACH ROW EXECUTE FUNCTION pg_temp.br_etfiq_bind_transport_failure_v1();
DO $test$
DECLARE
    t timestamptz;
    d date;
    u text:='https://etfiq.com/funds/spy/technical/';
    k text;
    html text;
    eid uuid;
    outcome jsonb;
    reason text;
    scenario int;
BEGIN
    FOR scenario IN 1..5 LOOP
        BEGIN
            t:=clock_timestamp()-CASE WHEN scenario=3 THEN interval '11 minutes' ELSE interval '1 second' END;
            d:=(t AT TIME ZONE 'America/New_York')::date-1;
            k:='AUTO-ETFIQ-'||to_char(t AT TIME ZONE 'Europe/Warsaw','YYYYMMDD-HH24MI');
            html:='<link rel="canonical" href="'||u||'"><script>{"dateModified":"'||d||'"}</script>'
                ||'<div aria-label="SPY daily chart, 200 days to '||to_char(d,'Mon DD, YYYY')
                ||': close, adjusted for distributions, 102.5, 50-day average 101, 200-day average 100"></div>'
                ||'<tr data-tz-ma="SMA 200" data-tz-v="100"><span>+2.5%</span></tr>'||repeat(' ',10000);
            INSERT INTO market_indicators VALUES('DR_EQ_SPY_MA200_DISTANCE',true);
            INSERT INTO market_source_candidates VALUES(
                'DR_EQ_SPY_MA200_DISTANCE','ETFIQ computed metrics','APPROVED',0,u);
            INSERT INTO decision_radar_source_occurrences
            SELECT id,'DR_EQ_SPY_MA200_DISTANCE',v,'ETFIQ_COMPUTED',
                'ETFIQ computed metrics',ARRAY[v],'ETFIQ '||v::text,'GLOBAL',
                t-interval '1 hour',t-interval '1 hour',t-interval '1 hour'
            FROM (VALUES(7,d),(8,d-1)) s(id,v);
            INSERT INTO etfiq_queue VALUES(7,'DUE',t-interval '1 hour'),(8,'DUE',t-interval '1 hour');
            INSERT INTO etfiq_fetch_log VALUES(k,'DUE','REQUESTED',t,t,
                jsonb_build_array(jsonb_build_object('kind','SPY','url',u,'request_id',101)),
                ARRAY[7,8]::bigint[],NULL);
            SELECT execution_id INTO STRICT eid FROM pg_temp.br_control_execution_v1 WHERE request_id=101;
            IF scenario<>3 THEN
                outcome:=pg_temp.br_control_finalize_etfiq_transport_failure_v1(eid);
                IF outcome->>'status' IS DISTINCT FROM 'NOT_FINALIZED'
                    OR outcome->>'transport_status' IS DISTINCT FROM 'PENDING'
                THEN RAISE EXCEPTION 'FAILURE_PENDING'; END IF;
                INSERT INTO _http_response VALUES(101,200,false,NULL,t,html);
                BEGIN
                    PERFORM pg_temp.br_control_finalize_etfiq_transport_failure_v1(eid);
                    RAISE EXCEPTION 'UNEXPECTED_VALID_RESPONSE';
                EXCEPTION WHEN raise_exception THEN
                    IF SQLERRM<>'ETFIQ_TRANSPORT_NOT_FAILURE' THEN RAISE; END IF;
                END;
                IF EXISTS(SELECT 1 FROM pg_temp.br_bronze_capture_v1)
                    OR EXISTS(SELECT 1 FROM pg_temp.br_bronze_retrieval_event_v1)
                THEN RAISE EXCEPTION 'FAILURE_VALID_RESPONSE_RESIDUE'; END IF;
                UPDATE market_source_candidates SET automation_status='REVOKED';
                outcome:=pg_temp.br_control_finalize_etfiq_transport_failure_v1(eid);
                IF outcome->>'transport_status' IS DISTINCT FROM 'NO_ELIGIBLE_TARGETS'
                    OR outcome->>'status' IS DISTINCT FROM 'NOT_FINALIZED'
                THEN RAISE EXCEPTION 'FAILURE_REVOKED_PENDING'; END IF;
                UPDATE market_source_candidates SET automation_status='APPROVED';
            END IF;
            reason:=CASE WHEN scenario=3 THEN 'RESPONSE_EXPIRED'
                WHEN scenario=2 THEN 'ADAPTER_REJECTED' ELSE 'RESPONSE_INVALID' END;
            IF scenario=2 THEN
                UPDATE _http_response SET content=repeat(' ',11000);
            ELSIF scenario<>3 THEN
                UPDATE _http_response SET status_code=503;
            END IF;
            IF scenario=4 THEN
                UPDATE market_source_candidates SET automation_status='REVOKED';
            ELSIF scenario=5 THEN
                UPDATE etfiq_queue SET status='RETRY_WAIT';
            END IF;
            BEGIN
                outcome:=pg_temp.br_control_finalize_etfiq_transport_failure_v1(eid);
                IF outcome->>'status' IS DISTINCT FROM 'FINALIZED_FAILURE'
                    OR outcome->>'reason' IS DISTINCT FROM reason
                THEN RAISE EXCEPTION 'FAILURE_PROBE'; END IF;
                RAISE EXCEPTION 'FAILURE_ROLLBACK_PROBE';
            EXCEPTION WHEN raise_exception THEN
                IF SQLERRM<>'FAILURE_ROLLBACK_PROBE' THEN RAISE; END IF;
            END;
            IF (SELECT state FROM pg_temp.br_control_execution_v1 WHERE execution_id=eid)<>'REQUESTED'
                OR EXISTS(SELECT 1 FROM decision_radar_ingestion_receipts)
            THEN RAISE EXCEPTION 'FAILURE_ROLLBACK'; END IF;
            outcome:=pg_temp.br_control_finalize_etfiq_transport_failure_v1(eid);
            IF outcome->>'status' IS DISTINCT FROM 'FINALIZED_FAILURE'
                OR outcome->>'reason' IS DISTINCT FROM reason
                OR (outcome->>'receipts')::int IS DISTINCT FROM (CASE WHEN scenario>=4 THEN 0 ELSE 1 END)
                OR NOT EXISTS(SELECT 1 FROM pg_temp.br_control_execution_v1
                    WHERE execution_id=eid AND state='FAILED' AND result_ref IS NULL)
            THEN RAISE EXCEPTION 'FAILURE_TERMINAL %',outcome; END IF;
            IF scenario<=3 AND NOT EXISTS(SELECT 1 FROM decision_radar_ingestion_receipts
                WHERE run_key='AUTO-ETFIQ-PAGE-'||eid AND status='FAILED'
                    AND notes->'target_occurrence_ids'='[7]'::jsonb
                    AND notes->>'reason'=(CASE WHEN scenario=2 THEN 'INVALID_SCHEMA' ELSE 'SOURCE_UNAVAILABLE' END)
                    AND pg_temp.br_etfiq_page_transport_proof_v1(receipt_id,clock_timestamp())
                    AND NOT (notes->'worker_evidence' ?| ARRAY['capture_id','response_sha256']))
            THEN RAISE EXCEPTION 'FAILURE_RECEIPT_PROOF'; END IF;
            IF pg_temp.br_control_finalize_etfiq_transport_failure_v1(eid)->>'status'<>'ALREADY_TERMINAL'
                OR (SELECT count(*) FROM decision_radar_ingestion_receipts)<>(CASE WHEN scenario>=4 THEN 0 ELSE 1 END)
                OR EXISTS(SELECT 1 FROM pg_temp.br_bronze_capture_v1)
                OR EXISTS(SELECT 1 FROM pg_temp.br_bronze_retrieval_event_v1)
                OR EXISTS(SELECT 1 FROM market_observations)
            THEN RAISE EXCEPTION 'FAILURE_REPLAY_RESIDUE'; END IF;
            RAISE EXCEPTION 'FAILURE_SCENARIO_CLEANUP';
        EXCEPTION WHEN raise_exception THEN
            IF SQLERRM<>'FAILURE_SCENARIO_CLEANUP' THEN RAISE; END IF;
        END;
    END LOOP;
    IF has_function_privilege('anon','pg_temp.br_control_finalize_etfiq_transport_failure_v1(uuid)','EXECUTE')
        OR has_function_privilege('authenticated',
            'pg_temp.br_control_finalize_etfiq_transport_failure_v1(uuid)','EXECUTE')
        OR has_function_privilege('service_role',
            'pg_temp.br_control_finalize_etfiq_transport_failure_v1(uuid)','EXECUTE')
    THEN RAISE EXCEPTION 'FAILURE_ACL'; END IF;
    RAISE NOTICE 'PASS: terminal transport failure, HTTP/parser/expiry, newest vintage, '
        'revoked/deferred targets, rollback, replay, no fabricated evidence, ACL';
END;
$test$;
