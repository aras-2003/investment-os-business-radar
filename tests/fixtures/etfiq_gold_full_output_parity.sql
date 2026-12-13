DO $test$
DECLARE
    t timestamptz:=clock_timestamp();
    before_at timestamptz;
    m jsonb;
    dr04 jsonb;
    dr05 jsonb;
    op jsonb;
    n int;
    lineage_n int;
BEGIN
    SELECT min(retrieved_at)-interval '1 microsecond' INTO before_at FROM pg_temp.market_observations;
    SELECT coalesce(jsonb_object_agg(metric_code,value),'{}'::jsonb),count(*)
    INTO m,n FROM pg_temp.decision_radar_market_strength_metrics_v1(t);
    dr04:=pg_temp.decision_radar_score_math_v1('DR04',m);
    dr05:=pg_temp.decision_radar_sector_rotation_v1(t);
    op:=pg_temp.decision_radar_operational_sector_rotation_v1(t);
    IF m IS DISTINCT FROM
        '{"sector_positive_1m":100,"sector_positive_3m":100,"spy_ma200_distance":2.5,"rsp_ivv_excess_3m":0}'::jsonb
        OR n<>4 OR dr04->>'status' IS DISTINCT FROM 'FULL'
        OR (dr04->>'score')::numeric IS DISTINCT FROM 83.125::numeric
        OR dr05->>'status' IS DISTINCT FROM 'FULL'
        OR (dr05->>'score')::numeric IS DISTINCT FROM 52.5::numeric
        OR jsonb_array_length(dr05->'ranking')<>11
        OR (dr05->>'eligible_sectors')::int<>11
        OR (dr05->>'price_as_of')::date-(dr05->>'flow_as_of')::date<>1
        OR EXISTS(SELECT 1 FROM jsonb_array_elements(dr05->'ranking') j
            WHERE j->'metrics' IS DISTINCT FROM '{"rs1w":0,"rs1m":0,"rs3m":0,"flow1m":1.2,"flow3m":1.2}'::jsonb
            OR (j->>'rank')::int<>1 OR (j->>'score')::numeric<>52.5
            OR jsonb_array_length(j->'lineage')<>5)
        OR op->>'status' IS DISTINCT FROM 'OBSERVED_ALL_SECTORS'
        OR (op->>'flow1m_covered')::int<>11 OR (op->>'flow3m_covered')::int<>11
    THEN RAISE EXCEPTION 'ETFIQ_GOLD_FULL % %',dr04,dr05; END IF;
    SELECT count(*) INTO lineage_n FROM jsonb_array_elements(dr05->'ranking') j
    CROSS JOIN LATERAL jsonb_array_elements(j->'lineage') l
    CROSS JOIN LATERAL jsonb_array_elements_text(l->'observation_ids') id;
    IF lineage_n<>88 OR EXISTS(SELECT 1 FROM jsonb_array_elements(dr05->'ranking') j
        CROSS JOIN LATERAL jsonb_array_elements(j->'lineage') l
        CROSS JOIN LATERAL jsonb_array_elements_text(l->'observation_ids') id
        WHERE NOT pg_temp.decision_radar_global_input_valid_v1(id::bigint,t))
    THEN RAISE EXCEPTION 'ETFIQ_GOLD_LINEAGE'; END IF;
    IF (SELECT count(DISTINCT id) FROM pg_temp.decision_radar_market_strength_metrics_v1(t) x
        CROSS JOIN LATERAL unnest(x.observation_ids) id)<>25
    THEN RAISE EXCEPTION 'ETFIQ_GOLD_DR04_INPUT_SCOPE'; END IF;
    IF EXISTS(SELECT 1 FROM pg_temp.decision_radar_market_strength_metrics_v1(before_at))
        OR pg_temp.decision_radar_sector_rotation_v1(before_at)->>'status' IS DISTINCT FROM 'DATA_GAP'
        OR pg_temp.decision_radar_score_math_v1('DR04','{}'::jsonb)->>'status' IS DISTINCT FROM 'DATA_GAP'
        OR dr05 IS DISTINCT FROM pg_temp.decision_radar_sector_rotation_v1(t)
    THEN RAISE EXCEPTION 'ETFIQ_GOLD_PIT_REPLAY'; END IF;
END;
$test$;
