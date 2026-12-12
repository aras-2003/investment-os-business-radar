-- Candidate for the new, disjoint AUTO-NBP-PAIR route; not installed on live receipts.
CREATE FUNCTION investment_os_internal.br_nbp_bind_pair_receipt_v1()
RETURNS trigger
LANGUAGE plpgsql
VOLATILE
SECURITY INVOKER
SET search_path = ''
AS $function$
DECLARE
    e uuid;
    ready jsonb;
    a investment_os_internal.br_bronze_capture_v1%ROWTYPE;
    h investment_os_internal.br_bronze_capture_v1%ROWTYPE;
    o public.market_observations%ROWTYPE;
    parsed jsonb;
    f record;
    expected_provider text;
    expected_url text;
    scopes jsonb;
BEGIN
    IF current_user<>'postgres'
       OR NEW.run_key !~ '^AUTO-NBP-PAIR-[0-9a-f-]{36}$'
       OR NEW.status IS DISTINCT FROM 'SAVED_VERIFIED'
       OR cardinality(NEW.observation_ids) IS DISTINCT FROM 1
       OR cardinality(NEW.scoped_fact_ids) IS DISTINCT FROM 0 THEN
        RAISE EXCEPTION 'NBP_PAIR_RECEIPT_SHAPE';
    END IF;
    e:=substring(NEW.run_key FROM 15)::uuid;
    ready:=investment_os_internal.br_control_read_nbp_pair_v1(e);
    IF ready->>'status' IS DISTINCT FROM 'READY' THEN
        RAISE EXCEPTION 'NBP_PAIR_RECEIPT_EXECUTION';
    END IF;
    SELECT * INTO STRICT a FROM investment_os_internal.br_bronze_capture_v1
    WHERE capture_id=(NEW.notes->>'api_capture_id')::uuid
      AND source_profile='NBP_FX_DAILY_API_V1' AND body_sha256=ready->>'api_sha256';
    SELECT * INTO STRICT h FROM investment_os_internal.br_bronze_capture_v1
    WHERE capture_id=(NEW.notes->>'html_capture_id')::uuid
      AND source_profile='NBP_FX_DAILY_HTML_V1' AND body_sha256=ready->>'html_sha256';
    parsed:=investment_os_internal.br_nbp_parse_daily_pair_v1(
        convert_from(a.body,'UTF8'),convert_from(h.body,'UTF8'),(ready->>'expected_date')::date);
    SELECT * INTO STRICT f FROM jsonb_to_recordset(parsed->'facts')
        AS x(indicator_code text,value numeric,unit text)
    WHERE indicator_code=NEW.indicator_code;
    SELECT * INTO STRICT o FROM public.market_observations
    WHERE observation_id=NEW.observation_ids[1];
    IF NEW.indicator_code='DR_RAW_NBP_USDPLN_MID' THEN
        expected_provider:='NBP official Table A HTML manual';
        expected_url:=h.source_url;
        scopes:=jsonb_build_array((ready->>'occurrence_id')::bigint);
    ELSE
        expected_provider:='NBP official Table A API + HTML daily';
        expected_url:=a.source_url;
        scopes:='[]'::jsonb;
    END IF;
    IF NEW.source_provider IS DISTINCT FROM expected_provider
       OR NEW.source_url IS DISTINCT FROM expected_url
       OR NEW.notes->>'release_reference' IS DISTINCT FROM parsed->>'table_number'
       OR o.indicator_code IS DISTINCT FROM NEW.indicator_code
       OR o.observation_date IS DISTINCT FROM (ready->>'expected_date')::date
       OR o.observed_value IS DISTINCT FROM f.value OR o.quality_status IS DISTINCT FROM 'VERIFIED'
       OR o.source_provider IS DISTINCT FROM expected_provider OR o.source_url IS DISTINCT FROM expected_url
       OR o.metadata->>'pair_execution_id' IS DISTINCT FROM e::text
       OR o.metadata->>'unit' IS DISTINCT FROM f.unit
       OR o.metadata->>'release_reference' IS DISTINCT FROM parsed->>'table_number'
       OR o.metadata->>'api_capture_id' IS DISTINCT FROM a.capture_id::text
       OR o.metadata->>'html_capture_id' IS DISTINCT FROM h.capture_id::text
       OR o.metadata->>'api_sha256' IS DISTINCT FROM a.body_sha256
       OR o.metadata->>'html_sha256' IS DISTINCT FROM h.body_sha256
       OR o.retrieved_at IS DISTINCT FROM greatest(a.retrieved_at,h.retrieved_at)
       OR o.published_at IS NOT NULL OR o.metadata->>'point_in_time_certified' IS DISTINCT FROM 'false'
       OR a.retrieved_at>(ready->>'observed_at')::timestamptz
       OR h.retrieved_at>(ready->>'observed_at')::timestamptz THEN
        RAISE EXCEPTION 'NBP_PAIR_RECEIPT_LINEAGE';
    END IF;
    NEW.recorded_at:=clock_timestamp();
    NEW.notes:=NEW.notes||jsonb_build_object(
        'provenance_kind','AUTOMATED_WORKER_BOUND',
        'worker_evidence',jsonb_build_object(
            'contract','worker_receipt_provenance_v2',
            'worker','NBP_PAIR','source_group','NBP_FX','run_key',NEW.run_key,
            'execution_id',e,'registered_scope_ids',scopes,'dispatch_scope_ids',scopes,
            'parent_occurrence_id',(ready->>'occurrence_id')::bigint,
            'api_capture_id',a.capture_id,'html_capture_id',h.capture_id,
            'api_sha256',a.body_sha256,'html_sha256',h.body_sha256,
            'binding','SHARED_EXECUTION_AND_BRONZE_DECODED_BODY'));
    RETURN NEW;
END;
$function$;
REVOKE ALL ON FUNCTION investment_os_internal.br_nbp_bind_pair_receipt_v1()
    FROM PUBLIC, anon, authenticated, service_role;
