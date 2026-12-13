-- Bound HTTP response verification; returns digest and scope, never response body.
CREATE FUNCTION investment_os_internal.br_control_read_bls_single_v1(p_execution_id uuid)
RETURNS jsonb
LANGUAGE plpgsql
VOLATILE
SECURITY INVOKER
SET search_path = ''
AS $function$
DECLARE
    e investment_os_internal.br_control_execution_v1%ROWTYPE;
    a net._http_response%ROWTYPE;
    cfg jsonb;
    observed timestamptz;
    scope jsonb;
BEGIN
    SELECT * INTO e FROM investment_os_internal.br_control_execution_v1
    WHERE execution_id=p_execution_id FOR UPDATE;
    IF NOT FOUND THEN RETURN jsonb_build_object('status','UNKNOWN_EXECUTION'); END IF;
    IF e.process_id<>'B.BLS.CAPTURE.001' OR e.transport_kind<>'DIRECT_SINGLE'
       OR e.response_role<>'API' THEN RETURN jsonb_build_object('status','WRONG_ROUTE'); END IF;
    IF e.state<>'REQUESTED' THEN RETURN jsonb_build_object('status',e.state,'reason',e.reason); END IF;
    observed:=clock_timestamp();
    BEGIN
        SELECT decrypted_secret::jsonb INTO STRICT cfg
        FROM vault.decrypted_secrets WHERE name='br_control_bls_current_route_v1';
    EXCEPTION WHEN no_data_found OR too_many_rows OR data_exception THEN
        RETURN jsonb_build_object('status','AUTHORIZATION_REVOKED');
    END;
    IF cfg->>'process_id' IS DISTINCT FROM e.process_id
       OR cfg->>'transport_kind' IS DISTINCT FROM 'DIRECT_SINGLE'
       OR cfg->'approved' IS DISTINCT FROM 'true'::jsonb THEN
        RETURN jsonb_build_object('status','AUTHORIZATION_REVOKED');
    END IF;
    IF observed>=e.expires_at THEN RETURN jsonb_build_object('status','RESPONSE_EXPIRED'); END IF;
    IF observed<e.requested_at THEN RETURN jsonb_build_object('status','RESPONSE_INVALID'); END IF;
    scope:=investment_os_internal.br_control_select_bls_scope_v1(observed,e.requested_at);
    IF scope->>'status' IS DISTINCT FROM 'DUE'
       OR scope->>'release_date' IS DISTINCT FROM e.expected_date::text
       OR scope->>'expected_period' IS DISTINCT FROM e.expected_period::text
       OR scope->>'release_reference' IS DISTINCT FROM e.release_reference
       OR scope->'occurrence_ids' IS DISTINCT FROM to_jsonb(e.occurrence_ids) THEN
        RETURN jsonb_build_object('status','OCCURRENCE_NOT_DUE');
    END IF;
    SELECT * INTO a FROM net._http_response WHERE id=e.request_id;
    IF NOT FOUND THEN RETURN jsonb_build_object('status','PENDING'); END IF;
    IF a.status_code IS DISTINCT FROM 200 OR a.timed_out IS DISTINCT FROM false
       OR a.error_msg IS NOT NULL OR a.created NOT BETWEEN e.requested_at AND observed
       OR lower(split_part(a.content_type,';',1)) IS DISTINCT FROM 'application/json'
       OR coalesce(octet_length(a.content),0) NOT BETWEEN 100 AND 200000 THEN
        RETURN jsonb_build_object('status','RESPONSE_INVALID');
    END IF;
    RETURN jsonb_build_object('status','READY','execution_id',e.execution_id,
        'occurrence_ids',e.occurrence_ids,'expected_period',e.expected_period,
        'release_date',e.expected_date,'release_reference',e.release_reference,
        'api_sha256',encode(sha256(convert_to(a.content,'UTF8')),'hex'),
        'observed_at',observed,'representation','PG_NET_DECODED_UTF8');
END;
$function$;
REVOKE ALL ON FUNCTION investment_os_internal.br_control_read_bls_single_v1(uuid)
    FROM PUBLIC, anon, authenticated, service_role;
