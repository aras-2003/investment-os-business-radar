-- TEST-only read of exact original dispatch union; no writes or source requests.
CREATE FUNCTION investment_os_internal.br_etfiq_batch_scope_v1(p_run_key text)
RETURNS jsonb LANGUAGE plpgsql STABLE SECURITY INVOKER SET search_path=''
SET DateStyle='ISO, YMD' SET TimeZone='UTC'
AS $function$
DECLARE
    l record;
    ids bigint[];
    requests jsonb;
    pages int;
    pending int;
    failed int;
BEGIN
    SELECT * INTO STRICT l FROM radar_runtime.etfiq_fetch_log
    WHERE run_key=p_run_key AND mode='DUE';
    IF p_run_key !~ '^AUTO-ETFIQ-[0-9]{8}-[0-9]{4}$'
        OR l.original_due_ids IS NULL OR cardinality(l.original_due_ids) NOT BETWEEN 1 AND 512
        OR array_position(l.original_due_ids,NULL) IS NOT NULL
        OR jsonb_typeof(l.requests) IS DISTINCT FROM 'array'
        OR jsonb_array_length(l.requests) NOT BETWEEN 1 AND 4
        OR (l.status='REQUESTED' AND l.due_ids IS DISTINCT FROM l.original_due_ids)
    THEN RAISE EXCEPTION 'ETFIQ_BATCH_DISPATCH'; END IF;
    SELECT count(*),count(*) FILTER(WHERE e.state='REQUESTED'),count(*) FILTER(WHERE e.state='FAILED'),
        jsonb_agg(jsonb_build_object('kind',p.kind,'url',p.url,'request_id',e.request_id) ORDER BY e.request_id)
    INTO pages,pending,failed,requests
    FROM investment_os_internal.br_control_execution_v1 e JOIN (VALUES
        ('B.ETFIQ.SECTOR.001','SECTOR','https://etfiq.com/markets/sectors/'),
        ('B.ETFIQ.VOO.001','VOO','https://etfiq.com/markets/'),
        ('B.ETFIQ.RSP_IVV.001','RSP','https://etfiq.com/funds/rsp/technical/'),
        ('B.ETFIQ.SPY.001','SPY','https://etfiq.com/funds/spy/technical/')
    ) p(pid,kind,url) ON p.pid=e.process_id
    WHERE e.etfiq_dispatch_key=p_run_key AND e.transport_kind='DIRECT_ETFIQ_PAGE'
        AND e.slot_at=l.slot_at AND e.requested_at=l.dispatched_at
        AND e.expires_at=l.dispatched_at+interval '10 minutes';
    SELECT array_agg((s->>'occurrence_id')::bigint ORDER BY (s->>'occurrence_id')::bigint) INTO ids
    FROM investment_os_internal.br_control_execution_v1 e
    CROSS JOIN LATERAL jsonb_array_elements(e.etfiq_scope) s WHERE e.etfiq_dispatch_key=p_run_key;
    IF pages<>jsonb_array_length(l.requests)
        OR pages<>(SELECT count(*) FROM investment_os_internal.br_control_execution_v1
            WHERE etfiq_dispatch_key=p_run_key)
        OR requests IS DISTINCT FROM (SELECT jsonb_agg(j ORDER BY (j->>'request_id')::bigint)
            FROM jsonb_array_elements(l.requests) j)
        OR ids IS DISTINCT FROM ARRAY(SELECT id FROM unnest(l.original_due_ids) id ORDER BY id)
        OR cardinality(ids)<>(SELECT count(DISTINCT id) FROM unnest(ids) id)
    THEN RAISE EXCEPTION 'ETFIQ_BATCH_SCOPE'; END IF;
    RETURN jsonb_build_object('pages',pages,'pending',pending,'failed',failed,'original_ids',ids);
END;
$function$;
REVOKE ALL ON FUNCTION investment_os_internal.br_etfiq_batch_scope_v1(text)
    FROM PUBLIC, anon, authenticated, service_role;
