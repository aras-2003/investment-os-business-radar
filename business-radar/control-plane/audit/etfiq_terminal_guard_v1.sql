-- TEST-only immutable ETFIQ scope and terminal capture/event identity guard.
CREATE FUNCTION investment_os_internal.br_control_guard_etfiq_scope_v1()
RETURNS trigger LANGUAGE plpgsql SECURITY INVOKER SET search_path=''
SET DateStyle='ISO, YMD' SET TimeZone='UTC'
AS $function$
DECLARE
    code_pattern text;
    total int;
    unique_ids int;
    unique_targets int;
    valid int;
    ordered jsonb;
BEGIN
    IF TG_OP='UPDATE' THEN
        IF (OLD.transport_kind='DIRECT_ETFIQ_PAGE' OR NEW.transport_kind='DIRECT_ETFIQ_PAGE')
            AND (ROW(OLD.execution_id,OLD.process_id,OLD.slot_at,OLD.request_id,OLD.requested_at,
                OLD.expires_at,OLD.transport_kind,OLD.response_role,OLD.etfiq_dispatch_key,OLD.etfiq_scope)
            IS DISTINCT FROM ROW(NEW.execution_id,NEW.process_id,NEW.slot_at,NEW.request_id,NEW.requested_at,
                NEW.expires_at,NEW.transport_kind,NEW.response_role,NEW.etfiq_dispatch_key,NEW.etfiq_scope)
                OR (OLD.state<>'REQUESTED' AND to_jsonb(OLD) IS DISTINCT FROM to_jsonb(NEW)))
        THEN RAISE EXCEPTION 'ETFIQ_EXECUTION_SCOPE_IMMUTABLE'; END IF;
        IF OLD.transport_kind='DIRECT_ETFIQ_PAGE' AND OLD.state='REQUESTED'
            AND NEW.state='SUCCEEDED' AND NOT EXISTS (
                SELECT 1 FROM investment_os_internal.br_bronze_retrieval_event_v1 r
                JOIN investment_os_internal.br_bronze_capture_v1 c USING(capture_id)
                WHERE r.execution_id=NEW.execution_id AND r.control_request_id=NEW.request_id
                    AND r.capture_id=NEW.result_ref AND r.response_hash_basis='DECODED_HTTP_TEXT_UTF8'
                    AND r.retrieved_at BETWEEN NEW.requested_at AND NEW.expires_at
                    AND r.recorded_at<=NEW.finished_at AND NEW.finished_at<=clock_timestamp()
                    AND c.source_profile='ETFIQ_COMPUTED_PAGE_V1'
                    AND c.media_type='application/vnd.br.etfiq-computed+json' AND c.parser_version='1.0.0'
                    AND c.retrieved_at<=r.retrieved_at AND c.recorded_at<=r.recorded_at
                    AND c.source_url=CASE NEW.process_id
                        WHEN 'B.ETFIQ.SECTOR.001' THEN 'https://etfiq.com/markets/sectors/'
                        WHEN 'B.ETFIQ.VOO.001' THEN 'https://etfiq.com/markets/'
                        WHEN 'B.ETFIQ.RSP_IVV.001' THEN 'https://etfiq.com/funds/rsp/technical/'
                        WHEN 'B.ETFIQ.SPY.001' THEN 'https://etfiq.com/funds/spy/technical/' END
            )
        THEN RAISE EXCEPTION 'ETFIQ_EXECUTION_TERMINAL_EVENT'; END IF;
        IF OLD.transport_kind='DIRECT_ETFIQ_PAGE' AND OLD.state='REQUESTED'
            AND NEW.state='FAILED' AND EXISTS (
                SELECT 1 FROM investment_os_internal.br_bronze_retrieval_event_v1 r
                WHERE r.execution_id=NEW.execution_id
            )
        THEN RAISE EXCEPTION 'ETFIQ_EXECUTION_FAILURE_EVENT'; END IF;
        RETURN NEW;
    END IF;
    IF NEW.transport_kind<>'DIRECT_ETFIQ_PAGE' THEN RETURN NEW; END IF;
    IF NEW.state<>'REQUESTED' OR NOT isfinite(NEW.slot_at)
        OR NOT isfinite(NEW.requested_at) OR NOT isfinite(NEW.expires_at)
        OR jsonb_typeof(NEW.etfiq_scope) IS DISTINCT FROM 'array'
        OR octet_length(NEW.etfiq_scope::text)>262144
        OR jsonb_array_length(NEW.etfiq_scope) NOT BETWEEN 1 AND 512
    THEN RAISE EXCEPTION 'ETFIQ_EXECUTION_SCOPE_SHAPE'; END IF;
    code_pattern:=CASE NEW.process_id
        WHEN 'B.ETFIQ.SECTOR.001' THEN '^DR_EQ_SECTOR_(COMMUNICATIONS|CONSUMER_CYCLICAL|CONSUMER_DEFENSIVE|ENERGY|'
            ||
    'FINANCIALS|HEALTH_CARE|INDUSTRIALS|MATERIALS|REAL_ESTATE|TECHNOLOGY|UTILITIES)_(TR1W|TR1M|TR3M|FLOW1M|FLOW3M)$'
        WHEN 'B.ETFIQ.VOO.001' THEN '^DR_EQ_VOO_TR(1W|1M|3M)$'
        WHEN 'B.ETFIQ.RSP_IVV.001' THEN '^DR_EQ_(RSP|IVV)_TR3M$'
        WHEN 'B.ETFIQ.SPY.001' THEN '^DR_EQ_SPY_MA200_DISTANCE$'
        ELSE NULL END;
    SELECT count(*),count(DISTINCT r->>'occurrence_id'),
        count(DISTINCT (r->>'indicator_code',r->>'source_date')),
        count(*) FILTER (WHERE jsonb_typeof(r)='object'
            AND r=jsonb_build_object('occurrence_id',r->'occurrence_id',
                'indicator_code',r->'indicator_code','source_date',r->'source_date')
            AND jsonb_typeof(r->'occurrence_id')='number'
            AND (r->>'occurrence_id')~'^[1-9][0-9]{0,18}$'
            AND (r->>'occurrence_id')::numeric<=9223372036854775807
            AND jsonb_typeof(r->'indicator_code')='string' AND (r->>'indicator_code')~code_pattern
            AND jsonb_typeof(r->'source_date')='string' AND (r->>'source_date')~'^[0-9]{4}-[0-9]{2}-[0-9]{2}$'
            AND (r->>'source_date')=(r->>'source_date')::date::text
            AND (r->>'source_date')::date<=(NEW.requested_at AT TIME ZONE 'America/New_York')::date),
        jsonb_agg(r ORDER BY (r->>'occurrence_id')::numeric)
    INTO total,unique_ids,unique_targets,valid,ordered FROM jsonb_array_elements(NEW.etfiq_scope) t(r);
    IF total<>unique_ids OR total<>unique_targets OR total<>valid OR ordered IS DISTINCT FROM NEW.etfiq_scope
    THEN RAISE EXCEPTION 'ETFIQ_EXECUTION_SCOPE_INVALID'; END IF;
    RETURN NEW;
END;
$function$;
REVOKE ALL ON FUNCTION investment_os_internal.br_control_guard_etfiq_scope_v1()
    FROM PUBLIC, anon, authenticated, service_role;
CREATE TRIGGER br_control_guard_etfiq_scope_v1
BEFORE INSERT OR UPDATE ON investment_os_internal.br_control_execution_v1
FOR EACH ROW EXECUTE FUNCTION investment_os_internal.br_control_guard_etfiq_scope_v1();
