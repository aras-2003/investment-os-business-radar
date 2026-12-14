-- TEST-only event-bound batch audit projection; not a replacement for legacy audit by itself.
CREATE FUNCTION investment_os_internal.br_etfiq_batch_audit_v1(p_run_key text,p_as_of timestamptz)
RETURNS jsonb LANGUAGE plpgsql STABLE SECURITY INVOKER SET search_path=''
SET DateStyle='ISO, YMD' SET TimeZone='UTC'
AS $function$
DECLARE
    l record;
    scope jsonb;
    receipts jsonb;
    dispositions jsonb;
    counts record;
    expected_status text;
BEGIN
    IF p_as_of IS NULL OR NOT isfinite(p_as_of) THEN RAISE EXCEPTION 'ETFIQ_AUDIT_CUTOFF'; END IF;
    SELECT * INTO STRICT l FROM radar_runtime.etfiq_fetch_log WHERE run_key=p_run_key AND mode='DUE';
    IF l.dispatched_at IS NULL OR NOT isfinite(l.dispatched_at) OR l.dispatched_at>p_as_of
        OR EXISTS(SELECT 1 FROM investment_os_internal.br_control_execution_v1 e
            WHERE e.etfiq_dispatch_key=p_run_key AND (e.requested_at>p_as_of
                OR (e.finished_at IS NOT NULL AND (NOT isfinite(e.finished_at) OR e.finished_at>p_as_of))))
    THEN RAISE EXCEPTION 'ETFIQ_AUDIT_CUTOFF'; END IF;
    scope:=investment_os_internal.br_etfiq_batch_scope_v1(p_run_key);
    IF l.status='REQUESTED' AND l.receipt_finalized_at IS NULL THEN
        RETURN jsonb_build_object('status','PENDING','run_key',p_run_key,'scope',scope);
    END IF;
    IF l.status NOT IN ('VERIFIED','PARTIAL','FAILED','SKIPPED')
        OR l.finished_at IS NULL OR l.receipt_finalized_at IS DISTINCT FROM l.finished_at
        OR l.finished_at>p_as_of OR (scope->>'pending')::int<>0
        OR l.page_results->>'contract' IS DISTINCT FROM 'P07_BATCH_DISPOSITION_V1'
        OR jsonb_typeof(l.page_results->'dispositions') IS DISTINCT FROM 'array'
    THEN RAISE EXCEPTION 'ETFIQ_AUDIT_MARKER'; END IF;
    receipts:=investment_os_internal.br_etfiq_batch_receipts_v1(p_run_key,p_as_of);
    dispositions:=l.page_results->'dispositions';
    IF (SELECT jsonb_agg((d->>'occurrence_id')::bigint ORDER BY (d->>'occurrence_id')::bigint)
        FROM jsonb_array_elements(dispositions) d) IS DISTINCT FROM scope->'original_ids'
        OR EXISTS(SELECT 1 FROM jsonb_array_elements(dispositions) d
            LEFT JOIN LATERAL (SELECT r FROM jsonb_array_elements(receipts) r
                WHERE r->>'occurrence_id'=d->>'occurrence_id') x ON true
            WHERE (x.r IS NOT NULL AND d->>'disposition' IS DISTINCT FROM x.r->>'status')
                OR (x.r IS NULL AND (d->>'disposition' IS NULL OR d->>'disposition' NOT IN
                    ('RESOLVED','BLOCKED','CANCELLED','SUPERSEDED','NOT_DUE','RETRY_WAIT',
                     'WEEKLY_REVIEW_WAIT','DEFERRED_OTHER_VINTAGE'))))
        OR EXISTS(SELECT 1 FROM jsonb_array_elements(receipts) r
            WHERE NOT dispositions @> jsonb_build_array(jsonb_build_object(
                'occurrence_id',r->'occurrence_id','disposition',r->'status')))
        OR coalesce(l.due_ids,'{}'::bigint[]) IS DISTINCT FROM ARRAY(
            SELECT (r->>'occurrence_id')::bigint FROM jsonb_array_elements(receipts) r
            ORDER BY (r->>'occurrence_id')::bigint)
    THEN RAISE EXCEPTION 'ETFIQ_AUDIT_DISPOSITIONS'; END IF;
    SELECT count(*) AS n,count(*) FILTER(WHERE r->>'status'='FAILED') AS failed,
        count(*) FILTER(WHERE r->>'status'='SAVED_VERIFIED') AS saved,
        count(*) FILTER(WHERE r->>'status'='NO_NEW_DATA') AS no_new,
        max((r->>'source_date')::date) FILTER(WHERE r->>'status' IN ('SAVED_VERIFIED','NO_NEW_DATA')) AS data_date
    INTO counts FROM jsonb_array_elements(receipts) r;
    expected_status:=CASE WHEN counts.n=0 THEN 'SKIPPED' WHEN counts.failed=0 THEN 'VERIFIED'
        WHEN counts.failed=counts.n THEN 'FAILED' ELSE 'PARTIAL' END;
    IF expected_status IS DISTINCT FROM l.status THEN RAISE EXCEPTION 'ETFIQ_AUDIT_STATUS'; END IF;
    RETURN jsonb_build_object('status','OBSERVED_INTERNAL_EVIDENCE','run_key',p_run_key,
        'batch_status',l.status,'receipt_finalized_at',l.receipt_finalized_at,
        'original_count',jsonb_array_length(dispositions),'receipts',counts.n,'valid_bindings',counts.n,
        'saved',counts.saved,'no_new',counts.no_new,'failed',counts.failed,'data_date',counts.data_date,
        'receipt_ids',(SELECT coalesce(jsonb_agg(r->'receipt_id' ORDER BY r->>'receipt_id'),'[]'::jsonb)
            FROM jsonb_array_elements(receipts) r));
END;
$function$;
REVOKE ALL ON FUNCTION investment_os_internal.br_etfiq_batch_audit_v1(text,timestamptz)
    FROM PUBLIC, anon, authenticated, service_role;
