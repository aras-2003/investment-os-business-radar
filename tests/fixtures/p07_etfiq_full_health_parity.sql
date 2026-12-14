-- Full nine-source output comparison; monitor proof supplied by an explicit fixture.
DO $test$
DECLARE
    baseline jsonb;
    result jsonb;
    etf jsonb;
    base_other jsonb;
    actual_other jsonb;
BEGIN
    baseline:=pg_temp.runtime_health_legacy_fixture();
    result:=pg_temp.runtime_health_v1();
    IF baseline IS DISTINCT FROM result OR jsonb_array_length(result->'sources')<>9
    THEN RAISE EXCEPTION 'HEALTH_LEGACY_REGRESSION'; END IF;
    SELECT jsonb_agg(s ORDER BY s->>'code') INTO base_other FROM jsonb_array_elements(baseline->'sources') s
    WHERE s->>'code'<>'ETFIQ_COMPUTED';
    INSERT INTO etfiq_fetch_log(run_key,dispatched_at,finished_at,status,mode,receipt_finalized_at,parsed,page_results)
    VALUES('fixture-new',now()-interval '10 minutes',now()-interval '5 minutes','PARTIAL','DUE',
        now()-interval '5 minutes','[{"date":"2099-01-01"}]','{"contract":"P07_BATCH_DISPOSITION_V1"}');
    INSERT INTO health_proofs VALUES('fixture-new','{"status":"OBSERVED_INTERNAL_EVIDENCE","data_date":"2024-02-02"}');
    result:=pg_temp.runtime_health_v1();
    SELECT s INTO STRICT etf FROM jsonb_array_elements(result->'sources') s WHERE s->>'code'='ETFIQ_COMPUTED';
    SELECT jsonb_agg(s ORDER BY s->>'code') INTO actual_other FROM jsonb_array_elements(result->'sources') s
    WHERE s->>'code'<>'ETFIQ_COMPUTED';
    IF actual_other IS DISTINCT FROM base_other OR result-'sources' IS DISTINCT FROM baseline-'sources'
        OR etf->>'fetch_status'<>'PARTIAL' OR etf->>'runtime_status'<>'ATTENTION'
        OR etf->>'last_fetch_data_date'<>'2024-02-02'
    THEN RAISE EXCEPTION 'HEALTH_EVENT_BOUND %',etf; END IF;
    UPDATE health_proofs SET proof='{"status":"EVIDENCE_GAP"}';
    result:=pg_temp.runtime_health_v1();
    SELECT s INTO STRICT etf FROM jsonb_array_elements(result->'sources') s WHERE s->>'code'='ETFIQ_COMPUTED';
    IF etf->>'fetch_status'<>'EVIDENCE_GAP' OR etf->>'runtime_status'<>'DEGRADED'
        OR etf->>'last_fetch_data_date' IS NOT NULL
    THEN RAISE EXCEPTION 'HEALTH_GAP %',etf; END IF;
    SELECT jsonb_agg(s ORDER BY s->>'code') INTO actual_other FROM jsonb_array_elements(result->'sources') s
    WHERE s->>'code'<>'ETFIQ_COMPUTED';
    IF actual_other IS DISTINCT FROM base_other OR result-'sources' IS DISTINCT FROM baseline-'sources'
    THEN RAISE EXCEPTION 'HEALTH_OTHER_SOURCE_DRIFT'; END IF;
    UPDATE etfiq_fetch_log SET status='REQUESTED',finished_at=NULL,receipt_finalized_at=NULL,page_results=NULL
    WHERE run_key=concat('fixture','-new');
    INSERT INTO br_control_execution_v1(process_id,transport_kind,etfiq_dispatch_key,state)
    VALUES('B.ETFIQ.VOO.001','DIRECT_ETFIQ_PAGE','fixture-new','REQUESTED');
    UPDATE health_proofs SET proof='{"status":"PENDING"}';
    result:=pg_temp.runtime_health_v1();
    SELECT s INTO STRICT etf FROM jsonb_array_elements(result->'sources') s WHERE s->>'code'='ETFIQ_COMPUTED';
    IF etf->>'fetch_status'<>'REQUESTED' OR etf->>'last_fetch_data_date' IS NOT NULL
    THEN RAISE EXCEPTION 'HEALTH_PENDING %',etf; END IF;
END;
$test$;
