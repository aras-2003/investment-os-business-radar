-- TEST-only reference against cumulative canonical shared schemas.
CREATE FUNCTION p03_pkg_rehearsal.sec_fail(p_execution uuid,p_request bigint,p_finished timestamptz,
    p_reason text,p_detail text,p_http integer)
RETURNS void
LANGUAGE plpgsql SECURITY INVOKER SET search_path=''
AS $$
BEGIN
    UPDATE p03_pkg_rehearsal.sec_index_fetch_log SET status='FAILED',finished_at=p_finished,
        detail=p_detail,http_status=p_http
    WHERE request_id=p_request AND status='REQUESTED';
    IF NOT FOUND THEN RAISE EXCEPTION 'Legacy request settlement mismatch'; END IF;
    UPDATE p03_pkg_rehearsal.br_control_execution_v1 SET state='FAILED',reason=p_reason,finished_at=p_finished
    WHERE execution_id=p_execution AND request_id=p_request AND state='REQUESTED';
    IF NOT FOUND THEN RAISE EXCEPTION 'Control request settlement mismatch'; END IF;
END $$;
CREATE FUNCTION p03_pkg_rehearsal.sec_finalize(p_execution uuid,p_as_of timestamptz)
RETURNS text
LANGUAGE plpgsql SECURITY INVOKER SET search_path=''
AS $$
DECLARE
    job p03_pkg_rehearsal.br_control_execution_v1%ROWTYPE;
    legacy p03_pkg_rehearsal.sec_index_fetch_log%ROWTYPE;
    response p03_pkg_rehearsal.sec_http_response%ROWTYPE;
    authority p03_pkg_rehearsal.sec_authority%ROWTYPE;
    stored p03_pkg_rehearsal.br_bronze_capture_v1%ROWTYPE;
    proof jsonb;
    projected jsonb;
    recorded jsonb;
    payload bytea;
    current_scope text[];
    used_bytes bigint;
    batch text;
    outcome text;
    finished timestamptz;
