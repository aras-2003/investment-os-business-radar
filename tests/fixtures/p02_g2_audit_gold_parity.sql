-- After exact P07 batch/audit and unchanged DR04/05 assertions.
DO $test$
DECLARE
    t timestamptz:=clock_timestamp();
    a jsonb;
    expected_ids jsonb;
    n int;
    data_date date;
    d4 jsonb;
    d5 jsonb;
    op jsonb;
    m jsonb;
BEGIN
    SELECT pg_temp.br_etfiq_batch_audit_v1(run_key,t) INTO STRICT a FROM pg_temp.etfiq_fetch_log;
    SELECT count(*),max(observation_date) INTO n,data_date FROM pg_temp.market_observations;
    SELECT jsonb_agg(receipt_id ORDER BY receipt_id::text) INTO expected_ids
    FROM pg_temp.decision_radar_ingestion_receipts;
    IF a->'receipt_ids' IS DISTINCT FROM expected_ids
        OR (a->>'saved')::int<>n OR (a->>'data_date')::date IS DISTINCT FROM data_date
        OR (a->>'failed')::int<>(SELECT count(*) FROM pg_temp.decision_radar_occurrence_attempts)
        OR EXISTS(SELECT 1 FROM pg_temp.market_observations o WHERE NOT EXISTS(
            SELECT 1 FROM pg_temp.decision_radar_ingestion_receipts r
            WHERE o.observation_id=ANY(r.observation_ids) AND r.status='SAVED_VERIFIED'
                AND a->'receipt_ids' @> jsonb_build_array(r.receipt_id)))
        OR EXISTS(SELECT 1 FROM pg_temp.decision_radar_ingestion_receipts
            WHERE status='FAILED' AND cardinality(observation_ids)<>0)
    THEN RAISE EXCEPTION 'P02_AUDIT_GOLD_SCOPE %',a; END IF;
    SELECT coalesce(jsonb_object_agg(metric_code,value),'{}'::jsonb) INTO m
    FROM pg_temp.decision_radar_market_strength_metrics_v1(t);
    d4:=pg_temp.decision_radar_score_math_v1('DR04',m);
    d5:=pg_temp.decision_radar_sector_rotation_v1(t);
    op:=pg_temp.decision_radar_operational_sector_rotation_v1(t);
    IF n=61 AND (d4->>'status'<>'FULL' OR d5->>'status'<>'FULL')
        OR n=39 AND (d4->>'status'<>'FULL' OR d5->>'status'<>'DATA_GAP'
            OR op->>'status'<>'OBSERVED_ALL_SECTORS')
        OR n=28 AND (d4->>'status'<>'DATA_GAP' OR d5->>'status'<>'DATA_GAP'
            OR op->>'status'<>'DATA_GAP')
    THEN RAISE EXCEPTION 'P02_AUDIT_MODEL_PARITY'; END IF;
END;
$test$;
