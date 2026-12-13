-- Private success receipt: exact source, immutable execution, decoded Bronze and seven-fact scope.
CREATE FUNCTION investment_os_internal.br_bls_bind_single_receipt_v1()
RETURNS trigger
LANGUAGE plpgsql
VOLATILE
SECURITY INVOKER
SET search_path = ''
AS $function$
DECLARE
    e investment_os_internal.br_control_execution_v1%ROWTYPE;
    b investment_os_internal.br_bronze_capture_v1%ROWTYPE;
    a net._http_response%ROWTYPE;
    o public.decision_radar_source_occurrences%ROWTYPE;
    cfg jsonb;
    parsed jsonb;
    matched bigint[];
    refs bigint[];
    obs public.market_observations%ROWTYPE;
    item jsonb;
    stamp timestamptz:=clock_timestamp();
    ref_id bigint;
BEGIN
    IF current_user<>'postgres' OR NEW.run_key !~ '^AUTO-BLS-SINGLE-[0-9a-f-]{36}$'
       OR NEW.status NOT IN ('SAVED_VERIFIED','NO_NEW_DATA')
       OR NEW.source_provider IS DISTINCT FROM 'BLS Employment Situation HTML'
       OR NEW.source_url IS DISTINCT FROM 'https://api.bls.gov/publicAPI/v1/timeseries/data/'
       OR cardinality(NEW.scoped_fact_ids) IS DISTINCT FROM 0
       OR jsonb_typeof(NEW.notes->'matched_existing_ids') IS DISTINCT FROM 'array'
       OR NEW.notes ? 'matched_existing_id' THEN RAISE EXCEPTION 'BLS_RECEIPT_SHAPE'; END IF;
    SELECT * INTO STRICT e FROM investment_os_internal.br_control_execution_v1
    WHERE execution_id=substring(NEW.run_key FROM 17)::uuid FOR UPDATE;
    IF e.process_id<>'B.BLS.CAPTURE.001' OR e.transport_kind<>'DIRECT_SINGLE'
       OR e.state<>'REQUESTED' OR stamp>=e.expires_at
       OR NEW.notes->>'release_reference' IS DISTINCT FROM e.release_reference
    THEN RAISE EXCEPTION 'BLS_RECEIPT_EXECUTION'; END IF;
    SELECT decrypted_secret::jsonb INTO STRICT cfg FROM vault.decrypted_secrets
    WHERE name='br_control_bls_current_route_v1';
    IF cfg->>'process_id' IS DISTINCT FROM e.process_id OR cfg->>'transport_kind' IS DISTINCT FROM 'DIRECT_SINGLE'
       OR cfg->'approved' IS DISTINCT FROM 'true'::jsonb THEN RAISE EXCEPTION 'BLS_RECEIPT_AUTHORITY'; END IF;
    SELECT * INTO STRICT o FROM public.decision_radar_source_occurrences
    WHERE occurrence_id=ANY(e.occurrence_ids) AND indicator_code=NEW.indicator_code
      AND source_group='BLS_EMP' AND source_date=e.expected_date
      AND source_provider=NEW.source_provider AND expected_dates=ARRAY[e.expected_period]
      AND expected_release_reference=e.release_reference AND scope_kind='GLOBAL'
      AND timing_basis='OFFICIAL_SCHEDULE' AND greatest(registered_at,ready_after,first_slot)<=e.requested_at;
    IF NOT EXISTS (SELECT 1 FROM public.market_source_candidates c JOIN public.market_indicators i USING(indicator_code)
        WHERE c.indicator_code=o.indicator_code AND c.provider=o.source_provider
          AND c.automation_status='APPROVED' AND c.access_cost_pln=0 AND i.is_enabled
          AND c.restriction_note LIKE '%BLS_API_V1_AUTO_20261205%')
       OR NOT EXISTS (SELECT 1 FROM public.decision_radar_occurrence_queue_v1(stamp) q
           WHERE q.occurrence_id=o.occurrence_id AND q.status IN ('DUE','RETRY_DUE') AND q.next_check_at<=stamp)
    THEN RAISE EXCEPTION 'BLS_RECEIPT_SCOPE'; END IF;
    SELECT * INTO STRICT b FROM investment_os_internal.br_bronze_capture_v1
    WHERE capture_id=(NEW.notes->>'capture_id')::uuid;
    SELECT * INTO STRICT a FROM net._http_response WHERE id=e.request_id;
    IF a.status_code IS DISTINCT FROM 200 OR a.timed_out IS DISTINCT FROM false OR a.error_msg IS NOT NULL
       OR lower(split_part(a.content_type,';',1)) IS DISTINCT FROM 'application/json'
       OR a.created NOT BETWEEN e.requested_at AND stamp
       OR b.source_profile IS DISTINCT FROM 'BLS_EMP_CURRENT_V1'
       OR b.source_url IS DISTINCT FROM NEW.source_url OR b.media_type IS DISTINCT FROM 'application/json'
       OR b.parser_version IS DISTINCT FROM '1.0.0' OR b.retrieved_at NOT BETWEEN e.requested_at AND stamp
       OR b.body IS DISTINCT FROM convert_to(a.content,'UTF8')
       OR b.body_sha256 IS DISTINCT FROM encode(sha256(b.body),'hex')
       OR NEW.notes->>'capture_sha256' IS DISTINCT FROM b.body_sha256
    THEN RAISE EXCEPTION 'BLS_RECEIPT_CAPTURE'; END IF;
    parsed:=investment_os_internal.br_bronze_bls_parse_current_v1(convert_from(b.body,'UTF8'),e.expected_period);
    matched:=ARRAY(SELECT x::bigint FROM jsonb_array_elements_text(NEW.notes->'matched_existing_ids') x);
    refs:=NEW.observation_ids||matched;
    IF cardinality(refs) IS DISTINCT FROM (CASE WHEN NEW.indicator_code='DR_RAW_UNEMP_RATE' THEN 1 ELSE 3 END)
       OR array_position(refs,NULL) IS NOT NULL
       OR (SELECT count(DISTINCT x) FROM unnest(refs) x)<>cardinality(refs)
       OR (NEW.status='SAVED_VERIFIED' AND cardinality(NEW.observation_ids)=0)
       OR (NEW.status='NO_NEW_DATA' AND cardinality(NEW.observation_ids)<>0)
       OR (SELECT count(DISTINCT observation_date) FROM public.market_observations WHERE observation_id=ANY(refs))
          <>cardinality(refs) THEN RAISE EXCEPTION 'BLS_RECEIPT_FACT_SCOPE'; END IF;
    FOR ref_id IN SELECT unnest(refs) LOOP
        SELECT * INTO STRICT obs FROM public.market_observations WHERE observation_id=ref_id;
        SELECT x INTO STRICT item FROM jsonb_array_elements(parsed) x
        WHERE x->>'code'=NEW.indicator_code AND (x->>'date')::date=obs.observation_date;
        IF obs.indicator_code IS DISTINCT FROM NEW.indicator_code
           OR obs.source_provider IS DISTINCT FROM NEW.source_provider
           OR obs.source_series_code IS DISTINCT FROM item->>'series'
           OR obs.metadata->>'unit' IS DISTINCT FROM item->>'unit'
           OR obs.quality_status IS DISTINCT FROM 'VERIFIED'
           OR obs.observed_value IS DISTINCT FROM (item->>'value')::numeric
           OR obs.retrieved_at>b.retrieved_at THEN RAISE EXCEPTION 'BLS_RECEIPT_VALUE'; END IF;
        IF ref_id=ANY(NEW.observation_ids) AND (
            obs.retrieved_at IS DISTINCT FROM b.retrieved_at OR obs.published_at IS DISTINCT FROM b.retrieved_at
               OR obs.source_url IS DISTINCT FROM NEW.source_url
               OR obs.metadata->>'capture_id' IS DISTINCT FROM b.capture_id::text
               OR obs.metadata->>'capture_sha256' IS DISTINCT FROM b.body_sha256
               OR obs.metadata->>'execution_id' IS DISTINCT FROM e.execution_id::text
               OR obs.metadata->>'release_reference' IS DISTINCT FROM e.release_reference
               OR obs.metadata->>'point_in_time_certified' IS DISTINCT FROM 'false'
        ) THEN RAISE EXCEPTION 'BLS_RECEIPT_LINEAGE';
        ELSIF NOT (ref_id=ANY(NEW.observation_ids))
            AND public.decision_radar_global_input_valid_v1(ref_id,b.retrieved_at) IS DISTINCT FROM true THEN
            RAISE EXCEPTION 'BLS_RECEIPT_PRIOR';
        END IF;
    END LOOP;
    NEW.recorded_at:=stamp;
    NEW.notes:=NEW.notes||jsonb_build_object('provenance_kind','AUTOMATED_WORKER_BOUND',
        'worker_evidence',jsonb_build_object('contract','worker_receipt_provenance_v2',
            'worker','BLS_SINGLE','source_group','BLS_EMP','run_key',NEW.run_key,'execution_id',e.execution_id,
            'registered_scope_ids',jsonb_build_array(o.occurrence_id),'dispatch_scope_ids',e.occurrence_ids,
            'request_id',e.request_id,'capture_id',b.capture_id,'capture_sha256',b.body_sha256,
            'binding','SHARED_EXECUTION_AND_BRONZE_DECODED_BODY'));
    RETURN NEW;
END;
$function$;
REVOKE ALL ON FUNCTION investment_os_internal.br_bls_bind_single_receipt_v1()
    FROM PUBLIC, anon, authenticated, service_role;
