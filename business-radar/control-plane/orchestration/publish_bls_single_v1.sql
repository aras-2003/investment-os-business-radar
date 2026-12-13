-- One transaction for capture, seven fact references, three bound receipts and terminal execution.
CREATE FUNCTION investment_os_internal.br_control_publish_bls_single_v1(p_execution uuid)
RETURNS jsonb
LANGUAGE plpgsql
VOLATILE
SECURITY INVOKER
SET search_path = ''
AS $function$
DECLARE
    e investment_os_internal.br_control_execution_v1%ROWTYPE;
    ready jsonb;
    plan jsonb;
    raw_body text;
    capture uuid;
    code text;
    run_id text:='AUTO-BLS-SINGLE-'||p_execution;
    source_url constant text:='https://api.bls.gov/publicAPI/v1/timeseries/data/';
    provider constant text:='BLS Employment Situation HTML';
    observed timestamptz;
    inserted bigint[];
    matched bigint[];
    total_inserted integer:=0;
    receipt uuid;
    first_receipt uuid;
    bound jsonb;
    recorded timestamptz;
    receipt_status text;
BEGIN
    ready:=investment_os_internal.br_control_read_bls_single_v1(p_execution);
    IF ready->>'status' IS DISTINCT FROM 'READY' THEN RETURN ready; END IF;
    SELECT * INTO STRICT e FROM investment_os_internal.br_control_execution_v1 WHERE execution_id=p_execution;
    PERFORM pg_advisory_xact_lock(hashtextextended('decision_radar_ingest_macro_v1:BLS_EMP',0));
    LOCK TABLE public.market_indicators,public.market_source_candidates,
        public.market_observations IN SHARE ROW EXCLUSIVE MODE;
    LOCK TABLE public.decision_radar_source_occurrences IN SHARE MODE;
    ready:=investment_os_internal.br_control_read_bls_single_v1(p_execution);
    IF ready->>'status' IS DISTINCT FROM 'READY' THEN RETURN ready; END IF;
    IF EXISTS (SELECT 1 FROM public.decision_radar_ingestion_receipts WHERE run_key=run_id)
    THEN RAISE EXCEPTION 'BLS_PUBLISH_RECEIPT_EXISTS'; END IF;
    observed:=(ready->>'observed_at')::timestamptz;
    SELECT content INTO STRICT raw_body FROM net._http_response WHERE id=e.request_id;
    capture:=investment_os_internal.br_bronze_bls_capture_current_v1(
        convert_to(raw_body,'UTF8'),'application/json',observed,e.expected_period);
    plan:=investment_os_internal.br_silver_bls_plan_current_v1(
        capture,e.expected_period,e.release_reference,e.occurrence_ids,observed);
    IF plan->>'capture_sha256' IS DISTINCT FROM ready->>'api_sha256'
       OR (plan->>'retrieved_at')::timestamptz NOT BETWEEN e.requested_at AND observed
    THEN RAISE EXCEPTION 'BLS_PUBLISH_CAPTURE_BINDING'; END IF;
    observed:=(plan->>'retrieved_at')::timestamptz;
    FOR code IN SELECT DISTINCT x->>'code' FROM jsonb_array_elements(plan->'append_plan') x ORDER BY 1 LOOP
        IF EXISTS (SELECT 1 FROM jsonb_array_elements(plan->'append_plan') item
            WHERE item->>'code'=code AND item->>'action' NOT IN ('INSERT_FIRST','INSERT_REVISION','MATCH_EXISTING'))
        THEN RAISE EXCEPTION 'BLS_PUBLISH_ACTION'; END IF;
        SELECT coalesce(array_agg((item->>'previous_observation_id')::bigint),'{}'::bigint[]) INTO matched
        FROM jsonb_array_elements(plan->'append_plan') item
        WHERE item->>'code'=code AND item->>'action'='MATCH_EXISTING';
        WITH new_facts AS (
            INSERT INTO public.market_observations(indicator_code,observation_date,observed_value,
                source_provider,source_url,source_series_code,published_at,retrieved_at,revision_number,
                quality_status,quality_notes,metadata)
            SELECT code,(item->>'date')::date,(item->>'value')::numeric,provider,source_url,
                item->>'series',observed,observed,(item->>'revision_number')::integer,'VERIFIED',
                'BLS current API snapshot, first observed; original publication time not verified',
                (item-'code'-'date'-'value'-'series'-'action'-'revision_number')||jsonb_build_object(
                    'capture_id',capture,'capture_sha256',plan->>'capture_sha256','execution_id',e.execution_id,
                    'release_reference',e.release_reference,'timestamp_basis','FIRST_OBSERVED_AFTER_SCHEDULED_RELEASE',
                    'source_format','BLS_PUBLIC_API_V1','original_release_timestamp_unverified',true,
                    'point_in_time_certified',false,'capture_method','automated_bls_api_v1')
            FROM jsonb_array_elements(plan->'append_plan') item
            WHERE item->>'code'=code AND item->>'action' IN ('INSERT_FIRST','INSERT_REVISION')
            RETURNING observation_id
        ) SELECT coalesce(array_agg(observation_id),'{}'::bigint[]) INTO inserted FROM new_facts;
        receipt_status:=CASE WHEN cardinality(inserted)>0 THEN 'SAVED_VERIFIED' ELSE 'NO_NEW_DATA' END;
        INSERT INTO public.decision_radar_ingestion_receipts(run_key,indicator_code,source_provider,source_url,
            observation_ids,scoped_fact_ids,status,notes)
        VALUES(run_id,code,provider,source_url,inserted,'{}',receipt_status,
            jsonb_build_object('release_reference',e.release_reference,'capture_id',capture,
                'capture_sha256',plan->>'capture_sha256','matched_existing_ids',matched,
                'limitation','Current observed BLS response, no original publication time or historical vintage claim'))
        RETURNING receipt_id,notes,recorded_at INTO receipt,bound,recorded;
        IF bound->>'provenance_kind' IS DISTINCT FROM 'AUTOMATED_WORKER_BOUND'
           OR bound#>>'{worker_evidence,execution_id}' IS DISTINCT FROM e.execution_id::text
           OR EXISTS (SELECT 1 FROM unnest(inserted||matched) z
               WHERE public.decision_radar_global_input_valid_v1(z,recorded) IS DISTINCT FROM true)
        THEN RAISE EXCEPTION 'BLS_PUBLISH_NOT_BOUND'; END IF;
        total_inserted:=total_inserted+cardinality(inserted);
        first_receipt:=coalesce(first_receipt,receipt);
    END LOOP;
    IF first_receipt IS NULL OR (SELECT count(*) FROM public.decision_radar_ingestion_receipts
        WHERE run_key=run_id AND status IN ('SAVED_VERIFIED','NO_NEW_DATA'))<>3
       OR (SELECT count(*) FROM public.decision_radar_occurrence_queue_v1(clock_timestamp())
           WHERE occurrence_id=ANY(e.occurrence_ids) AND status='RESOLVED')<>3
    THEN RAISE EXCEPTION 'BLS_PUBLISH_NOT_RESOLVED'; END IF;
    UPDATE investment_os_internal.br_control_execution_v1
    SET state='SUCCEEDED',finished_at=clock_timestamp(),result_ref=first_receipt
    WHERE execution_id=e.execution_id AND state='REQUESTED';
    IF NOT FOUND THEN RAISE EXCEPTION 'BLS_PUBLISH_EXECUTION_CHANGED'; END IF;
    RETURN jsonb_build_object('status','SUCCEEDED','result_ref',first_receipt,
        'capture_id',capture,'facts',7,'inserted',total_inserted,'receipts',3);
EXCEPTION WHEN raise_exception OR data_exception OR unique_violation OR check_violation OR no_data_found THEN
    RETURN jsonb_build_object('status','ADAPTER_REJECTED');
END;
$function$;
REVOKE ALL ON FUNCTION investment_os_internal.br_control_publish_bls_single_v1(uuid)
    FROM PUBLIC, anon, authenticated, service_role;
