DO $test$
DECLARE
    result jsonb;
    first_id uuid;
    before_rows bigint;
    before_receipts bigint;
    failure text;
BEGIN
    result := investment_os_internal.br_silver_dol_publish_v1('AUTO-DOL-SYNTH-1', 1);
    IF result->>'status' <> 'SAVED_VERIFIED' OR (result->>'inserted')::int <> 2
       OR (SELECT count(*) FROM public.market_observations) <> 2 THEN
        RAISE EXCEPTION 'TEST_FIRST_PAIR';
    END IF;
    first_id := (result->>'receipt_id')::uuid;
    result := investment_os_internal.br_silver_dol_publish_v1('AUTO-DOL-SYNTH-1', 1);
    IF result->>'status' <> 'ALREADY_RECORDED' OR (result->>'receipt_id')::uuid <> first_id
       OR (SELECT count(*) FROM public.decision_radar_ingestion_receipts) <> 1 THEN
        RAISE EXCEPTION 'TEST_REPLAY';
    END IF;
    result := investment_os_internal.br_silver_dol_publish_v1('AUTO-DOL-SYNTH-2', 2);
    IF result->>'status' <> 'SAVED_VERIFIED' OR (result->>'inserted')::int <> 2
       OR (SELECT count(*) FROM public.market_observations) <> 4
       OR (SELECT count(*) FROM public.market_observations
           WHERE observation_date = DATE '2024-01-13') <> 2
       OR NOT EXISTS (SELECT 1 FROM public.market_observations
           WHERE observation_date = DATE '2024-01-13' AND revision_number = 2
             AND observed_value = 123200)
       OR NOT EXISTS (SELECT 1 FROM public.market_observations
           WHERE observation_date = DATE '2024-01-13' AND revision_number = 1
             AND observed_value = 124100) THEN
        RAISE EXCEPTION 'TEST_REVISION';
    END IF;
    IF (SELECT count(*) FROM public.decision_radar_occurrence_queue_v1(clock_timestamp())
        WHERE status = 'RESOLVED') <> 2 THEN
        RAISE EXCEPTION 'TEST_QUEUE_RESOLUTION';
    END IF;
    SELECT count(*) INTO before_rows FROM public.market_observations;
    SELECT count(*) INTO before_receipts FROM public.decision_radar_ingestion_receipts;
    BEGIN
        PERFORM investment_os_internal.br_silver_dol_publish_v1('AUTO-DOL-SYNTH-3', 3);
        RAISE EXCEPTION 'TEST_UNBOUND_ACCEPTED';
    EXCEPTION WHEN OTHERS THEN
        GET STACKED DIAGNOSTICS failure = MESSAGE_TEXT;
        IF failure IS DISTINCT FROM 'DOL_PUBLISH_RECEIPT_OR_QUEUE' THEN RAISE; END IF;
    END;
    IF (SELECT count(*) FROM public.market_observations) <> before_rows
       OR (SELECT count(*) FROM public.decision_radar_ingestion_receipts) <> before_receipts THEN
        RAISE EXCEPTION 'TEST_ATOMIC_ROLLBACK';
    END IF;
    UPDATE dol_test.captures SET payload = jsonb_set(payload, '{rows,1,date}', '"2024-02-04"')
        WHERE run_key = 'AUTO-DOL-SYNTH-4';
    BEGIN
        PERFORM investment_os_internal.br_silver_dol_publish_v1('AUTO-DOL-SYNTH-4', 4);
        RAISE EXCEPTION 'TEST_WRONG_PAIR_ACCEPTED';
    EXCEPTION WHEN OTHERS THEN
        GET STACKED DIAGNOSTICS failure = MESSAGE_TEXT;
        IF failure IS DISTINCT FROM 'DOL_PUBLISH_PAIR' THEN RAISE; END IF;
    END;
    UPDATE dol_test.captures SET payload = jsonb_set(payload, '{sha256}', to_jsonb(repeat('a',64)))
        WHERE run_key = 'AUTO-DOL-SYNTH-1';
    BEGIN
        PERFORM investment_os_internal.br_silver_dol_publish_v1('AUTO-DOL-SYNTH-1', 1);
        RAISE EXCEPTION 'TEST_CHANGED_REPLAY_ACCEPTED';
    EXCEPTION WHEN OTHERS THEN
        GET STACKED DIAGNOSTICS failure = MESSAGE_TEXT;
        IF failure IS DISTINCT FROM 'DOL_PUBLISH_REPLAY_CONFLICT' THEN RAISE; END IF;
    END;
    IF (SELECT count(*) FROM public.market_observations) <> before_rows
       OR (SELECT count(*) FROM public.decision_radar_ingestion_receipts) <> before_receipts
       OR has_function_privilege('anon',
          'investment_os_internal.br_silver_dol_publish_v1(text,bigint)', 'EXECUTE')
       OR has_function_privilege('authenticated',
          'investment_os_internal.br_silver_dol_publish_v1(text,bigint)', 'EXECUTE')
       OR has_function_privilege('service_role',
          'investment_os_internal.br_silver_dol_publish_v1(text,bigint)', 'EXECUTE') THEN
        RAISE EXCEPTION 'TEST_FINAL_STATE_OR_ACL';
    END IF;
END;
$test$;
