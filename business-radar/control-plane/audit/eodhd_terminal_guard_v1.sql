-- TEST-only immutable EODHD execution and terminal original-byte evidence.
CREATE FUNCTION investment_os_internal.br_control_guard_eodhd_v1()
RETURNS trigger LANGUAGE plpgsql SECURITY INVOKER SET search_path=''
SET DateStyle='ISO, YMD' SET TimeZone='UTC'
AS $function$
DECLARE
    sym text;
BEGIN
    IF TG_OP='UPDATE' THEN
        IF OLD.process_id NOT LIKE 'B.EODHD.%' AND NEW.process_id NOT LIKE 'B.EODHD.%'
            THEN RETURN NEW; END IF;
        IF (to_jsonb(OLD)-ARRAY['claimed_at','state','finished_at','result_ref','reason'])
            IS DISTINCT FROM
            (to_jsonb(NEW)-ARRAY['claimed_at','state','finished_at','result_ref','reason'])
            OR (OLD.state<>'REQUESTED' AND to_jsonb(OLD) IS DISTINCT FROM to_jsonb(NEW))
        THEN RAISE EXCEPTION 'EODHD_EXECUTION_IMMUTABLE' USING ERRCODE='23514'; END IF;
        IF OLD.state<>'REQUESTED' THEN RETURN NEW; END IF;
        IF OLD.claimed_at IS DISTINCT FROM NEW.claimed_at
            AND (OLD.claimed_at IS NOT NULL OR NEW.claimed_at IS NULL
                OR NEW.state<>'REQUESTED' OR NOT isfinite(NEW.claimed_at)
                OR NEW.claimed_at NOT BETWEEN NEW.requested_at AND NEW.expires_at
                OR NEW.claimed_at>clock_timestamp()
                OR (NEW.claimed_at AT TIME ZONE 'UTC')::date<>(NEW.slot_at AT TIME ZONE 'UTC')::date)
        THEN RAISE EXCEPTION 'EODHD_CLAIM_IMMUTABLE' USING ERRCODE='23514'; END IF;
    ELSIF NEW.process_id NOT LIKE 'B.EODHD.%' THEN RETURN NEW;
    END IF;
    sym := CASE NEW.process_id
        WHEN 'B.EODHD.IUIT.001' THEN 'IUIT.LSE'
        WHEN 'B.EODHD.EMIM.001' THEN 'EIMI.LSE'
        WHEN 'B.EODHD.SWDA.001' THEN 'IWDA.LSE'
        WHEN 'B.EODHD.SMH.001' THEN 'SMH.LSE'
        WHEN 'B.EODHD.WSML.001' THEN 'WSML.LSE'
        WHEN 'B.EODHD.XDWT.001' THEN 'XDWT.LSE'
        WHEN 'B.EODHD.CLD.001' THEN 'CLD.WAR'
        WHEN 'B.EODHD.DIG.001' THEN 'DIG.WAR' END;
    IF sym IS NULL OR NEW.transport_kind<>'EDGE_CLAIM' OR NEW.response_role<>'RECEIPT'
        OR NOT isfinite(NEW.slot_at) OR NOT isfinite(NEW.requested_at) OR NOT isfinite(NEW.expires_at)
        OR NEW.requested_at>clock_timestamp()
        OR (NEW.slot_at AT TIME ZONE 'UTC')::date<>(NEW.requested_at AT TIME ZONE 'UTC')::date
        OR (TG_OP='INSERT' AND (NEW.state<>'REQUESTED' OR NEW.claimed_at IS NOT NULL))
    THEN RAISE EXCEPTION 'EODHD_EXECUTION_SHAPE' USING ERRCODE='23514'; END IF;
    IF NEW.state<>'REQUESTED' AND (NEW.finished_at IS NULL OR NOT isfinite(NEW.finished_at)
        OR NEW.finished_at>clock_timestamp())
    THEN RAISE EXCEPTION 'EODHD_TERMINAL_CLOCK' USING ERRCODE='23514'; END IF;
    IF NEW.state='SUCCEEDED' AND NOT EXISTS (
        SELECT 1 FROM investment_os_internal.br_bronze_retrieval_event_v1 e
        JOIN investment_os_internal.br_bronze_capture_v1 c USING(capture_id)
        WHERE e.execution_id=NEW.execution_id AND e.control_request_id=NEW.request_id
            AND e.capture_id=NEW.result_ref AND e.response_hash_basis='ORIGINAL_HTTP_BYTES'
            AND NEW.claimed_at IS NOT NULL
            AND e.retrieved_at BETWEEN NEW.claimed_at AND least(NEW.expires_at,NEW.finished_at)
            AND (e.retrieved_at AT TIME ZONE 'UTC')::date=(NEW.slot_at AT TIME ZONE 'UTC')::date
            AND e.recorded_at<=NEW.finished_at AND c.retrieved_at<=e.retrieved_at
            AND c.recorded_at<=e.recorded_at AND c.source_profile='EODHD_CURRENT_EOD_V1'
            AND c.media_type='application/json' AND c.parser_version='1.0.0'
            AND e.response_sha256=c.body_sha256 AND c.body_sha256=encode(sha256(c.body),'hex')
            AND c.source_url='https://eodhd.com/api/eod/'||sym
                ||'?from='||to_char((c.retrieved_at AT TIME ZONE 'UTC')::date-365,'YYYY-MM-DD')
                ||'&to='||to_char((c.retrieved_at AT TIME ZONE 'UTC')::date-1,'YYYY-MM-DD')
                ||'&period=d&order=a&fmt=json'
    ) THEN RAISE EXCEPTION 'EODHD_TERMINAL_EVENT' USING ERRCODE='23514'; END IF;
    IF NEW.state='FAILED' AND EXISTS (
        SELECT 1 FROM investment_os_internal.br_bronze_retrieval_event_v1 e
        WHERE e.execution_id=NEW.execution_id
    ) THEN RAISE EXCEPTION 'EODHD_FAILURE_EVENT' USING ERRCODE='23514'; END IF;
    RETURN NEW;
END;
$function$;
REVOKE ALL ON FUNCTION investment_os_internal.br_control_guard_eodhd_v1()
    FROM PUBLIC, anon, authenticated, service_role;
CREATE TRIGGER br_control_guard_eodhd_v1
BEFORE INSERT OR UPDATE ON investment_os_internal.br_control_execution_v1
FOR EACH ROW EXECUTE FUNCTION investment_os_internal.br_control_guard_eodhd_v1();
