-- Bind a failed BLS request to one of the three exact due occurrences; no fact claims.
CREATE FUNCTION investment_os_internal.br_bls_bind_single_failure_v1()
RETURNS trigger
LANGUAGE plpgsql
VOLATILE
SECURITY INVOKER
SET search_path = ''
AS $function$
DECLARE
    e investment_os_internal.br_control_execution_v1%ROWTYPE;
    q record;
    transport text;
    reason_code text;
    terminal_reason text;
    checked jsonb;
BEGIN
    IF current_user<>'postgres' OR NEW.run_key !~ '^AUTO-BLS-SINGLE-[0-9a-f-]{36}$'
       OR NEW.status IS DISTINCT FROM 'FAILED'
       OR NEW.source_provider IS DISTINCT FROM 'BLS Employment Situation HTML'
       OR NEW.source_url IS DISTINCT FROM 'https://api.bls.gov/publicAPI/v1/timeseries/data/'
       OR cardinality(NEW.observation_ids) IS DISTINCT FROM 0
       OR cardinality(NEW.scoped_fact_ids) IS DISTINCT FROM 0
    THEN RAISE EXCEPTION 'BLS_FAILURE_SHAPE'; END IF;
    SELECT * INTO STRICT e FROM investment_os_internal.br_control_execution_v1
    WHERE execution_id=substring(NEW.run_key FROM 17)::uuid AND state='REQUESTED'
      AND process_id='B.BLS.CAPTURE.001' AND transport_kind='DIRECT_SINGLE' FOR UPDATE;
    checked:=investment_os_internal.br_control_read_bls_single_v1(e.execution_id);
    transport:=checked->>'status';
    terminal_reason:=NEW.notes->>'terminal_reason';
    IF transport IN ('RESPONSE_EXPIRED','RESPONSE_INVALID') AND terminal_reason=transport THEN
        reason_code:='SOURCE_UNAVAILABLE';
    ELSIF transport='READY' AND terminal_reason='ADAPTER_REJECTED' THEN
        reason_code:='DEPENDENCY_UNAVAILABLE';
    ELSE RAISE EXCEPTION 'BLS_FAILURE_NOT_PROVEN'; END IF;
    SELECT * INTO STRICT q FROM public.decision_radar_occurrence_queue_v1(clock_timestamp())
    WHERE occurrence_id=ANY(e.occurrence_ids) AND source_group='BLS_EMP'
      AND indicator_code=NEW.indicator_code AND source_provider=NEW.source_provider
      AND source_date=e.expected_date AND status IN ('DUE','RETRY_DUE') AND next_check_at<=clock_timestamp();
    IF NEW.notes->>'reason' IS DISTINCT FROM reason_code
       OR NEW.notes->'target_occurrence_ids' IS DISTINCT FROM jsonb_build_array(q.occurrence_id)
       OR EXISTS (SELECT 1 FROM public.decision_radar_ingestion_receipts
          WHERE run_key=NEW.run_key AND (status<>'FAILED' OR indicator_code=NEW.indicator_code))
       OR EXISTS (SELECT 1 FROM public.market_observations
          WHERE metadata->>'execution_id'=e.execution_id::text)
    THEN RAISE EXCEPTION 'BLS_FAILURE_LINEAGE'; END IF;
    NEW.recorded_at:=clock_timestamp();
    NEW.notes:=jsonb_build_object('reason',reason_code,'terminal_reason',terminal_reason,
        'target_occurrence_ids',jsonb_build_array(q.occurrence_id),
        'provenance_kind','AUTOMATED_WORKER_BOUND',
        'worker_evidence',jsonb_build_object('contract','worker_receipt_provenance_v2',
            'worker','BLS_SINGLE','source_group','BLS_EMP','run_key',NEW.run_key,
            'execution_id',e.execution_id,'registered_scope_ids',jsonb_build_array(q.occurrence_id),
            'dispatch_scope_ids',e.occurrence_ids,'request_id',e.request_id,
            'transport_state',transport,'binding','SHARED_EXECUTION_AND_RESPONSE_METADATA'),
        'limitation','Internal transport or adapter failure; no observations published.');
    RETURN NEW;
END;
$function$;
REVOKE ALL ON FUNCTION investment_os_internal.br_bls_bind_single_failure_v1()
    FROM PUBLIC, anon, authenticated, service_role;
