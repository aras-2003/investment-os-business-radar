-- Non-activating candidate; dispatch only an approved canonical due occurrence.
CREATE FUNCTION investment_os_internal.br_control_dispatch_nbp_pair_v1()
RETURNS jsonb
LANGUAGE plpgsql
VOLATILE
SECURITY INVOKER
SET search_path = ''
AS $function$
DECLARE
    process_code constant text := 'B.NBP.CAPTURE.001';
    now_at timestamptz := statement_timestamp();
    day_start timestamptz := date_trunc('day',now_at,'Europe/Warsaw');
    cfg jsonb;
    q record;
    slot_at_local timestamptz;
    api_url text;
    api_id bigint;
    html_id bigint;
    execution uuid;
BEGIN
    IF NOT pg_try_advisory_xact_lock(hashtextextended('radar_runtime.nbp_tick_v1',0))
       OR NOT pg_try_advisory_xact_lock(hashtextextended(process_code,0)) THEN
        RETURN jsonb_build_object('status','BUSY');
    END IF;
    BEGIN
        SELECT decrypted_secret::jsonb INTO STRICT cfg
        FROM vault.decrypted_secrets WHERE name='br_control_nbp_daily_route_v1';
    EXCEPTION WHEN no_data_found OR too_many_rows OR data_exception THEN
        RETURN jsonb_build_object('status','BLOCKED_CONFIGURATION');
    END;
    IF cfg->>'process_id' IS DISTINCT FROM process_code
       OR cfg->>'transport_kind' IS DISTINCT FROM 'DIRECT_PAIR'
       OR cfg->'approved' IS DISTINCT FROM 'true'::jsonb
       OR cfg->'enabled' IS DISTINCT FROM 'true'::jsonb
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
             AND c.automation_status='APPROVED' AND c.access_cost_pln=0) <> 5 THEN
        RETURN jsonb_build_object('status','BLOCKED_AUTHORIZATION');
    END IF;
    IF EXISTS (SELECT 1 FROM radar_runtime.nbp_fetch_log WHERE status='REQUESTED')
       OR EXISTS (SELECT 1 FROM cron.job WHERE active AND command ILIKE '%nbp%')
       OR EXISTS (SELECT 1 FROM investment_os_internal.br_control_execution_v1
           WHERE process_id=process_code AND state='REQUESTED') THEN
        RETURN jsonb_build_object('status','PENDING_OR_LEGACY_ACTIVE');
    END IF;
    IF (SELECT count(*) FROM radar_runtime.nbp_fetch_log WHERE dispatched_at>=day_start)
       + (SELECT count(*) FROM investment_os_internal.br_control_execution_v1
          WHERE process_id=process_code AND requested_at>=day_start) >= 2 THEN
        RETURN jsonb_build_object('status','DAILY_REQUEST_CAP');
    END IF;
    SELECT * INTO q FROM public.decision_radar_occurrence_queue_v1(now_at)
    WHERE source_group='NBP_FX' AND indicator_code='DR_RAW_NBP_USDPLN_MID'
      AND source_provider='NBP official Table A HTML manual'
      AND status IN ('DUE','RETRY_DUE') AND next_check_at<=now_at
    ORDER BY source_date DESC,occurrence_id DESC LIMIT 1;
    IF NOT FOUND THEN RETURN jsonb_build_object('status','NO_DUE_OCCURRENCE'); END IF;
    IF q.expected_dates IS DISTINCT FROM ARRAY[q.source_date]
       OR q.source_date NOT BETWEEN (now_at AT TIME ZONE 'Europe/Warsaw')::date-7
                                 AND (now_at AT TIME ZONE 'Europe/Warsaw')::date
       OR extract(isodow FROM q.source_date) NOT BETWEEN 1 AND 5 THEN
        RETURN jsonb_build_object('status','BLOCKED_OCCURRENCE');
    END IF;
    slot_at_local := public.decision_radar_warsaw_slot_v1(now_at,'FLOOR');
    IF slot_at_local IS NULL OR slot_at_local>now_at OR EXISTS (
        SELECT 1 FROM investment_os_internal.br_control_execution_v1
        WHERE process_id=process_code AND slot_at=slot_at_local
    ) THEN RETURN jsonb_build_object('status','SLOT_ALREADY_ATTEMPTED'); END IF;
    api_url := 'https://api.nbp.pl/api/exchangerates/tables/a/'
        ||q.source_date||'/'||q.source_date||'/?format=json';
    api_id := net.http_get(api_url,'{}'::jsonb,'{"Accept":"application/json"}'::jsonb,15000);
    html_id := net.http_get('https://nbp.pl/statystyka-i-sprawozdawczosc/kursy/tabela-a/',
        '{}'::jsonb,'{"Accept":"text/html"}'::jsonb,15000);
    INSERT INTO investment_os_internal.br_control_execution_v1 (
        process_id,slot_at,request_id,secondary_request_id,response_role,secondary_response_role,
        transport_kind,expected_date,occurrence_id,requested_at,expires_at
    ) VALUES (
        process_code,slot_at_local,api_id,html_id,'API','HTML','DIRECT_PAIR',
        q.source_date,q.occurrence_id,now_at,now_at+interval '10 minutes'
    ) RETURNING execution_id INTO execution;
    RETURN jsonb_build_object('status','REQUESTED','execution_id',execution);
END;
$function$;
REVOKE ALL ON FUNCTION investment_os_internal.br_control_dispatch_nbp_pair_v1()
    FROM PUBLIC, anon, authenticated, service_role;
