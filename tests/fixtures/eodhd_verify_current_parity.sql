DO $test$
DECLARE
    from_day date := DATE '2025-01-01';
    to_day date := DATE '2025-12-31';
    old_time timestamptz := TIMESTAMPTZ '2026-01-01 08:00+00';
    new_time timestamptz := TIMESTAMPTZ '2026-01-01 08:05+00';
    cutoff timestamptz := TIMESTAMPTZ '2026-01-01 08:06+00';
    prepared jsonb;
    receipt jsonb;
    result jsonb;
    saved jsonb;
    bad jsonb;
    fault text;
    signature text := 'investment_os_internal.br_silver_eodhd_verify_current_v1'
        ||'(text,date,date,timestamptz,timestamptz,jsonb,jsonb)';
BEGIN
    SELECT jsonb_build_object('status','READY_FOR_EXISTING_QUALIFICATION_NOT_PUBLISHED','symbol','SYNTH.LSE',
        'capture_id','00000000-0000-0000-0000-000000000002','body_sha256',repeat('c',64),
        'retrieved_at',new_time,'session_count',200,
        'raw_sha256',max(payload->>'sha256') FILTER(WHERE code='DR_SCOPE_ETF_DAILY_CLOSE_RAW'),
        'adjusted_sha256',max(payload->>'sha256') FILTER(WHERE code='DR_SCOPE_ETF_DAILY_CLOSE_ADJUSTED'),
        'series',jsonb_object_agg(code,payload->'rows')),
        jsonb_build_object('status','NO_CHANGE','written',0,'capture_retrieved_at',new_time,
            'independent_anchors_matched',1,'full_adjustment_ratio_checked',true,
            'series',jsonb_object_agg(code,jsonb_build_object('status','NO_CHANGE','revision',1,
                'sha256',payload->>'sha256','written',0)))
    INTO prepared,receipt FROM investment_os_internal.eodhd_verify_fixture;
    result := investment_os_internal.br_silver_eodhd_verify_current_v1(
        'SYNTH.LSE',from_day,to_day,new_time,cutoff,prepared,receipt);
    IF result->>'status' IS DISTINCT FROM 'VERIFIED_NO_CHANGE'
        OR (result->>'facts_written')::int IS DISTINCT FROM 0
        OR (result#>>'{series,DR_SCOPE_ETF_DAILY_CLOSE_RAW,original_retrieved_at}')::timestamptz
            IS DISTINCT FROM old_time THEN RAISE EXCEPTION 'no-change parity'; END IF;
    IF investment_os_internal.br_silver_eodhd_verify_current_v1(
        'SYNTH.LSE',from_day,to_day,new_time,cutoff,prepared,
        jsonb_set(receipt,'{series,DR_SCOPE_ETF_DAILY_CLOSE_RAW,revision}','2')) IS NOT NULL
        OR investment_os_internal.br_silver_eodhd_verify_current_v1(
        'SYNTH.LSE',from_day,to_day,new_time,cutoff,prepared,
        receipt||'{"full_adjustment_ratio_checked":false}') IS NOT NULL
        OR investment_os_internal.br_silver_eodhd_verify_current_v1(
        'SYNTH.LSE',from_day,to_day,new_time,cutoff,prepared,
        receipt||'{"independent_anchors_matched":0}') IS NOT NULL THEN RAISE EXCEPTION 'receipt rejection'; END IF;
    -- Fault injection: a reader response is not itself proof of complete PIT metadata.
    SELECT payload INTO saved FROM investment_os_internal.eodhd_verify_fixture
        WHERE code='DR_SCOPE_ETF_DAILY_CLOSE_RAW';
    FOREACH fault IN ARRAY ARRAY['missing_recorded','future_recorded','infinite_recorded',
        'missing_revision','missing_rows','infinite_retrieved'] LOOP
        bad := CASE fault
            WHEN 'missing_recorded' THEN saved-'recorded_at'
            WHEN 'future_recorded' THEN saved||jsonb_build_object('recorded_at',cutoff+interval '1 second')
            WHEN 'infinite_recorded' THEN saved||'{"recorded_at":"infinity"}'
            WHEN 'missing_revision' THEN saved-'revision'
            WHEN 'missing_rows' THEN saved-'rows'
            ELSE saved||'{"retrieved_at":"-infinity"}' END;
        UPDATE investment_os_internal.eodhd_verify_fixture SET payload=bad
            WHERE code='DR_SCOPE_ETF_DAILY_CLOSE_RAW';
        IF investment_os_internal.br_silver_eodhd_verify_current_v1(
            'SYNTH.LSE',from_day,to_day,new_time,cutoff,
            CASE WHEN fault='missing_rows' THEN
                prepared#-'{series,DR_SCOPE_ETF_DAILY_CLOSE_RAW}' ELSE prepared END,
            CASE WHEN fault='missing_revision' THEN
                receipt#-'{series,DR_SCOPE_ETF_DAILY_CLOSE_RAW,revision}' ELSE receipt END) IS NOT NULL
            THEN RAISE EXCEPTION 'incomplete readback accepted: %',fault; END IF;
    END LOOP;
    UPDATE investment_os_internal.eodhd_verify_fixture SET payload=saved
        WHERE code='DR_SCOPE_ETF_DAILY_CLOSE_RAW';
    IF investment_os_internal.br_silver_eodhd_verify_current_v1(
        'SYNTH.LSE',from_day,to_day,new_time,'infinity'::timestamptz,prepared,receipt) IS NOT NULL
        THEN RAISE EXCEPTION 'infinite cutoff accepted'; END IF;
    UPDATE investment_os_internal.eodhd_verify_fixture
        SET payload=jsonb_set(payload,'{retrieved_at}',to_jsonb(new_time))
        WHERE code='DR_SCOPE_ETF_DAILY_CLOSE_RAW';
    IF investment_os_internal.br_silver_eodhd_verify_current_v1(
        'SYNTH.LSE',from_day,to_day,new_time,cutoff,prepared,receipt) IS NOT NULL
        THEN RAISE EXCEPTION 'mixed receipt accepted'; END IF;
    UPDATE investment_os_internal.eodhd_verify_fixture SET payload=
        jsonb_set(jsonb_set(payload,'{retrieved_at}',to_jsonb(new_time)),'{recorded_at}',to_jsonb(cutoff));
    SELECT receipt||jsonb_build_object('status','WRITTEN','written',400,
        'series',jsonb_object_agg(code,jsonb_build_object('status','WRITTEN','revision',1,
            'sha256',payload->>'sha256','written',200)))
    INTO receipt FROM investment_os_internal.eodhd_verify_fixture;
    result := investment_os_internal.br_silver_eodhd_verify_current_v1(
        'SYNTH.LSE',from_day,to_day,new_time,cutoff,prepared,receipt);
    IF result->>'status' IS DISTINCT FROM 'VERIFIED_WRITTEN'
        OR (result->>'facts_written')::int IS DISTINCT FROM 400 THEN RAISE EXCEPTION 'written parity'; END IF;
    UPDATE investment_os_internal.eodhd_series_gate SET status='NEEDS_VALIDATION';
    IF investment_os_internal.br_silver_eodhd_verify_current_v1(
        'SYNTH.LSE',from_day,to_day,new_time,cutoff,prepared,receipt) IS NOT NULL
        THEN RAISE EXCEPTION 'revoked source'; END IF;
    IF EXISTS (SELECT 1 FROM unnest(ARRAY['anon','authenticated','service_role']) r
        WHERE has_function_privilege(r,signature,'EXECUTE')) THEN RAISE EXCEPTION 'ACL'; END IF;
END;
$test$;
