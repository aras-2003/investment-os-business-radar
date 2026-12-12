-- Shared dispatch: explicit admitted route, private authority, one transactional enqueue.
CREATE FUNCTION investment_os_internal.br_control_dispatch_execution_v1(p_process_id text)
RETURNS jsonb
LANGUAGE plpgsql
VOLATILE
SECURITY INVOKER
SET search_path = ''
AS $function$
DECLARE
    route_name text;
    edge_path text;
    cfg jsonb;
    project_url text;
    gateway_jwt text;
    payload_part text;
    gateway_role text;
    due_hour integer;
    tick_at timestamptz;
    slot_at_utc timestamptz;
    action text;
    execution uuid;
    ticket text;
    request bigint;
BEGIN
    -- Exact first route; future routes require reviewed registration, not arbitrary URLs.
    IF p_process_id IS DISTINCT FROM 'B.TREASURY.CAPTURE.001' THEN
        RETURN jsonb_build_object('status','UNKNOWN_PROCESS');
    END IF;
    route_name := 'br_control_treasury_route_v1';
    edge_path := '/functions/v1/br-treasury-worker-v1';
    IF NOT pg_try_advisory_xact_lock(hashtextextended(p_process_id,0)) THEN
        RETURN jsonb_build_object('status','BUSY');
    END IF;
    BEGIN
        SELECT decrypted_secret::jsonb INTO STRICT cfg
        FROM vault.decrypted_secrets WHERE name=route_name;
        IF cfg->>'process_id' IS DISTINCT FROM p_process_id
           OR cfg->>'source_profile' IS DISTINCT FROM 'US_TREASURY_STATIC'
           OR cfg->'approved' IS DISTINCT FROM 'true'::jsonb
           OR cfg->'enabled' IS DISTINCT FROM 'true'::jsonb THEN
            RETURN jsonb_build_object('status','BLOCKED_AUTHORIZATION');
        END IF;
        project_url := cfg->>'project_url';
        gateway_jwt := cfg->>'anon_jwt';
        IF coalesce(project_url,'') !~ '^https://[a-z0-9]{20}[.]supabase[.]co$'
           OR coalesce(gateway_jwt,'') !~ '^[A-Za-z0-9_-]+[.][A-Za-z0-9_-]+[.][A-Za-z0-9_-]+$'
           OR octet_length(gateway_jwt) > 2048
           OR coalesce(cfg->>'due_hour_utc','') !~ '^([0-9]|1[0-9]|2[0-3])$' THEN
            RETURN jsonb_build_object('status','BLOCKED_CONFIGURATION');
        END IF;
        payload_part := translate(split_part(gateway_jwt,'.',2),'-_','+/');
        payload_part := payload_part || repeat('=',(4-length(payload_part)%4)%4);
        gateway_role := (convert_from(decode(payload_part,'base64'),'UTF8')::jsonb)->>'role';
        IF gateway_role IS DISTINCT FROM 'anon' THEN
            RETURN jsonb_build_object('status','BLOCKED_CONFIGURATION');
        END IF;
        due_hour := (cfg->>'due_hour_utc')::integer;
    EXCEPTION WHEN no_data_found OR too_many_rows OR data_exception THEN
        RETURN jsonb_build_object('status','BLOCKED_CONFIGURATION');
    END;
    tick_at := clock_timestamp();
    slot_at_utc := date_trunc('day',tick_at AT TIME ZONE 'UTC') AT TIME ZONE 'UTC';
    action := investment_os_internal.br_control_plan_next_action_v1(
        true,true,extract(hour FROM tick_at AT TIME ZONE 'UTC') >= due_hour,
        EXISTS (SELECT 1 FROM investment_os_internal.br_control_execution_v1
            WHERE process_id=p_process_id AND state='REQUESTED'),
        EXISTS (SELECT 1 FROM investment_os_internal.br_control_execution_v1
            WHERE process_id=p_process_id AND slot_at=slot_at_utc));
    IF action <> 'DISPATCH' THEN RETURN jsonb_build_object('status',action); END IF;
    execution := gen_random_uuid();
    ticket := replace(gen_random_uuid()::text,'-','') || replace(gen_random_uuid()::text,'-','');
    request := net.http_post(
        project_url || edge_path,
        jsonb_build_object('execution_id',execution,'process_id',p_process_id),
        '{}'::jsonb,
        jsonb_build_object('Content-Type','application/json','Authorization','Bearer ' || gateway_jwt,
            'x-br-claim-token',ticket),
        20000);
    IF request IS NULL OR request <= 0 THEN RAISE EXCEPTION 'DISPATCH_ENQUEUE'; END IF;
    INSERT INTO investment_os_internal.br_control_execution_v1
        (execution_id,process_id,slot_at,request_id,claim_sha256,requested_at,expires_at)
    VALUES (execution,p_process_id,slot_at_utc,request,encode(sha256(convert_to(ticket,'UTF8')),'hex'),
        tick_at,tick_at+interval '2 minutes');
    RETURN jsonb_build_object('status','REQUESTED','execution_id',execution);
END;
$function$;
REVOKE ALL ON FUNCTION investment_os_internal.br_control_dispatch_execution_v1(text)
    FROM PUBLIC, anon, authenticated, service_role;
