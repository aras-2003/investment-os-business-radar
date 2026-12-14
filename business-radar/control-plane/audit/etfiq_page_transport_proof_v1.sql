-- TEST-only proof of page receipt's actual terminal execution and source evidence.
CREATE FUNCTION investment_os_internal.br_etfiq_page_transport_proof_v1(p_receipt_id uuid,p_as_of timestamptz)
RETURNS boolean LANGUAGE plpgsql STABLE SECURITY INVOKER SET search_path=''
AS $function$
BEGIN
    RETURN EXISTS(
        SELECT 1 FROM public.decision_radar_ingestion_receipts r
        JOIN investment_os_internal.br_control_execution_v1 e ON r.run_key='AUTO-ETFIQ-PAGE-'||e.execution_id
        JOIN radar_runtime.etfiq_fetch_log l ON l.run_key=e.etfiq_dispatch_key AND l.mode='DUE'
        WHERE r.receipt_id=p_receipt_id AND e.transport_kind='DIRECT_ETFIQ_PAGE'
            AND p_as_of IS NOT NULL AND isfinite(p_as_of) AND e.finished_at<=p_as_of
            AND l.slot_at=e.slot_at AND l.dispatched_at=e.requested_at
            AND l.requests @> jsonb_build_array(jsonb_build_object('request_id',e.request_id,'url',r.source_url))
            AND r.notes#>>'{worker_evidence,request_id}'=e.request_id::text
            AND r.notes#>>'{worker_evidence,execution_id}'=e.execution_id::text
            AND r.recorded_at>=e.requested_at AND r.recorded_at<=p_as_of
            AND (
                (e.state='SUCCEEDED' AND r.recorded_at<=e.finished_at
                    AND r.notes#>>'{worker_evidence,binding}'='SHARED_EXECUTION_AND_COMPUTED_RETRIEVAL_EVENT'
                    AND EXISTS(SELECT 1 FROM investment_os_internal.br_bronze_retrieval_event_v1 v
                        JOIN investment_os_internal.br_bronze_capture_v1 c USING(capture_id)
                        WHERE v.execution_id=e.execution_id AND v.control_request_id=e.request_id
                            AND v.capture_id=e.result_ref AND c.source_url=r.source_url
                            AND c.source_profile='ETFIQ_COMPUTED_PAGE_V1'
                            AND v.response_hash_basis='DECODED_HTTP_TEXT_UTF8' AND v.recorded_at<=r.recorded_at
                            AND r.notes#>>'{worker_evidence,capture_id}'=v.capture_id::text
                            AND r.notes#>>'{worker_evidence,response_sha256}'=v.response_sha256))
                OR (e.state='FAILED' AND r.status='FAILED' AND r.recorded_at>=e.finished_at
                    AND e.reason IN ('RESPONSE_EXPIRED','RESPONSE_INVALID','ADAPTER_REJECTED')
                    AND r.notes#>>'{worker_evidence,binding}'='SHARED_EXECUTION_TERMINAL_FAILURE'
                    AND r.notes#>>'{worker_evidence,terminal_reason}'=e.reason
                    AND r.notes->>'reason'=CASE WHEN e.reason='ADAPTER_REJECTED'
                        THEN 'INVALID_SCHEMA' ELSE 'SOURCE_UNAVAILABLE' END
                    AND NOT (r.notes->'worker_evidence' ?| ARRAY['capture_id','response_sha256'])
                    AND NOT (r.notes ? 'lineage')
                    AND NOT EXISTS(SELECT 1 FROM investment_os_internal.br_bronze_retrieval_event_v1 v
                        WHERE v.execution_id=e.execution_id))
            )
    );
END;
$function$;
REVOKE ALL ON FUNCTION investment_os_internal.br_etfiq_page_transport_proof_v1(uuid,timestamptz)
    FROM PUBLIC, anon, authenticated, service_role;
