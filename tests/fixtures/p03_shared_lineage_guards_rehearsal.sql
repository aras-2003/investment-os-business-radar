-- TEST REHEARSAL ONLY. All objects confined to p03_pkg_rehearsal.
CREATE FUNCTION p03_pkg_rehearsal.sec_guard_execution()
RETURNS trigger LANGUAGE plpgsql SECURITY INVOKER SET search_path = '' AS $$
BEGIN
    IF TG_OP='DELETE' THEN
        IF OLD.transport_kind='DIRECT_SEC_INDEX' THEN
            RAISE EXCEPTION 'SEC execution immutable';
        END IF;
        RETURN OLD;
    END IF;
    IF TG_OP='INSERT' THEN
        IF NEW.transport_kind='DIRECT_SEC_INDEX' AND NEW.state<>'REQUESTED' THEN
            RAISE EXCEPTION 'SEC insert must be requested';
        END IF;
        RETURN NEW;
    END IF;
    IF OLD.transport_kind<>'DIRECT_SEC_INDEX' AND NEW.transport_kind<>'DIRECT_SEC_INDEX' THEN
        RETURN NEW;
    END IF;
    IF ROW(OLD.execution_id,OLD.process_id,OLD.slot_at,OLD.request_id,OLD.requested_at,
           OLD.expires_at,OLD.transport_kind,OLD.response_role,OLD.expected_date,OLD.sec_attempt_no)
       IS DISTINCT FROM ROW(NEW.execution_id,NEW.process_id,NEW.slot_at,NEW.request_id,NEW.requested_at,
           NEW.expires_at,NEW.transport_kind,NEW.response_role,NEW.expected_date,NEW.sec_attempt_no) THEN
        RAISE EXCEPTION 'SEC reservation identity immutable';
    END IF;
    IF OLD.state<>'REQUESTED' AND OLD IS DISTINCT FROM NEW THEN
        RAISE EXCEPTION 'SEC terminal state immutable';
    END IF;
    IF NEW.state='SUCCEEDED' AND NOT EXISTS (
        SELECT 1 FROM p03_pkg_rehearsal.br_bronze_retrieval_event_v1 e
        JOIN p03_pkg_rehearsal.br_bronze_capture_v1 c USING(capture_id)
        WHERE e.execution_id=NEW.execution_id AND e.control_request_id=NEW.request_id
            AND c.capture_id=NEW.result_ref AND c.source_profile='SEC_DAILY_INDEX_TEXT_V1'
            AND c.source_url='https://www.sec.gov/Archives/edgar/daily-index/'
                || extract(year FROM NEW.expected_date)::int || '/QTR'
                || extract(quarter FROM NEW.expected_date)::int || '/master.'
                || to_char(NEW.expected_date,'YYYYMMDD') || '.idx'
            AND e.response_sha256=c.body_sha256 AND e.response_hash_basis='DECODED_HTTP_TEXT_UTF8'
            AND e.retrieved_at BETWEEN NEW.requested_at AND NEW.finished_at
            AND c.retrieved_at<=e.retrieved_at AND e.recorded_at<=NEW.finished_at
    ) THEN
        RAISE EXCEPTION 'SEC terminal retrieval binding mismatch';
    END IF;
    IF NEW.state='FAILED' AND EXISTS (
        SELECT 1 FROM p03_pkg_rehearsal.br_bronze_retrieval_event_v1 e
        WHERE e.execution_id=NEW.execution_id
    ) THEN
        RAISE EXCEPTION 'SEC failure has successful retrieval event';
    END IF;
    RETURN NEW;
END $$;
CREATE FUNCTION p03_pkg_rehearsal.sec_guard_capture()
RETURNS trigger LANGUAGE plpgsql SECURITY INVOKER SET search_path='' AS $$
BEGIN
    IF OLD.source_profile='SEC_DAILY_INDEX_TEXT_V1' THEN
        RAISE EXCEPTION 'SEC capture immutable';
    END IF;
    IF TG_OP='UPDATE' AND NEW.source_profile='SEC_DAILY_INDEX_TEXT_V1' THEN
        RAISE EXCEPTION 'SEC capture cannot be reclassified';
    END IF;
    IF TG_OP='DELETE' THEN RETURN OLD; END IF;
    RETURN NEW;
