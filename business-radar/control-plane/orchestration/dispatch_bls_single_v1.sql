-- Non-activating BLS candidate: one fixed POST, one reservation, three bound occurrences.
CREATE FUNCTION investment_os_internal.br_control_dispatch_bls_single_v1()
RETURNS jsonb
LANGUAGE plpgsql
VOLATILE
SECURITY INVOKER
SET search_path = ''
AS $function$
DECLARE
    process_code constant text := 'B.BLS.CAPTURE.001';
    now_at timestamptz := statement_timestamp();
    day_start timestamptz := date_trunc('day',now_at,'Europe/Warsaw');
    cfg jsonb;
    scope jsonb;
    slot_at_local timestamptz;
    request bigint;
    execution uuid;
BEGIN
    IF NOT pg_try_advisory_xact_lock(hashtextextended('radar_runtime.macro_html_tick_v1',0))
       OR NOT pg_try_advisory_xact_lock(hashtextextended(process_code,0)) THEN
        RETURN jsonb_build_object('status','BUSY');
    END IF;
    BEGIN
        SELECT decrypted_secret::jsonb INTO STRICT cfg
        FROM vault.decrypted_secrets WHERE name='br_control_bls_current_route_v1';
    EXCEPTION WHEN no_data_found OR too_many_rows OR data_exception THEN
        RETURN jsonb_build_object('status','BLOCKED_CONFIGURATION');
    END;
    IF cfg->>'process_id' IS DISTINCT FROM process_code
       OR cfg->>'transport_kind' IS DISTINCT FROM 'DIRECT_SINGLE'
       OR cfg->'approved' IS DISTINCT FROM 'true'::jsonb
       OR cfg->'enabled' IS DISTINCT FROM 'true'::jsonb THEN
        RETURN jsonb_build_object('status','BLOCKED_AUTHORIZATION');
    END IF;
    -- The separately reviewed legacy patch must be installed before dispatch can run.
    IF coalesce(cfg->>'legacy_sha256','') !~ '^[a-f0-9]{64}$'
       OR to_regprocedure('radar_runtime.macro_html_tick_v1()') IS NULL
       OR encode(sha256(convert_to(pg_get_functiondef(
           to_regprocedure('radar_runtime.macro_html_tick_v1()')),'UTF8')),'hex')
           IS DISTINCT FROM cfg->>'legacy_sha256'
       OR strpos(pg_get_functiondef(to_regprocedure('radar_runtime.macro_html_tick_v1()')),
           'BLS_SHARED_ROUTE_V1')=0 THEN
        RETURN jsonb_build_object('status','BLOCKED_LEGACY_ROUTE');
    END IF;
    IF EXISTS (SELECT 1 FROM radar_runtime.macro_html_fetch_log
        WHERE source_group='BLS_EMP' AND (status IN ('REQUESTED','DISCOVERY_REQUESTED')
          OR (mode='DUE' AND archived_at IS NULL AND receipt_finalized_at IS NULL)))
       OR EXISTS (SELECT 1 FROM investment_os_internal.br_control_execution_v1
           WHERE process_id=process_code AND state='REQUESTED') THEN
        RETURN jsonb_build_object('status','PENDING_OR_LEGACY_ACTIVE');
    END IF;
    IF (SELECT count(*) FROM radar_runtime.macro_html_fetch_log
        WHERE source_group='BLS_EMP' AND mode='DUE' AND dispatched_at>=day_start)
       + (SELECT count(*) FROM investment_os_internal.br_control_execution_v1
          WHERE process_id=process_code AND requested_at>=day_start)>=2 THEN
        RETURN jsonb_build_object('status','DAILY_REQUEST_CAP');
    END IF;
    scope:=investment_os_internal.br_control_select_bls_scope_v1(now_at,now_at);
    IF scope->>'status'<>'DUE' THEN RETURN scope; END IF;
    slot_at_local:=public.decision_radar_warsaw_slot_v1(now_at,'FLOOR');
    IF slot_at_local IS NULL OR slot_at_local>now_at OR EXISTS (
        SELECT 1 FROM investment_os_internal.br_control_execution_v1
        WHERE process_id=process_code AND slot_at=slot_at_local
    ) OR EXISTS (SELECT 1 FROM radar_runtime.macro_html_fetch_log
        WHERE source_group='BLS_EMP' AND mode='DUE' AND slot_at=slot_at_local) THEN
        RETURN jsonb_build_object('status','SLOT_ALREADY_ATTEMPTED');
    END IF;
    request:=net.http_post('https://api.bls.gov/publicAPI/v1/timeseries/data/',
        investment_os_internal.br_bronze_bls_request_body_v1((scope->>'expected_period')::date),
        '{}'::jsonb,'{"Content-Type":"application/json"}'::jsonb,15000);
    INSERT INTO investment_os_internal.br_control_execution_v1 (
        process_id,slot_at,request_id,transport_kind,response_role,expected_date,
        expected_period,release_reference,occurrence_ids,requested_at,expires_at
    ) VALUES (
        process_code,slot_at_local,request,'DIRECT_SINGLE','API',(scope->>'release_date')::date,
        (scope->>'expected_period')::date,scope->>'release_reference',
        ARRAY(SELECT x::bigint FROM jsonb_array_elements_text(scope->'occurrence_ids') x),
        now_at,now_at+interval '10 minutes'
    ) RETURNING execution_id INTO execution;
    RETURN jsonb_build_object('status','REQUESTED','execution_id',execution);
END;
$function$;
REVOKE ALL ON FUNCTION investment_os_internal.br_control_dispatch_bls_single_v1()
    FROM PUBLIC, anon, authenticated, service_role;
