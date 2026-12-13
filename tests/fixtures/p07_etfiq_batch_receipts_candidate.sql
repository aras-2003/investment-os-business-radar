-- TEST-only exact receipt-to-terminal-page proof, no caller-supplied scope.
CREATE FUNCTION investment_os_internal.br_etfiq_batch_receipts_v1(p_run_key text)
RETURNS jsonb LANGUAGE plpgsql STABLE SECURITY INVOKER SET search_path=''
SET DateStyle='ISO, YMD' SET TimeZone='UTC'
AS $function$
DECLARE
    result jsonb;
    n int;
    valid int;
BEGIN
    WITH rows AS (
        SELECT r.*,e.etfiq_scope,e.execution_id,e.request_id,e.result_ref,e.requested_at,e.finished_at,
            v.response_sha256,v.recorded_at AS event_recorded,c.source_url AS capture_url,
            (r.notes#>>'{target_occurrence_ids,0}')::bigint AS target
        FROM investment_os_internal.br_control_execution_v1 e
        JOIN public.decision_radar_ingestion_receipts r ON r.run_key='AUTO-ETFIQ-PAGE-'||e.execution_id
        LEFT JOIN investment_os_internal.br_bronze_retrieval_event_v1 v ON v.execution_id=e.execution_id
            AND v.control_request_id=e.request_id AND v.capture_id=e.result_ref
            AND v.response_hash_basis='DECODED_HTTP_TEXT_UTF8'
        LEFT JOIN investment_os_internal.br_bronze_capture_v1 c ON c.capture_id=v.capture_id
            AND c.source_profile='ETFIQ_COMPUTED_PAGE_V1'
        WHERE e.etfiq_dispatch_key=p_run_key AND e.state='SUCCEEDED'
    ), checked AS (
        SELECT r.*,o.source_date,
            (o.occurrence_id IS NOT NULL AND o.source_group='ETFIQ_COMPUTED'
                AND o.indicator_code=r.indicator_code AND o.source_provider=r.source_provider
                AND r.source_provider='ETFIQ computed metrics' AND r.capture_url=r.source_url
                AND r.notes->>'release_reference'=o.expected_release_reference
                AND r.etfiq_scope @> jsonb_build_array(jsonb_build_object('occurrence_id',r.target,
                    'indicator_code',o.indicator_code,'source_date',o.source_date))
                AND r.notes->'target_occurrence_ids'=jsonb_build_array(r.target)
                AND r.notes->>'provenance_kind'='AUTOMATED_WORKER_BOUND'
                AND r.notes#>>'{worker_evidence,contract}'='worker_receipt_provenance_v2'
                AND r.notes#>>'{worker_evidence,worker}'='ETFIQ_PAGE'
                AND r.notes#>>'{worker_evidence,source_group}'='ETFIQ_COMPUTED'
                AND r.notes#>>'{worker_evidence,run_key}'=r.run_key
                AND r.notes#>>'{worker_evidence,execution_id}'=r.execution_id::text
                AND r.notes#>>'{worker_evidence,capture_id}'=r.result_ref::text
                AND r.notes#>>'{worker_evidence,request_id}'=r.request_id::text
                AND r.notes#>>'{worker_evidence,response_sha256}'=r.response_sha256
                AND r.notes#>'{worker_evidence,registered_scope_ids}'=jsonb_build_array(r.target)
                AND r.notes#>'{worker_evidence,dispatch_scope_ids}'=(SELECT jsonb_agg(
                    (s->>'occurrence_id')::bigint ORDER BY (s->>'occurrence_id')::bigint)
                    FROM jsonb_array_elements(r.etfiq_scope) s)
                AND r.recorded_at BETWEEN greatest(r.requested_at,r.event_recorded) AND r.finished_at
                AND r.status IN ('SAVED_VERIFIED','NO_NEW_DATA','FAILED')
                AND (r.status='FAILED' OR EXISTS (
                    SELECT 1 FROM public.decision_radar_occurrence_queue_v1(r.recorded_at) q
                    WHERE q.occurrence_id=r.target AND q.status='RESOLVED' AND q.success_receipt_id=r.receipt_id))
            ) AS valid_receipt
        FROM rows r LEFT JOIN public.decision_radar_source_occurrences o ON o.occurrence_id=r.target
    )
    SELECT count(*),count(*) FILTER(WHERE valid_receipt),
        coalesce(jsonb_agg(jsonb_build_object('receipt_id',receipt_id,'occurrence_id',target,
            'indicator_code',indicator_code,'source_date',source_date,'execution_id',execution_id,
            'status',status) ORDER BY target),'[]'::jsonb)
    INTO n,valid,result FROM checked;
    IF n<>valid OR n<>(SELECT count(DISTINCT j->>'occurrence_id') FROM jsonb_array_elements(result) j)
    THEN RAISE EXCEPTION 'ETFIQ_BATCH_RECEIPT_IDENTITY'; END IF;
    RETURN result;
END;
$function$;
REVOKE ALL ON FUNCTION investment_os_internal.br_etfiq_batch_receipts_v1(text)
    FROM PUBLIC, anon, authenticated, service_role;
