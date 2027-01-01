-- TEST-only trusted ETFIQ reservation capture; no generic caller-supplied event linker.
CREATE OR REPLACE FUNCTION investment_os_internal.br_bronze_etfiq_capture_reserved_v1(p_execution_id uuid)
RETURNS jsonb LANGUAGE plpgsql VOLATILE SECURITY INVOKER SET search_path=''
SET DateStyle='ISO, YMD' SET TimeZone='UTC'
AS $function$
DECLARE
    e record;
    l record;
    prior record;
    prepared jsonb;
    saved jsonb;
    envelope jsonb;
    seen timestamptz;
    expected_url text;
BEGIN
    IF p_execution_id IS NULL THEN RAISE EXCEPTION 'ETFIQ_RESERVED_INPUT'; END IF;
    PERFORM pg_advisory_xact_lock(hashtextextended('radar_runtime.etfiq_tick_v1',0));
    SELECT j.* INTO STRICT l FROM radar_runtime.etfiq_fetch_log j
    JOIN investment_os_internal.br_control_execution_v1 x ON x.etfiq_dispatch_key=j.run_key
    WHERE x.execution_id=p_execution_id AND j.mode='DUE' FOR UPDATE OF j;
    SELECT * INTO STRICT e FROM investment_os_internal.br_control_execution_v1
    WHERE execution_id=p_execution_id AND transport_kind='DIRECT_ETFIQ_PAGE' FOR UPDATE;
    PERFORM investment_os_internal.br_etfiq_batch_scope_v1(l.run_key);
    expected_url:=CASE e.process_id
        WHEN 'B.ETFIQ.SECTOR.001' THEN 'https://etfiq.com/markets/sectors/'
        WHEN 'B.ETFIQ.VOO.001' THEN 'https://etfiq.com/markets/'
        WHEN 'B.ETFIQ.RSP_IVV.001' THEN 'https://etfiq.com/funds/rsp/technical/'
        WHEN 'B.ETFIQ.SPY.001' THEN 'https://etfiq.com/funds/spy/technical/' END;
    SELECT * INTO prior FROM investment_os_internal.br_bronze_retrieval_event_v1
    WHERE execution_id=p_execution_id;
    IF FOUND THEN
        IF e.state NOT IN ('REQUESTED','SUCCEEDED') OR prior.control_request_id<>e.request_id
            OR prior.response_hash_basis<>'DECODED_HTTP_TEXT_UTF8'
            OR prior.retrieved_at NOT BETWEEN e.requested_at AND e.expires_at
            OR prior.recorded_at>clock_timestamp()
            OR (e.state='SUCCEEDED' AND (e.result_ref IS DISTINCT FROM prior.capture_id
                OR prior.recorded_at>e.finished_at))
        THEN RAISE EXCEPTION 'ETFIQ_RESERVED_REPLAY'; END IF;
        envelope:=investment_os_internal.br_bronze_etfiq_read_computed_v1(
            prior.capture_id,prior.response_sha256,prior.retrieved_at,clock_timestamp());
        IF envelope->>'source_url' IS DISTINCT FROM expected_url
        THEN RAISE EXCEPTION 'ETFIQ_RESERVED_REPLAY_PAGE'; END IF;
        RETURN jsonb_build_object('status','ALREADY_RECORDED','execution_id',p_execution_id,
            'capture_id',prior.capture_id,'retrieved_at',prior.retrieved_at,'envelope',envelope);
    END IF;
    IF e.state<>'REQUESTED' OR l.status<>'REQUESTED' THEN RAISE EXCEPTION 'ETFIQ_RESERVED_STATE'; END IF;
    prepared:=investment_os_internal.br_bronze_etfiq_prepare_response_v1(l.run_key,e.request_id);
    IF prepared->>'status'<>'PREPARED' THEN RETURN prepared||jsonb_build_object('execution_id',p_execution_id); END IF;
    IF EXISTS(SELECT 1 FROM jsonb_array_elements(prepared->'targets') t
        WHERE NOT e.etfiq_scope @> jsonb_build_array(jsonb_build_object('occurrence_id',t->'occurrence_id',
            'indicator_code',t->'indicator_code','source_date',t->'source_date')))
    THEN RAISE EXCEPTION 'ETFIQ_RESERVED_TARGET'; END IF;
    seen:=(prepared->>'retrieved_at')::timestamptz;
    IF prepared#>>'{evidence,source_url}' IS DISTINCT FROM expected_url
        OR prepared#>>'{envelope,source_url}' IS DISTINCT FROM expected_url
        OR (prepared#>>'{evidence,request_id}')::bigint IS DISTINCT FROM e.request_id
        OR prepared#>>'{evidence,hash_basis}' IS DISTINCT FROM 'DECODED_HTTP_TEXT_UTF8'
        OR seen NOT BETWEEN e.requested_at AND e.expires_at
    THEN RAISE EXCEPTION 'ETFIQ_RESERVED_RESPONSE_IDENTITY'; END IF;
    IF prepared->'errors'<>'{}'::jsonb THEN
        prepared:=jsonb_set(prepared,'{envelope,family_errors}',prepared->'errors');
    END IF;
    saved:=investment_os_internal.br_bronze_etfiq_store_computed_v1(prepared->'envelope',seen);
    IF saved->>'response_sha256' IS DISTINCT FROM prepared#>>'{evidence,decoded_utf8_sha256}'
    THEN RAISE EXCEPTION 'ETFIQ_RESERVED_RESPONSE_DIGEST'; END IF;
    INSERT INTO investment_os_internal.br_bronze_retrieval_event_v1(
        execution_id,control_request_id,capture_id,response_sha256,response_hash_basis,retrieved_at)
    VALUES(p_execution_id,e.request_id,(saved->>'capture_id')::uuid,
        saved->>'response_sha256','DECODED_HTTP_TEXT_UTF8',seen);
    RETURN prepared||jsonb_build_object('status','CAPTURED','execution_id',p_execution_id,
        'capture_id',saved->>'capture_id','inserted',saved->'inserted');
END;
$function$;
REVOKE ALL ON FUNCTION investment_os_internal.br_bronze_etfiq_capture_reserved_v1(uuid)
    FROM PUBLIC, anon, authenticated, service_role;
