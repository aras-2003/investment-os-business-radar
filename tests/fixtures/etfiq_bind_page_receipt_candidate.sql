-- Non-admitted exact ETFIQ page receipt binder. P07 must qualify routing separately.
CREATE FUNCTION investment_os_internal.br_etfiq_bind_page_receipt_v1()
RETURNS trigger LANGUAGE plpgsql SECURITY INVOKER SET search_path=''
SET DateStyle='ISO, YMD' SET TimeZone='UTC'
AS $function$
DECLARE
    e record;
    ev record;
    targets jsonb;
    bound jsonb;
    b jsonb;
    matched bigint;
    fact record;
    stamp timestamptz:=clock_timestamp();
BEGIN
    IF current_user<>'postgres'
        OR NEW.run_key !~ '^AUTO-ETFIQ-PAGE-[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$'
        OR NEW.source_provider IS DISTINCT FROM 'ETFIQ computed metrics'
        OR NEW.status NOT IN ('SAVED_VERIFIED','NO_NEW_DATA','FAILED')
        OR cardinality(NEW.scoped_fact_ids) IS DISTINCT FROM 0
        OR jsonb_typeof(NEW.notes->'matched_existing_ids') IS DISTINCT FROM 'array'
    THEN RAISE EXCEPTION 'ETFIQ_PAGE_RECEIPT_SHAPE'; END IF;
    SELECT * INTO STRICT e FROM investment_os_internal.br_control_execution_v1
    WHERE execution_id=substring(NEW.run_key FROM 17)::uuid
        AND transport_kind='DIRECT_ETFIQ_PAGE' AND state='REQUESTED' FOR UPDATE;
    SELECT * INTO STRICT ev FROM investment_os_internal.br_bronze_retrieval_event_v1
    WHERE execution_id=e.execution_id AND control_request_id=e.request_id
        AND response_hash_basis='DECODED_HTTP_TEXT_UTF8';
    IF stamp>e.expires_at OR ev.retrieved_at NOT BETWEEN e.requested_at AND stamp
        OR ev.recorded_at>stamp OR NOT EXISTS (
            SELECT 1 FROM radar_runtime.etfiq_fetch_log l
            WHERE l.run_key=e.etfiq_dispatch_key AND l.slot_at=e.slot_at
                AND l.dispatched_at=e.requested_at AND l.mode='DUE' AND l.status='REQUESTED'
                AND l.original_due_ids IS NOT NULL AND l.due_ids=l.original_due_ids
                AND l.requests @> jsonb_build_array(jsonb_build_object('request_id',e.request_id,'url',NEW.source_url))
        )
    THEN RAISE EXCEPTION 'ETFIQ_PAGE_RECEIPT_EXECUTION'; END IF;
    SELECT coalesce(jsonb_agg(jsonb_build_object('occurrence_id',o.occurrence_id,
        'indicator_code',o.indicator_code,'source_date',o.source_date,'source_group',o.source_group,
        'source_provider',o.source_provider,'expected_dates',o.expected_dates,'status',q.status,
        'next_check_at',q.next_check_at) ORDER BY o.occurrence_id),'[]'::jsonb)
    INTO targets
    FROM jsonb_array_elements(e.etfiq_scope) s
    JOIN public.decision_radar_source_occurrences o ON o.occurrence_id=(s->>'occurrence_id')::bigint
        AND o.indicator_code=s->>'indicator_code' AND o.source_date=(s->>'source_date')::date
    JOIN public.decision_radar_occurrence_queue_v1(stamp) q USING(occurrence_id)
    JOIN public.market_indicators i ON i.indicator_code=o.indicator_code
    JOIN public.market_source_candidates c ON c.indicator_code=o.indicator_code AND c.provider=o.source_provider
    WHERE o.indicator_code=NEW.indicator_code AND o.source_provider=NEW.source_provider
        AND o.source_group='ETFIQ_COMPUTED' AND o.scope_kind='GLOBAL'
        AND o.expected_dates=ARRAY[o.source_date] AND o.expected_release_reference='ETFIQ '||o.source_date::text
        AND greatest(o.registered_at,o.ready_after,o.first_slot)<=e.requested_at
        AND q.status IN ('DUE','RETRY_DUE') AND q.next_check_at<=stamp
        AND i.is_enabled AND c.automation_status='APPROVED' AND c.access_cost_pln=0 AND c.source_url=NEW.source_url;
    bound:=investment_os_internal.br_silver_etfiq_bind_event_v1(e.execution_id,stamp,targets);
    IF jsonb_array_length(bound)<>1 THEN RAISE EXCEPTION 'ETFIQ_PAGE_RECEIPT_SCOPE'; END IF;
    b:=bound->0;
    IF NEW.source_url IS DISTINCT FROM b#>>'{lineage,source_url}'
    THEN RAISE EXCEPTION 'ETFIQ_PAGE_RECEIPT_URL'; END IF;
    IF b->>'status'='EXACT_VINTAGE' THEN
        IF NEW.status='SAVED_VERIFIED' AND cardinality(NEW.observation_ids)=1
            AND NEW.notes->'matched_existing_ids'='[]'::jsonb THEN
            SELECT * INTO STRICT fact FROM public.market_observations WHERE observation_id=NEW.observation_ids[1];
            IF fact.retrieved_at IS DISTINCT FROM ev.retrieved_at THEN RAISE EXCEPTION 'ETFIQ_PAGE_RECEIPT_TIME'; END
                IF;
        ELSIF NEW.status='NO_NEW_DATA' AND cardinality(NEW.observation_ids)=0
            AND jsonb_array_length(NEW.notes->'matched_existing_ids')=1 THEN
            matched:=(NEW.notes#>>'{matched_existing_ids,0}')::bigint;
            SELECT * INTO STRICT fact FROM public.market_observations WHERE observation_id=matched;
            IF public.decision_radar_global_input_valid_v1(matched,ev.retrieved_at) IS DISTINCT FROM true
            THEN RAISE EXCEPTION 'ETFIQ_PAGE_RECEIPT_PRIOR'; END IF;
        ELSE RAISE EXCEPTION 'ETFIQ_PAGE_RECEIPT_FACT_SCOPE'; END IF;
        IF NOT investment_os_internal.br_silver_etfiq_fact_matches_v1(to_jsonb(fact),b->'projection',ev.retrieved_at)
        THEN RAISE EXCEPTION 'ETFIQ_PAGE_RECEIPT_VALUE'; END IF;
    ELSIF NEW.status<>'FAILED' OR cardinality(NEW.observation_ids)<>0
        OR NEW.notes->'matched_existing_ids'<>'[]'::jsonb
    THEN RAISE EXCEPTION 'ETFIQ_PAGE_RECEIPT_FAILURE'; END IF;
    IF NEW.notes IS DISTINCT FROM investment_os_internal.br_silver_etfiq_receipt_notes_v1(e.execution_id,b,matched)
    THEN RAISE EXCEPTION 'ETFIQ_PAGE_RECEIPT_NOTES'; END IF;
    NEW.recorded_at:=clock_timestamp();
    NEW.notes:=NEW.notes||jsonb_build_object('provenance_kind','AUTOMATED_WORKER_BOUND',
        'worker_evidence',jsonb_build_object('contract','worker_receipt_provenance_v2',
            'worker','ETFIQ_PAGE','source_group','ETFIQ_COMPUTED','run_key',NEW.run_key,
            'execution_id',e.execution_id,'registered_scope_ids',NEW.notes->'target_occurrence_ids',
            'dispatch_scope_ids',(SELECT jsonb_agg((s->>'occurrence_id')::bigint ORDER BY (s->>'occurrence_id')::bigint)
                FROM jsonb_array_elements(e.etfiq_scope) s),'capture_id',ev.capture_id,
            'request_id',ev.control_request_id,'response_sha256',ev.response_sha256,
            'binding','SHARED_EXECUTION_AND_COMPUTED_RETRIEVAL_EVENT'));
    RETURN NEW;
END;
$function$;
REVOKE ALL ON FUNCTION investment_os_internal.br_etfiq_bind_page_receipt_v1()
    FROM PUBLIC, anon, authenticated, service_role;