BEGIN
    -- Same lock order for all test executions. Production must bind the actual shared SEC lock.
    PERFORM pg_advisory_xact_lock(hashtextextended('p03_pkg_rehearsal.sec_index_tick',0));
    SELECT * INTO STRICT job FROM p03_pkg_rehearsal.br_control_execution_v1
        WHERE execution_id=p_execution FOR UPDATE;
    IF job.transport_kind<>'DIRECT_SEC_INDEX' OR job.process_id<>'B.SEC.CAPTURE.001'
        OR p_as_of IS NULL OR NOT isfinite(p_as_of) OR p_as_of<job.requested_at THEN
        RAISE EXCEPTION 'Invalid execution identity';
    END IF;
    SELECT * INTO STRICT authority FROM p03_pkg_rehearsal.sec_authority WHERE singleton FOR UPDATE;
    SELECT * INTO STRICT legacy FROM p03_pkg_rehearsal.sec_index_fetch_log WHERE request_id=job.request_id FOR UPDATE;
    IF ROW(legacy.index_date,legacy.attempt_no,legacy.dispatched_at)
        IS DISTINCT FROM ROW(job.expected_date,job.sec_attempt_no,job.requested_at) THEN
        RAISE EXCEPTION 'Legacy reservation mismatch';
    END IF;
    batch:='SYNTH-'||job.request_id;
    IF job.state<>'REQUESTED' THEN
        IF job.state='SUCCEEDED' AND NOT EXISTS (
            SELECT 1 FROM p03_pkg_rehearsal.br_bronze_retrieval_event_v1 e
            JOIN p03_pkg_rehearsal.br_bronze_capture_v1 c USING(capture_id)
            JOIN p03_pkg_rehearsal.sec_daily_index_checks k ON k.capture_batch=batch AND k.index_date=job.expected_date
            WHERE e.execution_id=job.execution_id AND e.control_request_id=job.request_id
                AND c.capture_id=job.result_ref AND e.response_sha256=c.body_sha256
                AND c.source_url=legacy.source_url AND legacy.status='VERIFIED'
                AND legacy.response_hash=md5(convert_from(c.body,'UTF8'))
                AND legacy.capture_batch=batch AND k.source_url=c.source_url
                AND k.source_row_count=legacy.source_rows AND k.parsed_row_count=legacy.parsed_rows
                AND k.all_scope_row_count=legacy.all_scope_rows
                AND jsonb_array_length(k.candidates)=legacy.candidate_count
        ) THEN RAISE EXCEPTION 'Terminal success readback mismatch'; END IF;
        IF job.state='FAILED' AND legacy.status<>'FAILED' THEN
            RAISE EXCEPTION 'Terminal failure readback mismatch';
        END IF;
        RETURN 'ALREADY_TERMINAL';
    END IF;
    IF legacy.status<>'REQUESTED' THEN RAISE EXCEPTION 'Legacy request not pending'; END IF;
    finished:=greatest(p_as_of,clock_timestamp());
    IF NOT authority.enabled THEN
        PERFORM p03_pkg_rehearsal.sec_fail(p_execution,job.request_id,finished,'AUTHORIZATION_REVOKED',
            'AUTHORIZATION_REVOKED',NULL);
        RETURN 'AUTHORIZATION_REVOKED';
    END IF;
    SELECT * INTO response FROM p03_pkg_rehearsal.sec_http_response WHERE id=job.request_id;
    proof:=p03_pkg_rehearsal.br_bronze_sec_response_proof_v1(
        job.expected_date,job.sec_attempt_no,job.request_id,legacy.source_url,
        job.requested_at,p_as_of,response.id,response.created,response.status_code,response.timed_out,
        CASE WHEN response.id IS NOT NULL THEN response.error_msg IS NOT NULL END,response.content);
    outcome:=proof->>'status';
    IF outcome='PENDING_HTTP' THEN RETURN outcome; END IF;
    IF outcome<>'RESPONSE_READY' THEN
        PERFORM p03_pkg_rehearsal.sec_fail(p_execution,job.request_id,finished,outcome,outcome,response.status_code);
        RETURN outcome;
    END IF;
    BEGIN
        payload:=convert_to(response.content,'UTF8');
        -- Freeze membership, including concurrent inserts, until settlement commits.
        LOCK TABLE p03_pkg_rehearsal.sec_scope IN SHARE MODE;
        SELECT array_agg(issuer_cik ORDER BY issuer_cik) INTO current_scope FROM p03_pkg_rehearsal.sec_scope;
        projected:=p03_pkg_rehearsal.br_silver_sec_daily_index_project_v1(
            p03_pkg_rehearsal.br_bronze_sec_decode_daily_index_v1(payload,job.expected_date),
            job.expected_date,current_scope);
        SELECT coalesce(sum(octet_length(body)),0) INTO used_bytes
            FROM p03_pkg_rehearsal.br_bronze_capture_v1 WHERE source_profile='SEC_DAILY_INDEX_TEXT_V1';
        SELECT * INTO stored FROM p03_pkg_rehearsal.br_bronze_capture_v1
            WHERE source_profile='SEC_DAILY_INDEX_TEXT_V1' AND body_sha256=proof->>'response_sha256';
        IF stored.capture_id IS NOT NULL AND (stored.source_url IS DISTINCT FROM legacy.source_url
            OR stored.body IS DISTINCT FROM payload OR stored.retrieved_at>response.created) THEN
            RAISE EXCEPTION 'Canonical capture conflict';
        END IF;
        IF used_bytes>authority.logical_byte_cap OR
            (stored.capture_id IS NULL AND octet_length(payload)>authority.logical_byte_cap-used_bytes) THEN
            PERFORM p03_pkg_rehearsal.sec_fail(p_execution,job.request_id,finished,'ADAPTER_REJECTED',
                'RETENTION_LIMIT',response.status_code);
            RETURN 'RETENTION_LIMIT';
        END IF;
        IF stored.capture_id IS NULL THEN
            INSERT INTO p03_pkg_rehearsal.br_bronze_capture_v1(source_profile,source_url,retrieved_at,recorded_at,
                media_type,parser_version,body)
            VALUES('SEC_DAILY_INDEX_TEXT_V1',legacy.source_url,response.created,finished,
                'text/plain','1.0.0',payload) RETURNING * INTO stored;
        END IF;
        INSERT INTO p03_pkg_rehearsal.br_bronze_retrieval_event_v1(execution_id,control_request_id,capture_id,
            response_sha256,response_hash_basis,retrieved_at,recorded_at)
        VALUES(p_execution,job.request_id,stored.capture_id,proof->>'response_sha256',
            proof->>'response_hash_basis',response.created,finished);
        recorded:=p03_pkg_rehearsal.sec_record_index(batch,job.expected_date,legacy.source_url,
            (projected->>'source_rows')::int,(projected->>'parsed_rows')::int,
            (projected->>'all_scope_rows')::int,projected->'candidates');
        IF recorded->>'status' IS DISTINCT FROM 'RECORDED' OR NOT EXISTS (
            SELECT 1 FROM p03_pkg_rehearsal.sec_daily_index_checks k WHERE k.index_date=job.expected_date
                AND k.capture_batch=batch AND k.source_url=legacy.source_url
                AND k.source_row_count=(projected->>'source_rows')::int
                AND k.parsed_row_count=(projected->>'parsed_rows')::int
                AND k.all_scope_row_count=(projected->>'all_scope_rows')::int
                AND k.candidates=projected->'candidates'
        ) THEN RAISE EXCEPTION 'Legacy writer readback mismatch'; END IF;
        finished:=greatest(finished,clock_timestamp());
        UPDATE p03_pkg_rehearsal.sec_index_fetch_log SET status='VERIFIED',finished_at=finished,
            http_status=response.status_code,response_hash=md5(response.content),
            source_rows=(projected->>'source_rows')::int,parsed_rows=(projected->>'parsed_rows')::int,
            all_scope_rows=(projected->>'all_scope_rows')::int,
            candidate_count=jsonb_array_length(projected->'candidates'),capture_batch=batch
        WHERE request_id=job.request_id AND status='REQUESTED';
        IF NOT FOUND THEN RAISE EXCEPTION 'Legacy update mismatch'; END IF;
        UPDATE p03_pkg_rehearsal.br_control_execution_v1 SET state='SUCCEEDED',
            finished_at=finished,result_ref=stored.capture_id
        WHERE execution_id=p_execution AND state='REQUESTED';
        IF NOT FOUND THEN RAISE EXCEPTION 'Control update mismatch'; END IF;
    EXCEPTION WHEN raise_exception OR check_violation THEN
        PERFORM p03_pkg_rehearsal.sec_fail(p_execution,job.request_id,greatest(finished,clock_timestamp()),
            'ADAPTER_REJECTED','ADAPTER_REJECTED',response.status_code);
        RETURN 'ADAPTER_REJECTED';
    END;
    RETURN 'FINALIZED';
END $$;
REVOKE ALL ON FUNCTION p03_pkg_rehearsal.sec_fail(uuid,bigint,timestamptz,text,text,integer),
    p03_pkg_rehearsal.sec_finalize(uuid,timestamptz) FROM PUBLIC, anon, authenticated, service_role;
