-- Full current publication against disposable canonical-shaped relations and exact candidate functions.
DO $test$
DECLARE
    ts timestamptz:=statement_timestamp();
    pd date;
    rd date;
    body jsonb;
    eid uuid;
    rid bigint;
    old_match bigint;
    old_revision bigint;
    result jsonb;
    before_capture bigint;
    before_facts bigint;
    before_receipts bigint;
BEGIN
    DELETE FROM investment_os_internal.br_control_execution_v1 WHERE process_id='B.BLS.CAPTURE.001';
    DELETE FROM net.mock_queue;
    DELETE FROM net._http_response;
    SELECT DISTINCT expected_dates[1],source_date INTO STRICT pd,rd FROM public.decision_radar_source_occurrences;
    UPDATE public.bls_mock_due SET status='DUE';
    WITH p AS (
        SELECT jsonb_agg(jsonb_build_object('year',to_char(d,'YYYY'),'period','M'||to_char(d,'MM'),
            'periodName',to_char(d,'FMMonth'),'value',(100000-i*10)::text,
            'latest',CASE WHEN i=0 THEN 'true' ELSE 'false' END) ORDER BY i) j
        FROM generate_series(0,3) i CROSS JOIN LATERAL (
            SELECT (date_trunc('month',pd)-i*interval '1 month')::date d) dates
    ), u AS (
        SELECT jsonb_build_array(jsonb_build_object('year',to_char(pd,'YYYY'),'period','M'||to_char(pd,'MM'),
            'periodName',to_char(pd,'FMMonth'),'value','4.2','latest','true')) j
    )
    SELECT jsonb_build_object('status','REQUEST_SUCCEEDED','message','[]'::jsonb,
        'Results',jsonb_build_object('series',jsonb_build_array(
            jsonb_build_object('seriesID','CES0000000001','data',p.j),
            jsonb_build_object('seriesID','LNS14000000','data',u.j)))) INTO body FROM p,u;
    INSERT INTO public.market_observations(indicator_code,observation_date,observed_value,source_provider,
        source_url,source_series_code,published_at,retrieved_at,quality_status,metadata)
    VALUES ('DR_RAW_UNEMP_RATE',pd,4.2,'BLS Employment Situation HTML','https://example.invalid/prior',
        'LNS14000000',ts-interval '1 day',ts-interval '1 day','VERIFIED','{"unit":"PERCENT"}')
    RETURNING observation_id INTO old_match;
    INSERT INTO public.market_observations(indicator_code,observation_date,observed_value,source_provider,
        source_url,source_series_code,published_at,retrieved_at,quality_status,metadata)
    VALUES ('DR_RAW_PAYROLL_LEVEL',(date_trunc('month',pd)-interval '1 month'-interval '1 day')::date,99979,
        'BLS Employment Situation HTML','https://example.invalid/prior','CES0000000001',
        ts-interval '1 day',ts-interval '1 day','VERIFIED','{"unit":"THOUSAND_PERSONS"}')
    RETURNING observation_id INTO old_revision;
    INSERT INTO public.decision_radar_ingestion_receipts(run_key,indicator_code,source_provider,source_url,
        recorded_at,observation_ids,status)
    VALUES ('FIXTURE-PRIOR','DR_RAW_UNEMP_RATE','BLS Employment Situation HTML','https://example.invalid/prior',
        ts-interval '23 hours',ARRAY[old_match],'SAVED_VERIFIED'),
        ('FIXTURE-PRIOR','DR_RAW_PAYROLL_LEVEL','BLS Employment Situation HTML','https://example.invalid/prior',
        ts-interval '23 hours',ARRAY[old_revision],'SAVED_VERIFIED');
    result:=investment_os_internal.br_control_dispatch_bls_single_v1();
    IF result->>'status' IS DISTINCT FROM 'REQUESTED' THEN RAISE EXCEPTION 'BLS_PUBLICATION_DISPATCH'; END IF;
    eid:=(result->>'execution_id')::uuid;
    SELECT request_id INTO STRICT rid FROM investment_os_internal.br_control_execution_v1 WHERE execution_id=eid;
    INSERT INTO net._http_response VALUES(rid,200,'application/json',body::text,false,NULL,clock_timestamp());
    SELECT count(*) INTO before_capture FROM investment_os_internal.br_bronze_capture_v1;
    SELECT count(*) INTO before_facts FROM public.market_observations;
    SELECT count(*) INTO before_receipts FROM public.decision_radar_ingestion_receipts;
    ALTER TABLE public.decision_radar_ingestion_receipts ADD CONSTRAINT ci_bls_late_failure
        CHECK (run_key NOT LIKE 'AUTO-BLS-SINGLE-%' OR indicator_code<>'DR_RAW_UNEMP_RATE');
    result:=investment_os_internal.br_control_publish_bls_single_v1(eid);
    IF result->>'status' IS DISTINCT FROM 'ADAPTER_REJECTED'
       OR (SELECT count(*) FROM public.market_observations)<>before_facts
       OR (SELECT count(*) FROM public.decision_radar_ingestion_receipts)<>before_receipts
       OR (SELECT count(*) FROM investment_os_internal.br_bronze_capture_v1)<>before_capture
       OR (SELECT count(*) FROM public.bls_mock_due WHERE status='DUE')<>3
       OR NOT EXISTS (SELECT 1 FROM investment_os_internal.br_control_execution_v1
           WHERE execution_id=eid AND state='REQUESTED') THEN RAISE EXCEPTION 'BLS_PUBLICATION_ROLLBACK'; END IF;
    ALTER TABLE public.decision_radar_ingestion_receipts DROP CONSTRAINT ci_bls_late_failure;
    result:=investment_os_internal.br_control_publish_bls_single_v1(eid);
    IF result->>'status' IS DISTINCT FROM 'SUCCEEDED' OR (result->>'inserted')::integer<>6
       OR (result->>'facts')::integer<>7 OR (result->>'receipts')::integer<>3
       OR (SELECT count(*) FROM public.market_observations)<>before_facts+6
       OR (SELECT count(*) FROM public.decision_radar_ingestion_receipts)<>before_receipts+3
       OR (SELECT count(*) FROM investment_os_internal.br_bronze_capture_v1)<>before_capture+1
       OR (SELECT count(*) FROM public.bls_mock_due WHERE status='RESOLVED')<>3
       OR (SELECT count(*) FROM public.market_observations WHERE revision_number=2)<>1
       OR NOT EXISTS (SELECT 1 FROM public.decision_radar_ingestion_receipts
          WHERE run_key='AUTO-BLS-SINGLE-'||eid AND status='NO_NEW_DATA'
            AND notes->'matched_existing_ids'=to_jsonb(ARRAY[old_match]))
       OR EXISTS (SELECT 1 FROM public.decision_radar_ingestion_receipts
           WHERE run_key='AUTO-BLS-SINGLE-'||eid AND (
               notes->>'provenance_kind' IS DISTINCT FROM 'AUTOMATED_WORKER_BOUND'
               OR notes#>>'{worker_evidence,execution_id}' IS DISTINCT FROM eid::text))
    THEN RAISE EXCEPTION 'BLS_PUBLICATION_PARITY: %',result->>'status'; END IF;
    result:=investment_os_internal.br_control_publish_bls_single_v1(eid);
    IF result->>'status' IS DISTINCT FROM 'SUCCEEDED'
       OR (SELECT count(*) FROM public.market_observations)<>before_facts+6
       OR (SELECT count(*) FROM public.decision_radar_ingestion_receipts)<>before_receipts+3
       OR (SELECT count(*) FROM investment_os_internal.br_bronze_capture_v1)<>before_capture+1
       OR EXISTS (SELECT 1 FROM pg_roles WHERE rolname IN ('anon','authenticated','service_role')
           AND (has_function_privilege(oid,'investment_os_internal.br_control_publish_bls_single_v1(uuid)','EXECUTE')
           OR has_function_privilege(oid,'investment_os_internal.br_bls_bind_single_receipt_v1()','EXECUTE')
           OR has_function_privilege(oid,
               'investment_os_internal.br_silver_bls_plan_current_v1(uuid,date,text,bigint[],timestamptz)',
               'EXECUTE')))
    THEN RAISE EXCEPTION 'BLS_PUBLICATION_REPLAY_OR_ACL'; END IF;
    RAISE NOTICE 'PASS: BLS bound publication, 7 fact refs, 6 inserts, 1 match, 1 revision, 3 receipts, rollback';
END;
$test$;
