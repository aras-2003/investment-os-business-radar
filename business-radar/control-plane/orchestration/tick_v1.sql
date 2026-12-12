-- One shared scheduled entrypoint; the first admitted process is Treasury.
CREATE FUNCTION investment_os_internal.br_control_tick_v1()
RETURNS jsonb
LANGUAGE plpgsql
VOLATILE
SECURITY INVOKER
SET search_path = ''
AS $function$
DECLARE
    process_code constant text := 'B.TREASURY.CAPTURE.001';
    pending_ids uuid[];
BEGIN
    -- Share the dispatch lock, so a tick and a manual dispatch cannot race.
    IF NOT pg_try_advisory_xact_lock(hashtextextended(process_code,0)) THEN
        RETURN jsonb_build_object('status','BUSY');
    END IF;
    SELECT array_agg(execution_id) INTO pending_ids
    FROM (
        SELECT execution_id FROM investment_os_internal.br_control_execution_v1
        WHERE process_id=process_code AND state='REQUESTED'
        ORDER BY requested_at,execution_id LIMIT 2
    ) pending;
    IF cardinality(pending_ids) > 1 THEN
        RAISE EXCEPTION 'CONTROL_TICK_MULTIPLE_PENDING';
    END IF;
    IF cardinality(pending_ids) = 1 THEN
        -- Completion checks current source approval, even with new dispatch disabled.
        RETURN investment_os_internal.br_control_finalize_execution_v2(pending_ids[1]);
    END IF;
    RETURN investment_os_internal.br_control_dispatch_execution_v1(process_code);
END;
$function$;
REVOKE ALL ON FUNCTION investment_os_internal.br_control_tick_v1()
    FROM PUBLIC, anon, authenticated, service_role;
