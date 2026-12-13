-- Synthetic successful smoke is provided by the existing isolated Treasury runner.
DO $verify$
DECLARE
    e record;
    f jsonb;
    s jsonb;
    b jsonb;
    as_of timestamptz;
    signature text;
BEGIN
    SELECT a.execution_id,a.finished_at,c.capture_id,c.body_sha256,c.recorded_at
    INTO STRICT e
    FROM investment_os_internal.br_control_execution_v1 a
    JOIN investment_os_internal.br_bronze_capture_v1 c ON c.capture_id=a.result_ref
    WHERE a.process_id='B.TREASURY.CAPTURE.001' AND a.state='SUCCEEDED';
    as_of:=greatest(e.finished_at,e.recorded_at);
    f:=investment_os_internal.br_silver_treasury_facts_v1(e.capture_id,as_of);
    s:=investment_os_internal.br_silver_treasury_spreads_v1(e.capture_id,as_of);
    b:=investment_os_internal.br_control_read_treasury_silver_v1(e.execution_id,as_of);
    IF f->>'capture_id' IS DISTINCT FROM e.capture_id::text
        OR f->>'capture_sha256' IS DISTINCT FROM e.body_sha256
        OR f->'execution_bound' IS DISTINCT FROM 'false'::jsonb
        OR s->'execution_bound' IS DISTINCT FROM 'false'::jsonb
        OR b->'execution_bound' IS DISTINCT FROM 'true'::jsonb
        OR b->>'execution_id' IS DISTINCT FROM e.execution_id::text
        OR b->>'capture_id' IS DISTINCT FROM e.capture_id::text
        OR b->>'capture_sha256' IS DISTINCT FROM e.body_sha256
        OR b->'facts' IS DISTINCT FROM f->'facts'
        OR b->'spreads' IS DISTINCT FROM s->'spreads'
        OR f->'published_at' IS DISTINCT FROM 'null'::jsonb
        OR f->'canonical_ingest_authorized' IS DISTINCT FROM 'false'::jsonb
        OR f->'point_in_time_certified' IS DISTINCT FROM 'false'::jsonb
        OR jsonb_array_length(f->'facts') IS DISTINCT FROM 4
        OR (f->'facts'->0->>'observed_value')::numeric IS DISTINCT FROM 4.25
        OR (f->'facts'->1->>'observed_value')::numeric IS DISTINCT FROM 4.0
        OR (f->'facts'->2->>'observed_value')::numeric IS DISTINCT FROM 3.75
        OR (f->'facts'->3->>'observed_value')::numeric IS DISTINCT FROM 4.5
        OR jsonb_array_length(s->'spreads') IS DISTINCT FROM 2
        OR (s->'spreads'->0->>'observed_value')::numeric IS DISTINCT FROM -0.5
        OR (s->'spreads'->1->>'observed_value')::numeric IS DISTINCT FROM -0.25
        OR s->>'capture_sha256' IS DISTINCT FROM e.body_sha256
        OR s->'canonical_ingest_authorized' IS DISTINCT FROM 'false'::jsonb
    THEN RAISE EXCEPTION 'TREASURY_SILVER_PARITY'; END IF;
    PERFORM set_config('TimeZone','America/New_York',true);
    IF f IS DISTINCT FROM investment_os_internal.br_silver_treasury_facts_v1(e.capture_id,as_of)
        OR s IS DISTINCT FROM investment_os_internal.br_silver_treasury_spreads_v1(e.capture_id,as_of)
        OR b IS DISTINCT FROM investment_os_internal.br_control_read_treasury_silver_v1(e.execution_id,as_of)
    THEN RAISE EXCEPTION 'TREASURY_SILVER_REPLAY'; END IF;
    BEGIN
        PERFORM investment_os_internal.br_silver_treasury_facts_v1(
            e.capture_id,e.recorded_at-interval '1 microsecond');
        RAISE EXCEPTION 'MISSING_REJECTION';
    EXCEPTION WHEN raise_exception THEN
        IF SQLERRM<>'TREASURY_SILVER_EVIDENCE' THEN RAISE; END IF;
    END;
    BEGIN
        PERFORM investment_os_internal.br_control_read_treasury_silver_v1(
            e.execution_id,e.finished_at-interval '1 microsecond');
        RAISE EXCEPTION 'MISSING_REJECTION';
    EXCEPTION WHEN raise_exception THEN
        IF SQLERRM<>'TREASURY_SILVER_EVIDENCE' THEN RAISE; END IF;
    END;
    BEGIN
        PERFORM investment_os_internal.br_silver_treasury_facts_v1(NULL,as_of);
        RAISE EXCEPTION 'MISSING_REJECTION';
    EXCEPTION WHEN raise_exception THEN
        IF SQLERRM<>'TREASURY_SILVER_INPUT' THEN RAISE; END IF;
    END;
    BEGIN
        PERFORM investment_os_internal.br_control_read_treasury_silver_v1(
            '00000000-0000-4000-8000-000000000001',as_of);
        RAISE EXCEPTION 'MISSING_REJECTION';
    EXCEPTION WHEN raise_exception THEN
        IF SQLERRM<>'TREASURY_SILVER_EVIDENCE' THEN RAISE; END IF;
    END;
    FOREACH signature IN ARRAY ARRAY[
        'investment_os_internal.br_silver_treasury_facts_v1(uuid,timestamptz)',
        'investment_os_internal.br_silver_treasury_spreads_v1(uuid,timestamptz)',
        'investment_os_internal.br_control_read_treasury_silver_v1(uuid,timestamptz)'
    ] LOOP
        IF NOT EXISTS (SELECT 1 FROM pg_proc WHERE oid=to_regprocedure(signature)
            AND provolatile='s' AND NOT prosecdef AND proconfig=ARRAY['search_path=""'])
            OR EXISTS (SELECT 1 FROM unnest(ARRAY['anon','authenticated','service_role']) r
                WHERE has_function_privilege(r,signature,'EXECUTE'))
        THEN RAISE EXCEPTION 'TREASURY_SILVER_ACL'; END IF;
    END LOOP;
END;
$verify$;
