-- Nonprivileged wake only. The Edge worker atomically claims and reserves two calls.
CREATE FUNCTION investment_os_internal.br_eodhd_dispatch_iuit_v1(p_time timestamptz)
RETURNS jsonb
LANGUAGE plpgsql
VOLATILE
SECURITY INVOKER
SET search_path = ''
AS $function$
DECLARE
    process_code constant text := 'B.EODHD.IUIT.001';
    cfg jsonb;
    plan jsonb;
    project_url text;
    gateway_jwt text;
    payload_part text;
    claims jsonb;
    execution uuid;
    ticket text;
    request bigint;
BEGIN
    IF NOT pg_try_advisory_xact_lock(hashtextextended('br.shared.scheduler',0))
        OR NOT pg_try_advisory_xact_lock(hashtextextended(process_code,0))
        THEN RETURN jsonb_build_object('status','BUSY'); END IF;
    IF investment_os_internal.br_eodhd_approved_route_v1(process_code)->'authorized'
        IS DISTINCT FROM 'true'::jsonb THEN
        RETURN jsonb_build_object('status','BLOCKED_AUTHORIZATION');
    END IF;
    BEGIN
        SELECT decrypted_secret::jsonb INTO STRICT cfg FROM vault.decrypted_secrets
        WHERE name='br_control_eodhd_wake_iuit_v1';
        IF cfg->>'process_id' IS DISTINCT FROM process_code
            OR cfg->'approved' IS DISTINCT FROM 'true'::jsonb
            OR cfg->'enabled' IS DISTINCT FROM 'true'::jsonb
            OR cfg - ARRAY['process_id','approved','enabled','project_url','anon_jwt'] <> '{}'::jsonb
            THEN RETURN jsonb_build_object('status','BLOCKED_CONFIGURATION'); END IF;
        project_url := cfg->>'project_url';
        gateway_jwt := cfg->>'anon_jwt';
        IF coalesce(project_url,'') !~ '^https://[a-z0-9]{20}[.]supabase[.]co$'
            OR coalesce(gateway_jwt,'') !~ '^[A-Za-z0-9_-]+[.][A-Za-z0-9_-]+[.][A-Za-z0-9_-]+$'
            OR octet_length(gateway_jwt)>2048 THEN
            RETURN jsonb_build_object('status','BLOCKED_CONFIGURATION');
        END IF;
        payload_part := translate(split_part(gateway_jwt,'.',2),'-_','+/');
        payload_part := payload_part || repeat('=',(4-length(payload_part)%4)%4);
        claims := convert_from(decode(payload_part,'base64'),'UTF8')::jsonb;
        IF claims->>'role' IS DISTINCT FROM 'anon'
            OR claims->>'ref' IS DISTINCT FROM substring(project_url FROM 9 FOR 20)
            OR jsonb_typeof(claims->'exp') IS DISTINCT FROM 'number'
            OR (claims->>'exp')::numeric<=extract(epoch FROM p_time)+120
            THEN RETURN jsonb_build_object('status','BLOCKED_CONFIGURATION'); END IF;
    EXCEPTION WHEN no_data_found OR too_many_rows OR data_exception THEN
        RETURN jsonb_build_object('status','BLOCKED_CONFIGURATION');
    END;
    plan := investment_os_internal.br_eodhd_plan_iuit_slot_v1(p_time);
    IF plan->>'status' IS DISTINCT FROM 'DISPATCH' THEN RETURN plan; END IF;
    IF EXISTS (SELECT 1 FROM investment_os_internal.eodhd_quota_daily
        WHERE quota_date=(p_time AT TIME ZONE 'UTC')::date AND reserved_calls>18)
        THEN RETURN jsonb_build_object('status','DAILY_REQUEST_CAP'); END IF;
    execution := gen_random_uuid();
    ticket := replace(gen_random_uuid()::text,'-','') || replace(gen_random_uuid()::text,'-','');
    request := net.http_post(
        project_url || '/functions/v1/br-eodhd-worker-v1',
        jsonb_build_object('operation','wake_claimed_capture','execution_id',execution,'claim_token',ticket),
        '{}'::jsonb,
        jsonb_build_object('Content-Type','application/json','Authorization','Bearer '||gateway_jwt,
            'apikey',gateway_jwt),
        90000);
    IF request IS NULL OR request<=0 THEN RAISE EXCEPTION 'EODHD_WAKE_ENQUEUE'; END IF;
    INSERT INTO investment_os_internal.br_control_execution_v1
        (execution_id,process_id,slot_at,request_id,claim_sha256,requested_at,expires_at)
    VALUES (execution,process_code,(plan->>'slot_at')::timestamptz,request,
        encode(sha256(convert_to(ticket,'UTF8')),'hex'),p_time,p_time+interval '2 minutes');
    RETURN jsonb_build_object('status','REQUESTED','execution_id',execution);
END;
$function$;
REVOKE ALL ON FUNCTION investment_os_internal.br_eodhd_dispatch_iuit_v1(timestamptz)
    FROM PUBLIC, anon, authenticated, service_role;
