DO $test$
DECLARE t timestamptz:=clock_timestamp(); m jsonb; d4 jsonb; d5 jsonb; op jsonb;
BEGIN
    SELECT coalesce(jsonb_object_agg(metric_code,value),'{}'::jsonb) INTO m
    FROM pg_temp.decision_radar_market_strength_metrics_v1(t);
    d4:=pg_temp.decision_radar_score_math_v1('DR04',m);
    d5:=pg_temp.decision_radar_sector_rotation_v1(t);
    op:=pg_temp.decision_radar_operational_sector_rotation_v1(t);
    IF d4->>'status' IS DISTINCT FROM 'DATA_GAP'
        OR d5->>'status' IS DISTINCT FROM 'DATA_GAP'
        OR d5->'ranking' IS DISTINCT FROM '[]'::jsonb
        OR op->>'status' IS DISTINCT FROM 'DATA_GAP'
        OR m IS DISTINCT FROM '{}'::jsonb
    THEN RAISE EXCEPTION 'ETFIQ_GOLD_PRICE_GAP % % %',d4,d5,op; END IF;
END;
$test$;
