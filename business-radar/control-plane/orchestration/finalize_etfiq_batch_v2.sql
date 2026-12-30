-- TEST-only batch settlement for all terminal page outcomes.
CREATE OR REPLACE FUNCTION investment_os_internal.br_control_finalize_etfiq_batch_v1(p_run_key text)
RETURNS jsonb LANGUAGE plpgsql VOLATILE SECURITY INVOKER SET search_path=''
SET DateStyle='ISO, YMD' SET TimeZone='UTC'
AS $function$
DECLARE
    l record;
    scope jsonb;
    receipts jsonb;
    r jsonb;
    outcome jsonb;
    selected_ids bigint[];
    dispositions jsonb;
    missing int;
    n int;
    failures int;
    stamp timestamptz;
    final_status text;
BEGIN
    IF current_user<>'postgres' OR p_run_key IS NULL THEN RAISE EXCEPTION 'ETFIQ_BATCH_AUTHORITY'; END IF;
    PERFORM pg_advisory_xact_lock(hashtextextended('radar_runtime.etfiq_tick_v1',0));
    SELECT * INTO STRICT l FROM radar_runtime.etfiq_fetch_log WHERE run_key=p_run_key AND mode='DUE' FOR UPDATE;
    scope:=investment_os_internal.br_etfiq_batch_scope_v1(p_run_key);
    IF l.receipt_finalized_at IS NOT NULL THEN
        IF l.status NOT IN ('VERIFIED','PARTIAL','FAILED','SKIPPED')
            OR (scope->>'pending')::int<>0 OR l.finished_at IS NULL
        THEN RAISE EXCEPTION 'ETFIQ_BATCH_TERMINAL'; END IF;
        RETURN jsonb_build_object('status','ALREADY_FINALIZED','run_key',p_run_key,'batch_status',l.status);
    END IF;
    IF l.status<>'REQUESTED' THEN RAISE EXCEPTION 'ETFIQ_BATCH_STATE'; END IF;
    IF (scope->>'pending')::int<>0 THEN
        RETURN jsonb_build_object('status','NOT_FINALIZED','run_key',p_run_key,'scope',scope);
    END IF;
    stamp:=clock_timestamp();
    receipts:=investment_os_internal.br_etfiq_batch_receipts_v1(p_run_key,stamp);
    FOR r IN SELECT j FROM jsonb_array_elements(receipts) j WHERE j->>'status'='FAILED' LOOP
        outcome:=investment_os_internal.br_etfiq_record_page_failure_attempt_v1((r->>'receipt_id')::uuid);
        IF outcome->>'status' NOT IN ('RECORDED','ALREADY_RECORDED')
        THEN RAISE EXCEPTION 'ETFIQ_BATCH_ATTEMPT'; END IF;
    END LOOP;
    stamp:=clock_timestamp();
    SELECT array_agg((j->>'occurrence_id')::bigint ORDER BY (j->>'occurrence_id')::bigint),
        count(*),count(*) FILTER(WHERE j->>'status'='FAILED')
    INTO selected_ids,n,failures FROM jsonb_array_elements(receipts) j;
    WITH targets AS (
        SELECT o.occurrence_id,o.indicator_code,o.source_date,e.execution_id
        FROM investment_os_internal.br_control_execution_v1 e
        CROSS JOIN LATERAL jsonb_array_elements(e.etfiq_scope) s
        JOIN public.decision_radar_source_occurrences o ON o.occurrence_id=(s->>'occurrence_id')::bigint
            AND o.indicator_code=s->>'indicator_code' AND o.source_date=(s->>'source_date')::date
        WHERE e.etfiq_dispatch_key=p_run_key
    ), classified AS (
        SELECT t.occurrence_id,CASE WHEN r.j IS NOT NULL THEN r.j->>'status'
            WHEN q.status IN ('RESOLVED','BLOCKED','CANCELLED','SUPERSEDED','NOT_DUE','RETRY_WAIT','WEEKLY_REVIEW_WAIT')
            THEN q.status WHEN q.status IN ('DUE','RETRY_DUE','WEEKLY_REVIEW_DUE') AND EXISTS (
                SELECT 1 FROM jsonb_array_elements(receipts) z
                WHERE z->>'execution_id'=t.execution_id::text AND z->>'indicator_code'=t.indicator_code
                    AND (z->>'source_date')::date<>t.source_date)
            THEN 'DEFERRED_OTHER_VINTAGE' ELSE 'UNACCOUNTED' END AS disposition
        FROM targets t LEFT JOIN LATERAL (SELECT j FROM jsonb_array_elements(receipts) j
            WHERE (j->>'occurrence_id')::bigint=t.occurrence_id) r ON true
        LEFT JOIN public.decision_radar_occurrence_queue_v1(stamp) q USING(occurrence_id)
    )
    SELECT jsonb_agg(to_jsonb(c) ORDER BY occurrence_id),
        count(*) FILTER(WHERE disposition='UNACCOUNTED') INTO dispositions,missing FROM classified c;
    IF jsonb_array_length(dispositions) IS DISTINCT FROM cardinality(l.original_due_ids) OR missing<>0
        OR n NOT BETWEEN 0 AND 61 THEN RAISE EXCEPTION 'ETFIQ_BATCH_UNACCOUNTED'; END IF;
    final_status:=CASE WHEN n=0 THEN 'SKIPPED' WHEN failures=0 THEN 'VERIFIED'
        WHEN failures=n THEN 'FAILED' ELSE 'PARTIAL' END;
    UPDATE radar_runtime.etfiq_fetch_log SET status=final_status,finished_at=stamp,receipt_finalized_at=stamp,
        due_ids=coalesce(selected_ids,'{}'::bigint[]),
        page_results=jsonb_build_object('contract','P07_BATCH_DISPOSITION_V1',
            'dispositions',dispositions),detail='P07 event-bound page receipts; no source archive'
    WHERE run_key=p_run_key;
    RETURN jsonb_build_object('status','FINALIZED','run_key',p_run_key,'batch_status',final_status,
        'original_count',cardinality(l.original_due_ids),'receipts',n,'failures',failures);
END;
$function$;
REVOKE ALL ON FUNCTION investment_os_internal.br_control_finalize_etfiq_batch_v1(text)
    FROM PUBLIC, anon, authenticated, service_role;
