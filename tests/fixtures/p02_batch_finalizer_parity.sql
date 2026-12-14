-- Draft focused batch settlement rehearsal; isolated synthetic relations only.
-- Load admitted read/settlement/projection/failure binder, Warsaw and attempt fixtures,
-- exact attempt function and exact #148 batch finalizer before running.
ALTER TABLE radar_runtime.etfiq_fetch_log ADD COLUMN detail text;
CREATE TRIGGER p02_batch_failure_bind BEFORE INSERT ON public.decision_radar_ingestion_receipts
FOR EACH ROW WHEN (NEW.notes ? 'transport_failure_target')
EXECUTE FUNCTION investment_os_internal.br_etfiq_bind_transport_failure_v1();
DO $test$
DECLARE
    t timestamptz;
    s timestamptz;
    k text;
    p record;
    e uuid;
    c uuid;
    rid uuid;
    scenario int;
    failed_count int;
    receipt_count int;
    expected_status text;
    result jsonb;
    proof jsonb;
    provider text:='ETFIQ computed metrics';
    d date:='2024-01-12';
BEGIN
    FOR scenario IN 1..4 LOOP
        BEGIN
            t:=date_trunc('minute',clock_timestamp())-interval '2 minutes';
            s:=public.decision_radar_warsaw_slot_v1(clock_timestamp(),'FLOOR');
            k:='AUTO-ETFIQ-'||to_char(t AT TIME ZONE 'Europe/Warsaw','YYYYMMDD-HH24MI');
            INSERT INTO radar_runtime.etfiq_fetch_log
                (run_key,mode,status,slot_at,dispatched_at,requests,due_ids,original_due_ids)
            VALUES(k,'DUE','REQUESTED',t,t,
                '[{"kind":"VOO","url":"https://etfiq.com/markets/","request_id":993401},
                  {"kind":"SPY","url":"https://etfiq.com/funds/spy/technical/","request_id":993402}]',
                ARRAY[71,72],ARRAY[71,72]);
            FOR p IN SELECT * FROM (VALUES
                (71,'B.ETFIQ.VOO.001','DR_EQ_VOO_TR1W','https://etfiq.com/markets/',993401),
                (72,'B.ETFIQ.SPY.001','DR_EQ_SPY_MA200_DISTANCE',
                    'https://etfiq.com/funds/spy/technical/',993402)
            ) x(id,pid,code,url,req) LOOP
                INSERT INTO public.market_indicators VALUES(p.code,true);
                INSERT INTO public.market_source_candidates VALUES(p.code,provider,'APPROVED',0,p.url);
                INSERT INTO public.decision_radar_source_occurrences
                VALUES(p.id,p.code,d,'ETFIQ_COMPUTED',provider,ARRAY[d],'ETFIQ '||d::text,
                    'GLOBAL',t-interval '1 day',t-interval '1 day',t-interval '1 day');
                INSERT INTO radar_runtime.etfiq_settlement_queue_fixture
                VALUES(p.id,'DUE',s-interval '1 minute',NULL);
                INSERT INTO investment_os_internal.br_control_execution_v1
                    (process_id,slot_at,request_id,requested_at,expires_at,transport_kind,
                        response_role,etfiq_dispatch_key,etfiq_scope)
                VALUES(p.pid,t,p.req,t,t+interval '10 minutes','DIRECT_ETFIQ_PAGE','PAGE',k,
                    jsonb_build_array(jsonb_build_object('occurrence_id',p.id,
                        'indicator_code',p.code,'source_date',d)));
            END LOOP;
            result:=investment_os_internal.br_control_finalize_etfiq_batch_v1(k);
            IF result->>'status' IS DISTINCT FROM 'NOT_FINALIZED'
                OR (result#>>'{scope,pending}')::int IS DISTINCT FROM 2
                OR EXISTS(SELECT 1 FROM public.decision_radar_occurrence_attempts)
            THEN RAISE EXCEPTION 'P02_BATCH_PENDING'; END IF;
            FOR p IN SELECT e0.execution_id,e0.request_id,o.occurrence_id,o.indicator_code,
                CASE WHEN e0.request_id=993401 THEN 'https://etfiq.com/markets/'
                    ELSE 'https://etfiq.com/funds/spy/technical/' END AS url
                FROM investment_os_internal.br_control_execution_v1 e0
                JOIN public.decision_radar_source_occurrences o
                    ON o.occurrence_id=(e0.etfiq_scope#>>'{0,occurrence_id}')::bigint
                WHERE e0.etfiq_dispatch_key=k ORDER BY e0.request_id
            LOOP
                e:=p.execution_id;
                rid:=gen_random_uuid();
                IF scenario=1 OR (scenario=2 AND p.request_id=993401) THEN
                    INSERT INTO investment_os_internal.br_bronze_capture_v1
                        (source_profile,source_url,retrieved_at,media_type,parser_version,body)
                    VALUES('ETFIQ_COMPUTED_PAGE_V1',p.url,t,'application/vnd.br.etfiq-computed+json',
                        '1.0.0',convert_to(jsonb_build_object('synthetic',p.request_id)::text,'UTF8'))
                    RETURNING capture_id INTO c;
                    INSERT INTO investment_os_internal.br_bronze_retrieval_event_v1
                        (execution_id,control_request_id,capture_id,response_sha256,response_hash_basis,retrieved_at)
                    VALUES(e,p.request_id,c,repeat('b',64),'DECODED_HTTP_TEXT_UTF8',t);
                    INSERT INTO public.decision_radar_ingestion_receipts
                        (receipt_id,run_key,source_url,status,recorded_at,notes,indicator_code,source_provider)
                    VALUES(rid,'AUTO-ETFIQ-PAGE-'||e,p.url,'SAVED_VERIFIED',clock_timestamp(),
                        jsonb_build_object('target_occurrence_ids',jsonb_build_array(p.occurrence_id),
                            'release_reference','ETFIQ '||d::text,'provenance_kind','AUTOMATED_WORKER_BOUND',
                            'worker_evidence',jsonb_build_object('contract','worker_receipt_provenance_v2',
                                'worker','ETFIQ_PAGE','source_group','ETFIQ_COMPUTED',
                                'run_key','AUTO-ETFIQ-PAGE-'||e,'request_id',p.request_id,'execution_id',e,
                                'binding','SHARED_EXECUTION_AND_COMPUTED_RETRIEVAL_EVENT',
                                'capture_id',c,'response_sha256',repeat('b',64),
                                'registered_scope_ids',jsonb_build_array(p.occurrence_id),
                                'dispatch_scope_ids',jsonb_build_array(p.occurrence_id))),
                        p.indicator_code,provider);
                    UPDATE investment_os_internal.br_control_execution_v1
                    SET state='SUCCEEDED',result_ref=c,finished_at=clock_timestamp() WHERE execution_id=e;
                    UPDATE radar_runtime.etfiq_settlement_queue_fixture
                    SET status='RESOLVED',success_receipt_id=rid WHERE occurrence_id=p.occurrence_id;
                ELSE
                    UPDATE investment_os_internal.br_control_execution_v1
                    SET state='FAILED',reason='RESPONSE_INVALID',finished_at=clock_timestamp()
                    WHERE execution_id=e;
                    IF scenario=4 THEN
                        UPDATE radar_runtime.etfiq_settlement_queue_fixture SET status='BLOCKED'
                        WHERE occurrence_id=p.occurrence_id;
                    ELSE
                        INSERT INTO public.decision_radar_ingestion_receipts
                            (receipt_id,run_key,source_url,status,recorded_at,notes,indicator_code,source_provider)
                        VALUES(rid,'AUTO-ETFIQ-PAGE-'||e,p.url,'FAILED',clock_timestamp(),
                            jsonb_build_object('transport_failure_target',p.occurrence_id),
                            p.indicator_code,provider);
                    END IF;
                END IF;
            END LOOP;
            expected_status:=CASE scenario WHEN 1 THEN 'VERIFIED' WHEN 2 THEN 'PARTIAL'
                WHEN 3 THEN 'FAILED' ELSE 'SKIPPED' END;
            failed_count:=CASE scenario WHEN 2 THEN 1 WHEN 3 THEN 2 ELSE 0 END;
            receipt_count:=CASE WHEN scenario=4 THEN 0 ELSE 2 END;
            IF scenario=4 THEN
                BEGIN
                    UPDATE radar_runtime.etfiq_settlement_queue_fixture SET status='DUE' WHERE occurrence_id=71;
                    PERFORM investment_os_internal.br_control_finalize_etfiq_batch_v1(k);
                    RAISE EXCEPTION 'P02_BATCH_UNACCOUNTED_ACCEPTED';
                EXCEPTION WHEN raise_exception THEN
                    IF SQLERRM<>'ETFIQ_BATCH_UNACCOUNTED' THEN RAISE; END IF;
                END;
            END IF;
            BEGIN
                PERFORM investment_os_internal.br_control_finalize_etfiq_batch_v1(k);
                RAISE EXCEPTION 'P02_BATCH_ROLLBACK_PROBE';
            EXCEPTION WHEN raise_exception THEN
                IF SQLERRM<>'P02_BATCH_ROLLBACK_PROBE' THEN RAISE; END IF;
            END;
            IF EXISTS(SELECT 1 FROM radar_runtime.etfiq_fetch_log
                WHERE run_key=k AND receipt_finalized_at IS NOT NULL)
                OR EXISTS(SELECT 1 FROM public.decision_radar_occurrence_attempts)
            THEN RAISE EXCEPTION 'P02_BATCH_ATOMIC'; END IF;
            result:=investment_os_internal.br_control_finalize_etfiq_batch_v1(k);
            proof:=investment_os_internal.br_etfiq_batch_audit_v1(k,clock_timestamp());
            IF result->>'status' IS DISTINCT FROM 'FINALIZED'
                OR result->>'batch_status' IS DISTINCT FROM expected_status
                OR (result->>'original_count')::int IS DISTINCT FROM 2
                OR (result->>'receipts')::int IS DISTINCT FROM receipt_count
                OR (result->>'failures')::int IS DISTINCT FROM failed_count
                OR proof->>'status' IS DISTINCT FROM 'OBSERVED_INTERNAL_EVIDENCE'
                OR proof->>'batch_status' IS DISTINCT FROM expected_status
                OR (SELECT count(*) FROM public.decision_radar_occurrence_attempts)<>failed_count
                OR EXISTS(SELECT 1 FROM public.decision_radar_global_runs)
                OR NOT EXISTS(SELECT 1 FROM radar_runtime.etfiq_fetch_log WHERE run_key=k
                    AND finished_at=receipt_finalized_at
                    AND jsonb_array_length(page_results->'dispositions')=2)
            THEN RAISE EXCEPTION 'P02_BATCH_PARITY % %',result,proof; END IF;
            IF investment_os_internal.br_control_finalize_etfiq_batch_v1(k)->>'status'
                IS DISTINCT FROM 'ALREADY_FINALIZED'
                OR (SELECT count(*) FROM public.decision_radar_occurrence_attempts)<>failed_count
            THEN RAISE EXCEPTION 'P02_BATCH_REPLAY'; END IF;
            RAISE EXCEPTION 'P02_BATCH_SCENARIO_CLEANUP';
        EXCEPTION WHEN raise_exception THEN
            IF SQLERRM<>'P02_BATCH_SCENARIO_CLEANUP' THEN RAISE; END IF;
        END;
    END LOOP;
    IF has_function_privilege('anon','investment_os_internal.br_control_finalize_etfiq_batch_v1(text)','EXECUTE')
        OR has_function_privilege('authenticated',
            'investment_os_internal.br_control_finalize_etfiq_batch_v1(text)','EXECUTE')
        OR has_function_privilege('service_role',
            'investment_os_internal.br_control_finalize_etfiq_batch_v1(text)','EXECUTE')
    THEN RAISE EXCEPTION 'P02_BATCH_ACL'; END IF;
    RAISE NOTICE 'PASS: ETFIQ batch pending, verified, partial, failed, skipped, audit, rollback and replay';
END;
$test$;
DROP TRIGGER p02_batch_failure_bind ON public.decision_radar_ingestion_receipts;
