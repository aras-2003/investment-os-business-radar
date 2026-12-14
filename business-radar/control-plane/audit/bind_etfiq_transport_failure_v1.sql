-- TEST-only receipt binding for terminal transport failure; never invent capture or response digest.
CREATE FUNCTION investment_os_internal.br_etfiq_bind_transport_failure_v1()
RETURNS trigger LANGUAGE plpgsql SECURITY INVOKER SET search_path=''
SET DateStyle='ISO, YMD' SET TimeZone='UTC'
AS $function$
DECLARE
    e record;
    selected jsonb;
    target bigint;
    stamp timestamptz;
    u text;
BEGIN
    IF current_user<>'postgres' OR NEW.status IS DISTINCT FROM 'FAILED'
        OR NEW.source_provider IS DISTINCT FROM 'ETFIQ computed metrics'
        OR coalesce(NEW.run_key,'') !~ '^AUTO-ETFIQ-PAGE-[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$'
        OR cardinality(NEW.observation_ids) IS DISTINCT FROM 0
        OR cardinality(NEW.scoped_fact_ids) IS DISTINCT FROM 0
        OR jsonb_typeof(NEW.notes->'transport_failure_target') IS DISTINCT FROM 'number'
    THEN RAISE EXCEPTION 'ETFIQ_TRANSPORT_FAILURE_RECEIPT'; END IF;
    target:=(NEW.notes->>'transport_failure_target')::bigint;
    IF NEW.notes IS DISTINCT FROM jsonb_build_object('transport_failure_target',target)
    THEN RAISE EXCEPTION 'ETFIQ_TRANSPORT_FAILURE_NOTES'; END IF;
    SELECT * INTO STRICT e FROM investment_os_internal.br_control_execution_v1
    WHERE execution_id=substring(NEW.run_key FROM 17)::uuid AND transport_kind='DIRECT_ETFIQ_PAGE'
        AND state='FAILED' FOR UPDATE;
    stamp:=clock_timestamp();
    SELECT x INTO STRICT selected FROM jsonb_array_elements(
        investment_os_internal.br_etfiq_failure_scope_v1(e.execution_id,stamp)) x
    WHERE (x->>'occurrence_id')::bigint=target AND x->>'disposition'='SELECTED_FAILURE';
    SELECT j->>'url' INTO STRICT u FROM radar_runtime.etfiq_fetch_log l,
        LATERAL jsonb_array_elements(l.requests) j
    WHERE l.run_key=e.etfiq_dispatch_key AND (j->>'request_id')::bigint=e.request_id;
    IF NEW.indicator_code IS DISTINCT FROM selected->>'indicator_code' OR NEW.source_url IS DISTINCT FROM u
    THEN RAISE EXCEPTION 'ETFIQ_TRANSPORT_FAILURE_SCOPE'; END IF;
    NEW.recorded_at:=stamp;
    NEW.notes:=jsonb_build_object('execution_id',e.execution_id,'transport_failure_target',target,
        'release_reference','ETFIQ '||(selected->>'source_date'),'target_occurrence_ids',jsonb_build_array(target),
        'reason',selected->>'reason','matched_existing_ids','[]'::jsonb,
        'provenance_kind','AUTOMATED_WORKER_BOUND',
        'worker_evidence',jsonb_build_object('contract','worker_receipt_provenance_v2',
            'worker','ETFIQ_PAGE','source_group','ETFIQ_COMPUTED','run_key',NEW.run_key,
            'execution_id',e.execution_id,'registered_scope_ids',jsonb_build_array(target),
            'dispatch_scope_ids',(SELECT jsonb_agg((s->>'occurrence_id')::bigint ORDER BY (s->>'occurrence_id')::bigint)
                FROM jsonb_array_elements(e.etfiq_scope) s),
            'request_id',e.request_id,'terminal_reason',e.reason,
            'binding','SHARED_EXECUTION_TERMINAL_FAILURE'));
    RETURN NEW;
END;
$function$;
REVOKE ALL ON FUNCTION investment_os_internal.br_etfiq_bind_transport_failure_v1()
    FROM PUBLIC, anon, authenticated, service_role;
