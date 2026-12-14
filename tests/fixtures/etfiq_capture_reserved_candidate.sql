-- TEST candidate: invoked only inside the trusted page publication transaction.
CREATE FUNCTION investment_os_internal.br_bronze_etfiq_capture_reserved_v1(p_execution_id uuid)
RETURNS jsonb LANGUAGE plpgsql VOLATILE SECURITY INVOKER SET search_path=''
SET DateStyle='ISO, YMD' SET TimeZone='UTC'
AS $function$
DECLARE
    e record;
    l record;
    prior record;
    actual_ids bigint[];
    reserved_requests jsonb;
    prepared jsonb;
    saved jsonb;
    envelope jsonb;
    seen timestamptz;
BEGIN
    IF p_execution_id IS NULL THEN RAISE EXCEPTION 'ETFIQ_RESERVED_INPUT'; END IF;
    PERFORM pg_advisory_xact_lock(hashtextextended('radar_runtime.etfiq_tick_v1',0));
    SELECT j.* INTO STRICT l FROM radar_runtime.etfiq_fetch_log j
    JOIN investment_os_internal.br_control_execution_v1 x ON x.etfiq_dispatch_key=j.run_key
    WHERE x.execution_id=p_execution_id AND j.mode='DUE' FOR UPDATE OF j;
    SELECT * INTO STRICT e FROM investment_os_internal.br_control_execution_v1
    WHERE execution_id=p_execution_id AND transport_kind='DIRECT_ETFIQ_PAGE' FOR UPDATE;
    IF e.slot_at IS DISTINCT FROM l.slot_at OR e.requested_at IS DISTINCT FROM l.dispatched_at
        OR e.expires_at IS DISTINCT FROM l.dispatched_at+interval '10 minutes'
        OR l.original_due_ids IS NULL OR cardinality(l.original_due_ids) NOT BETWEEN 1 AND 512
        OR jsonb_typeof(l.requests) IS DISTINCT FROM 'array'
        OR (l.status='REQUESTED' AND l.due_ids IS DISTINCT FROM l.original_due_ids)
    THEN RAISE EXCEPTION 'ETFIQ_RESERVED_DISPATCH'; END IF;
    SELECT array_agg((s->>'occurrence_id')::bigint ORDER BY (s->>'occurrence_id')::bigint)
    INTO actual_ids FROM investment_os_internal.br_control_execution_v1 x
    CROSS JOIN LATERAL jsonb_array_elements(x.etfiq_scope) s WHERE x.etfiq_dispatch_key=l.run_key;
    SELECT jsonb_agg(jsonb_build_object('kind',p.kind,'url',p.url,'request_id',x.request_id)
        ORDER BY x.request_id) INTO reserved_requests
    FROM investment_os_internal.br_control_execution_v1 x JOIN (VALUES
        ('B.ETFIQ.SECTOR.001','SECTOR','https://etfiq.com/markets/sectors/'),
        ('B.ETFIQ.VOO.001','VOO','https://etfiq.com/markets/'),
        ('B.ETFIQ.RSP_IVV.001','RSP','https://etfiq.com/funds/rsp/technical/'),
        ('B.ETFIQ.SPY.001','SPY','https://etfiq.com/funds/spy/technical/')
    ) p(pid,kind,url) ON p.pid=x.process_id
    WHERE x.etfiq_dispatch_key=l.run_key AND x.slot_at=l.slot_at
        AND x.requested_at=l.dispatched_at AND x.expires_at=e.expires_at
        AND x.transport_kind='DIRECT_ETFIQ_PAGE';
    IF actual_ids IS DISTINCT FROM ARRAY(SELECT id FROM unnest(l.original_due_ids) id ORDER BY id)
        OR cardinality(actual_ids) IS DISTINCT FROM (SELECT count(DISTINCT id)::int FROM unnest(actual_ids) id)
        OR reserved_requests IS DISTINCT FROM (SELECT jsonb_agg(j ORDER BY (j->>'request_id')::bigint)
            FROM jsonb_array_elements(l.requests) j)
    THEN RAISE EXCEPTION 'ETFIQ_RESERVED_SCOPE'; END IF;
    SELECT * INTO prior FROM investment_os_internal.br_bronze_retrieval_event_v1
    WHERE execution_id=p_execution_id;
    IF FOUND THEN
        IF investment_os_internal.br_bronze_record_retrieval_event_v1(p_execution_id,e.request_id,
            prior.capture_id,prior.response_sha256,prior.retrieved_at)<>0
        THEN RAISE EXCEPTION 'ETFIQ_RESERVED_REPLAY'; END IF;
        envelope:=investment_os_internal.br_bronze_etfiq_read_computed_v1(
            prior.capture_id,prior.response_sha256,prior.retrieved_at,clock_timestamp());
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
    saved:=investment_os_internal.br_bronze_etfiq_store_computed_v1(prepared->'envelope',seen);
    IF investment_os_internal.br_bronze_record_retrieval_event_v1(p_execution_id,e.request_id,
        (saved->>'capture_id')::uuid,saved->>'response_sha256',seen)<>1
    THEN RAISE EXCEPTION 'ETFIQ_RESERVED_RECORD'; END IF;
    RETURN prepared||jsonb_build_object('status','CAPTURED','execution_id',p_execution_id,
        'capture_id',saved->>'capture_id','inserted',saved->'inserted');
END;
$function$;
REVOKE ALL ON FUNCTION investment_os_internal.br_bronze_etfiq_capture_reserved_v1(uuid)
    FROM PUBLIC, anon, authenticated, service_role;
