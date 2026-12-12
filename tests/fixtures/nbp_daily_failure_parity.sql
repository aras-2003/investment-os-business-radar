DO $test$
DECLARE
    e uuid;
    t timestamptz:=clock_timestamp();
    d date;
    result jsonb;
    prior_count bigint;
BEGIN
    SELECT source_date INTO STRICT d FROM public.ci_nbp_occurrence;
    UPDATE public.ci_nbp_occurrence SET status='DUE';
    SELECT count(*) INTO prior_count FROM public.market_observations;
    INSERT INTO investment_os_internal.br_control_execution_v1 (
        process_id,slot_at,request_id,secondary_request_id,response_role,secondary_response_role,
        transport_kind,expected_date,occurrence_id,requested_at,expires_at
    ) VALUES ('B.NBP.CAPTURE.001',t-interval '20 minutes',910001,910002,'API','HTML','DIRECT_PAIR',
        d,100,t-interval '20 minutes',t-interval '10 minutes') RETURNING execution_id INTO e;
    result:=investment_os_internal.br_control_finish_nbp_pair_v1(e);
    IF result->>'status'<>'FAILED' OR result->>'reason'<>'RESPONSE_EXPIRED'
       OR (SELECT count(*) FROM public.decision_radar_occurrence_attempts)<>1
       OR NOT EXISTS (SELECT 1 FROM public.decision_radar_ingestion_receipts
           WHERE receipt_id=(result->>'failure_receipt_id')::uuid AND status='FAILED'
             AND cardinality(observation_ids)=0 AND notes->>'provenance_kind'='AUTOMATED_WORKER_BOUND')
    THEN RAISE EXCEPTION 'FAILURE_EXPIRY_ACCOUNTING'; END IF;
    result:=investment_os_internal.br_control_finish_nbp_pair_v1(e);
    IF result->>'status'<>'FAILED' OR (SELECT count(*) FROM public.decision_radar_occurrence_attempts)<>1
    THEN RAISE EXCEPTION 'FAILURE_REPLAY'; END IF;
    INSERT INTO investment_os_internal.br_control_execution_v1 (
        process_id,slot_at,request_id,secondary_request_id,response_role,secondary_response_role,
        transport_kind,expected_date,occurrence_id,requested_at,expires_at
    ) VALUES ('B.NBP.CAPTURE.001',t-interval '1 minute',910003,910004,'API','HTML','DIRECT_PAIR',
        d,100,t-interval '1 minute',t+interval '9 minutes') RETURNING execution_id INTO e;
    result:=investment_os_internal.br_control_finish_nbp_pair_v1(e);
    IF result->>'status'<>'PENDING' THEN RAISE EXCEPTION 'FAILURE_PENDING'; END IF;
    INSERT INTO net._http_response VALUES (910003,500,'application/json',false,NULL,t,'{}'),
        (910004,200,'text/html',false,NULL,t,'<html/>');
    result:=investment_os_internal.br_control_finish_nbp_pair_v1(e);
    IF result->>'status'<>'FAILED' OR result->>'reason'<>'RESPONSE_INVALID'
       OR (SELECT count(*) FROM public.decision_radar_occurrence_attempts)<>2
    THEN RAISE EXCEPTION 'FAILURE_TRANSPORT_ACCOUNTING'; END IF;
    INSERT INTO investment_os_internal.br_control_execution_v1 (
        process_id,slot_at,request_id,secondary_request_id,response_role,secondary_response_role,
        transport_kind,expected_date,occurrence_id,requested_at,expires_at
    ) VALUES ('B.NBP.CAPTURE.001',t-interval '2 minutes',910005,910006,'API','HTML','DIRECT_PAIR',
        d,100,t-interval '2 minutes',t+interval '8 minutes') RETURNING execution_id INTO e;
    UPDATE vault.decrypted_secrets SET decrypted_secret=jsonb_set(
        decrypted_secret::jsonb,'{approved}','false'::jsonb)::text;
    result:=investment_os_internal.br_control_finish_nbp_pair_v1(e);
    IF result->>'status'<>'FAILED' OR result->>'reason'<>'AUTHORIZATION_REVOKED'
       OR (SELECT count(*) FROM public.decision_radar_occurrence_attempts)<>2
       OR (SELECT count(*) FROM public.market_observations)<>prior_count
       OR (SELECT count(*) FROM investment_os_internal.br_bronze_capture_v1)<>2
    THEN RAISE EXCEPTION 'FAILURE_REVOKED_NO_SIDE_EFFECT'; END IF;
END
$test$;
