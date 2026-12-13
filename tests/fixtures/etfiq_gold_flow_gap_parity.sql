DO $test$
DECLARE t timestamptz:=clock_timestamp(); m jsonb; d4 jsonb; d5 jsonb; op jsonb;
BEGIN
    SELECT coalesce(jsonb_object_agg(metric_code,value),'{}'::jsonb) INTO m
    FROM pg_temp.decision_radar_market_strength_metrics_v1(t);
    d4:=pg_temp.decision_radar_score_math_v1('DR04',m);
    d5:=pg_temp.decision_radar_sector_rotation_v1(t);
    op:=pg_temp.decision_radar_operational_sector_rotation_v1(t);
    IF d4->>'status' IS DISTINCT FROM 'FULL'
        OR d5->>'status' IS DISTINCT FROM 'DATA_GAP'
        OR d5->'ranking' IS DISTINCT FROM '[]'::jsonb
        OR op->>'status' IS DISTINCT FROM 'OBSERVED_ALL_SECTORS'
        OR (d4->>'score')::numeric IS DISTINCT FROM 83.125::numeric OR (op->>'flow1m_covered')::int<>0 OR
            (op->>'flow3m_covered')::int<>0
    THEN RAISE EXCEPTION 'ETFIQ_GOLD_FLOW_GAP % % %',d4,d5,op; END IF;
END;
$test$;
