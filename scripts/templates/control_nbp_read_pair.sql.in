-- Private candidate: lock the shared execution and inspect only its bound HTTP pair.
CREATE FUNCTION investment_os_internal.br_control_read_nbp_pair_v1(p_execution_id uuid)
RETURNS jsonb
LANGUAGE plpgsql
VOLATILE
SECURITY INVOKER
SET search_path = ''
AS $function$
DECLARE
    e investment_os_internal.br_control_execution_v1%ROWTYPE;
    a net._http_response%ROWTYPE;
    h net._http_response%ROWTYPE;
    cfg jsonb;
    observed timestamptz;
BEGIN
    SELECT * INTO e FROM investment_os_internal.br_control_execution_v1
    WHERE execution_id=p_execution_id FOR UPDATE;
    IF NOT FOUND THEN RETURN jsonb_build_object('status','UNKNOWN_EXECUTION'); END IF;
    IF e.process_id<>'B.NBP.CAPTURE.001' OR e.transport_kind<>'DIRECT_PAIR'
       OR e.response_role<>'API' OR e.secondary_response_role<>'HTML' THEN
        RETURN jsonb_build_object('status','WRONG_ROUTE');
    END IF;
    IF e.state<>'REQUESTED' THEN
        RETURN jsonb_build_object('status',e.state,'reason',e.reason);
    END IF;
    observed:=clock_timestamp();
    BEGIN
        SELECT decrypted_secret::jsonb INTO STRICT cfg
        FROM vault.decrypted_secrets WHERE name='br_control_nbp_daily_route_v1';
    EXCEPTION WHEN no_data_found OR too_many_rows OR data_exception THEN
        RETURN jsonb_build_object('status','AUTHORIZATION_REVOKED');
    END;
    -- Disabled dispatch is not revocation of existing approved completion.
    IF cfg->>'process_id' IS DISTINCT FROM e.process_id
       OR cfg->>'transport_kind' IS DISTINCT FROM 'DIRECT_PAIR'
       OR cfg->'approved' IS DISTINCT FROM 'true'::jsonb
       OR NOT EXISTS (
           SELECT 1 FROM public.market_source_candidates
           WHERE indicator_code='DR_RAW_NBP_USDPLN_MID'
             AND provider='NBP official Table A HTML manual'
             AND automation_status='APPROVED' AND access_cost_pln=0
             AND restriction_note LIKE '%NBP_AUTO_DUAL_V2%'
       )
       OR (SELECT count(DISTINCT i.indicator_code) FROM public.market_indicators i
           JOIN public.market_source_candidates c USING(indicator_code)
           WHERE i.indicator_code IN ('DR_RAW_NBP_EURPLN_MID','DR_RAW_NBP_GBPPLN_MID',
               'DR_RAW_NBP_CHFPLN_MID','DR_RAW_NBP_JPYPLN_MID','DR_RAW_NBP_CNYPLN_MID')
             AND i.is_enabled AND c.provider='NBP official Table A API + HTML daily'
             AND c.automation_status='APPROVED' AND c.access_cost_pln=0)<>5 THEN
        RETURN jsonb_build_object('status','AUTHORIZATION_REVOKED');
    END IF;
    IF observed>=e.expires_at THEN RETURN jsonb_build_object('status','RESPONSE_EXPIRED'); END IF;
    IF observed<e.requested_at OR NOT EXISTS (
        SELECT 1 FROM public.decision_radar_occurrence_queue_v1(observed) q
        WHERE q.occurrence_id=e.occurrence_id AND q.source_group='NBP_FX'
          AND q.indicator_code='DR_RAW_NBP_USDPLN_MID'
          AND q.source_provider='NBP official Table A HTML manual'
          AND q.status IN ('DUE','RETRY_DUE') AND q.next_check_at<=observed
          AND q.source_date=e.expected_date AND q.expected_dates=ARRAY[e.expected_date]
    ) THEN RETURN jsonb_build_object('status','OCCURRENCE_NOT_DUE'); END IF;
    SELECT * INTO a FROM net._http_response WHERE id=e.request_id;
    SELECT * INTO h FROM net._http_response WHERE id=e.secondary_request_id;
    IF a.id IS NULL OR h.id IS NULL THEN RETURN jsonb_build_object('status','PENDING'); END IF;
    IF a.status_code IS DISTINCT FROM 200 OR h.status_code IS DISTINCT FROM 200
       OR a.timed_out IS DISTINCT FROM false OR h.timed_out IS DISTINCT FROM false
       OR a.error_msg IS NOT NULL OR h.error_msg IS NOT NULL
       OR a.created NOT BETWEEN e.requested_at AND observed
       OR h.created NOT BETWEEN e.requested_at AND observed
       OR lower(split_part(a.content_type,';',1)) IS DISTINCT FROM 'application/json'
       OR lower(split_part(h.content_type,';',1)) IS DISTINCT FROM 'text/html'
       OR coalesce(octet_length(a.content),0) NOT BETWEEN 1 AND 65536
       OR coalesce(octet_length(h.content),0) NOT BETWEEN 1 AND 524288 THEN
        RETURN jsonb_build_object('status','RESPONSE_INVALID');
    END IF;
    -- created is a transport transaction timestamp, not an acquisition timestamp.
    -- Return only identity, digests and first database observation time, never bodies.
    RETURN jsonb_build_object('status','READY','execution_id',e.execution_id,
        'occurrence_id',e.occurrence_id,'expected_date',e.expected_date,
        'api_sha256',encode(sha256(convert_to(a.content,'UTF8')),'hex'),
        'html_sha256',encode(sha256(convert_to(h.content,'UTF8')),'hex'),
        'observed_at',observed,'representation','PG_NET_DECODED_UTF8');
END;
$function$;
REVOKE ALL ON FUNCTION investment_os_internal.br_control_read_nbp_pair_v1(uuid)
    FROM PUBLIC, anon, authenticated, service_role;
