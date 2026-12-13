-- Candidate failure binder; only the private coordinator may emit a bound failure.
CREATE FUNCTION investment_os_internal.br_nbp_bind_pair_failure_v1()
RETURNS trigger
LANGUAGE plpgsql
VOLATILE
SECURITY INVOKER
SET search_path = ''
AS $function$
DECLARE
    e investment_os_internal.br_control_execution_v1%ROWTYPE;
    q record;
    checked jsonb;
    reason_code text;
    transport_status text;
BEGIN
    IF current_user<>'postgres'
       OR NEW.run_key !~ '^AUTO-NBP-PAIR-[0-9a-f-]{36}$'
       OR NEW.status IS DISTINCT FROM 'FAILED'
       OR NEW.indicator_code IS DISTINCT FROM 'DR_RAW_NBP_USDPLN_MID'
       OR NEW.source_provider IS DISTINCT FROM 'NBP official Table A HTML manual'
       OR NEW.source_url IS DISTINCT FROM 'https://nbp.pl/statystyka-i-sprawozdawczosc/kursy/tabela-a/'
       OR cardinality(NEW.observation_ids) IS DISTINCT FROM 0
       OR cardinality(NEW.scoped_fact_ids) IS DISTINCT FROM 0 THEN
        RAISE EXCEPTION 'NBP_PAIR_FAILURE_SHAPE';
    END IF;
    SELECT * INTO STRICT e FROM investment_os_internal.br_control_execution_v1
    WHERE execution_id=substring(NEW.run_key FROM 15)::uuid
      AND state='REQUESTED' AND process_id='B.NBP.CAPTURE.001'
      AND transport_kind='DIRECT_PAIR' FOR UPDATE;
    checked:=investment_os_internal.br_control_read_nbp_pair_v1(e.execution_id);
    transport_status:=checked->>'status';
    IF transport_status IN ('RESPONSE_EXPIRED','RESPONSE_INVALID') THEN
        reason_code:='SOURCE_UNAVAILABLE';
    ELSIF transport_status='READY' AND NEW.notes->>'terminal_reason'='ADAPTER_REJECTED' THEN
        -- Only the coordinator can assert the caught adapter exception. Not vendor evidence.
        reason_code:='DEPENDENCY_UNAVAILABLE';
    ELSE
        RAISE EXCEPTION 'NBP_PAIR_FAILURE_NOT_PROVEN';
    END IF;
    IF NEW.notes->>'reason' IS DISTINCT FROM reason_code
       OR NEW.notes->>'terminal_reason' IS DISTINCT FROM
          (CASE WHEN transport_status='READY' THEN 'ADAPTER_REJECTED' ELSE transport_status END)
       OR NEW.notes->'target_occurrence_ids' IS DISTINCT FROM jsonb_build_array(e.occurrence_id)
       OR EXISTS (SELECT 1 FROM public.decision_radar_ingestion_receipts
          WHERE run_key=NEW.run_key)
       OR EXISTS (SELECT 1 FROM public.market_observations
          WHERE metadata->>'pair_execution_id'=e.execution_id::text) THEN
        RAISE EXCEPTION 'NBP_PAIR_FAILURE_LINEAGE';
    END IF;
    SELECT * INTO STRICT q FROM public.decision_radar_occurrence_queue_v1(clock_timestamp())
    WHERE occurrence_id=e.occurrence_id AND source_group='NBP_FX'
      AND indicator_code=NEW.indicator_code AND source_provider=NEW.source_provider
      AND status IN ('DUE','RETRY_DUE') AND next_check_at<=clock_timestamp()
      AND expected_dates=ARRAY[e.expected_date] AND source_date=e.expected_date;
    NEW.recorded_at:=clock_timestamp();
    -- Replace, do not trust caller-supplied evidence fields.
    NEW.notes:=jsonb_build_object('reason',reason_code,
        'terminal_reason',NEW.notes->>'terminal_reason',
        'target_occurrence_ids',jsonb_build_array(e.occurrence_id),
        'provenance_kind','AUTOMATED_WORKER_BOUND',
        'worker_evidence',jsonb_build_object('contract','worker_receipt_provenance_v2',
            'worker','NBP_PAIR','source_group','NBP_FX','run_key',NEW.run_key,
            'execution_id',e.execution_id,'registered_scope_ids',jsonb_build_array(e.occurrence_id),
            'dispatch_scope_ids',jsonb_build_array(e.occurrence_id),
            'request_ids',jsonb_build_array(e.request_id,e.secondary_request_id),
            'transport_state',transport_status,'binding','SHARED_EXECUTION_AND_RESPONSE_METADATA'),
        'limitation','Internal transport or adapter failure; no observations published.');
    RETURN NEW;
END;
$function$;
REVOKE ALL ON FUNCTION investment_os_internal.br_nbp_bind_pair_failure_v1()
    FROM PUBLIC, anon, authenticated, service_role;
