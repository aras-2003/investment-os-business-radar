-- TEST-only exact page receipt failure attempt; existing attempt ledger, no archive.
CREATE FUNCTION investment_os_internal.br_etfiq_record_page_failure_attempt_v1(p_receipt_id uuid)
RETURNS jsonb LANGUAGE plpgsql VOLATILE SECURITY INVOKER SET search_path=''
SET DateStyle='ISO, YMD' SET TimeZone='UTC'
AS $function$
DECLARE
    r record;
    e record;
    o record;
    a record;
    target bigint;
    slot timestamptz;
    stamp timestamptz:=clock_timestamp();
    scope_ids jsonb;
BEGIN
    IF current_user<>'postgres' OR p_receipt_id IS NULL
    THEN RAISE EXCEPTION 'ETFIQ_ATTEMPT_AUTHORITY'; END IF;
    PERFORM pg_advisory_xact_lock(hashtextextended('radar_runtime.etfiq_tick_v1',0));
    SELECT * INTO STRICT r FROM public.decision_radar_ingestion_receipts WHERE receipt_id=p_receipt_id;
    IF r.status<>'FAILED' OR r.source_provider<>'ETFIQ computed metrics'
        OR r.run_key !~ '^AUTO-ETFIQ-PAGE-[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$'
        OR r.notes->>'provenance_kind' IS DISTINCT FROM 'AUTOMATED_WORKER_BOUND'
        OR r.notes#>>'{worker_evidence,contract}' IS DISTINCT FROM 'worker_receipt_provenance_v2'
        OR r.notes#>>'{worker_evidence,worker}' IS DISTINCT FROM 'ETFIQ_PAGE'
        OR r.notes#>>'{worker_evidence,run_key}' IS DISTINCT FROM r.run_key
        OR r.notes#>>'{worker_evidence,source_group}' IS DISTINCT FROM 'ETFIQ_COMPUTED'
        OR r.notes#>>'{worker_evidence,binding}' IS DISTINCT FROM 'SHARED_EXECUTION_AND_COMPUTED_RETRIEVAL_EVENT'
        OR coalesce(r.notes->>'reason','') NOT IN ('INVALID_SCHEMA','STALE_VINTAGE')
        OR cardinality(r.observation_ids) IS DISTINCT FROM 0 OR cardinality(r.scoped_fact_ids) IS DISTINCT FROM 0
        OR r.notes->'matched_existing_ids' IS DISTINCT FROM '[]'::jsonb
        OR jsonb_typeof(r.notes->'target_occurrence_ids') IS DISTINCT FROM 'array'
        OR jsonb_array_length(r.notes->'target_occurrence_ids')<>1
        OR r.notes#>'{worker_evidence,registered_scope_ids}' IS DISTINCT FROM r.notes->'target_occurrence_ids'
    THEN RAISE EXCEPTION 'ETFIQ_ATTEMPT_RECEIPT'; END IF;
    target:=(r.notes#>>'{target_occurrence_ids,0}')::bigint;
    PERFORM pg_advisory_xact_lock(hashtextextended('decision_radar_occurrence_attempt:'||target,0));
    SELECT * INTO STRICT e FROM investment_os_internal.br_control_execution_v1
    WHERE execution_id=substring(r.run_key FROM 17)::uuid AND transport_kind='DIRECT_ETFIQ_PAGE'
        AND state='SUCCEEDED' FOR UPDATE;
    SELECT * INTO STRICT o FROM public.decision_radar_source_occurrences WHERE occurrence_id=target;
    SELECT jsonb_agg((s->>'occurrence_id')::bigint ORDER BY (s->>'occurrence_id')::bigint) INTO scope_ids
    FROM jsonb_array_elements(e.etfiq_scope) s;
    IF r.notes#>>'{worker_evidence,execution_id}' IS DISTINCT FROM e.execution_id::text
        OR r.notes#>'{worker_evidence,dispatch_scope_ids}' IS DISTINCT FROM scope_ids
        OR o.indicator_code<>r.indicator_code OR o.source_provider<>r.source_provider
        OR o.source_group<>'ETFIQ_COMPUTED' OR o.scope_kind<>'GLOBAL'
        OR o.expected_dates IS DISTINCT FROM ARRAY[o.source_date]
        OR r.notes->>'release_reference' IS DISTINCT FROM o.expected_release_reference
        OR o.expected_release_reference IS DISTINCT FROM 'ETFIQ '||o.source_date::text
        OR NOT e.etfiq_scope @> jsonb_build_array(jsonb_build_object('occurrence_id',target,
            'indicator_code',o.indicator_code,'source_date',o.source_date))
        OR r.recorded_at NOT BETWEEN greatest(e.requested_at,o.ready_after,o.first_slot,o.registered_at)
            AND least(e.finished_at,stamp)
        OR NOT EXISTS(SELECT 1 FROM radar_runtime.etfiq_fetch_log l
            WHERE l.run_key=e.etfiq_dispatch_key AND l.mode='DUE' AND l.slot_at=e.slot_at
                AND l.dispatched_at=e.requested_at AND target=ANY(l.original_due_ids)
                AND l.requests @> jsonb_build_array(jsonb_build_object('request_id',e.request_id,'url',r.source_url)))
        OR NOT EXISTS(SELECT 1 FROM investment_os_internal.br_bronze_retrieval_event_v1 v
            JOIN investment_os_internal.br_bronze_capture_v1 c USING(capture_id)
            WHERE v.execution_id=e.execution_id AND v.control_request_id=e.request_id
                AND v.capture_id=e.result_ref AND c.source_url=r.source_url
                AND c.source_profile='ETFIQ_COMPUTED_PAGE_V1'
                AND v.response_hash_basis='DECODED_HTTP_TEXT_UTF8' AND v.recorded_at<=r.recorded_at
                AND r.notes#>>'{worker_evidence,capture_id}'=v.capture_id::text
                AND r.notes#>>'{worker_evidence,request_id}'=v.control_request_id::text
                AND r.notes#>>'{worker_evidence,response_sha256}'=v.response_sha256)
    THEN RAISE EXCEPTION 'ETFIQ_ATTEMPT_BINDING'; END IF;
    slot:=public.decision_radar_warsaw_slot_v1(r.recorded_at,'FLOOR');
    SELECT * INTO a FROM public.decision_radar_occurrence_attempts WHERE occurrence_id=target AND slot_at=slot;
    IF FOUND THEN
        IF a.receipt_id=r.receipt_id AND a.run_key=r.run_key AND a.binding_kind='BOUND_SOURCE_FAILURE'
        THEN RETURN jsonb_build_object('status','ALREADY_RECORDED','slot',slot); END IF;
        RAISE EXCEPTION 'ETFIQ_ATTEMPT_SLOT_CONFLICT';
    END IF;
    IF EXISTS(SELECT 1 FROM public.decision_radar_occurrence_attempts WHERE occurrence_id=target AND slot_at>slot)
        OR EXISTS(SELECT 1 FROM radar_runtime.manual_ohlcv_failure_attempts
            WHERE occurrence_id=target AND slot_at>=slot)
        OR NOT EXISTS(SELECT 1 FROM public.decision_radar_occurrence_queue_v1(r.recorded_at) q
            WHERE q.occurrence_id=target 
            AND q.status IN ('DUE','RETRY_DUE','WEEKLY_REVIEW_DUE') AND q.next_check_at<=slot)
        OR NOT EXISTS(SELECT 1 FROM public.decision_radar_occurrence_queue_v1(stamp) q
            WHERE q.occurrence_id=target 
            AND q.status IN ('DUE','RETRY_DUE','WEEKLY_REVIEW_DUE') AND q.next_check_at<=slot)
    THEN RAISE EXCEPTION 'ETFIQ_ATTEMPT_NOT_DUE'; END IF;
    INSERT INTO public.decision_radar_occurrence_attempts(
        occurrence_id,slot_at,run_key,receipt_id,checked_at,reason,binding_kind)
    VALUES(target,slot,r.run_key,r.receipt_id,r.recorded_at,'AUTO_BOUND_SOURCE_FAILURE','BOUND_SOURCE_FAILURE');
    RETURN jsonb_build_object('status','RECORDED','slot',slot,'binding_kind','BOUND_SOURCE_FAILURE');
END;
$function$;
REVOKE ALL ON FUNCTION investment_os_internal.br_etfiq_record_page_failure_attempt_v1(uuid)
    FROM PUBLIC, anon, authenticated, service_role;