END $$;
CREATE FUNCTION p03_pkg_rehearsal.sec_guard_event()
RETURNS trigger LANGUAGE plpgsql SECURITY INVOKER SET search_path='' AS $$
DECLARE
    e record;
    c record;
BEGIN
    IF TG_OP<>'INSERT' THEN
        IF EXISTS(SELECT 1 FROM p03_pkg_rehearsal.br_control_execution_v1
            WHERE execution_id=OLD.execution_id AND transport_kind='DIRECT_SEC_INDEX')
           OR EXISTS(SELECT 1 FROM p03_pkg_rehearsal.br_bronze_capture_v1
            WHERE capture_id=OLD.capture_id AND source_profile='SEC_DAILY_INDEX_TEXT_V1') THEN
            RAISE EXCEPTION 'SEC event immutable';
        END IF;
        IF TG_OP='DELETE' THEN RETURN OLD; END IF;
    END IF;
    SELECT * INTO STRICT e FROM p03_pkg_rehearsal.br_control_execution_v1
        WHERE execution_id=NEW.execution_id;
    SELECT * INTO STRICT c FROM p03_pkg_rehearsal.br_bronze_capture_v1
        WHERE capture_id=NEW.capture_id;
    IF e.transport_kind='DIRECT_SEC_INDEX' OR c.source_profile='SEC_DAILY_INDEX_TEXT_V1' THEN
        -- Lock the parent only for SEC; unrelated source event behavior is unchanged.
        SELECT * INTO STRICT e FROM p03_pkg_rehearsal.br_control_execution_v1
            WHERE execution_id=NEW.execution_id FOR UPDATE;
        IF TG_OP<>'INSERT' OR e.transport_kind<>'DIRECT_SEC_INDEX'
           OR c.source_profile<>'SEC_DAILY_INDEX_TEXT_V1' OR e.state<>'REQUESTED'
           OR NEW.control_request_id IS DISTINCT FROM e.request_id
           OR NEW.response_sha256 IS DISTINCT FROM c.body_sha256
           OR NEW.response_hash_basis IS DISTINCT FROM 'DECODED_HTTP_TEXT_UTF8'
           OR c.source_url IS DISTINCT FROM ('https://www.sec.gov/Archives/edgar/daily-index/'
              ||extract(year FROM e.expected_date)::int||'/QTR'||extract(quarter FROM e.expected_date)::int
              ||'/master.'||to_char(e.expected_date,'YYYYMMDD')||'.idx')
           OR NEW.retrieved_at<e.requested_at OR c.retrieved_at>NEW.retrieved_at THEN
            RAISE EXCEPTION 'SEC event binding mismatch';
        END IF;
    END IF;
    RETURN NEW;
END $$;
REVOKE ALL ON FUNCTION p03_pkg_rehearsal.sec_guard_execution(),
    p03_pkg_rehearsal.sec_guard_capture(), p03_pkg_rehearsal.sec_guard_event()
    FROM PUBLIC, anon, authenticated, service_role;
CREATE TRIGGER sec_execution_guard BEFORE INSERT OR UPDATE OR DELETE
    ON p03_pkg_rehearsal.br_control_execution_v1
    FOR EACH ROW EXECUTE FUNCTION p03_pkg_rehearsal.sec_guard_execution();
CREATE TRIGGER sec_capture_guard BEFORE UPDATE OR DELETE
    ON p03_pkg_rehearsal.br_bronze_capture_v1
    FOR EACH ROW EXECUTE FUNCTION p03_pkg_rehearsal.sec_guard_capture();
CREATE TRIGGER sec_event_guard BEFORE INSERT OR UPDATE OR DELETE
    ON p03_pkg_rehearsal.br_bronze_retrieval_event_v1
    FOR EACH ROW EXECUTE FUNCTION p03_pkg_rehearsal.sec_guard_event();
