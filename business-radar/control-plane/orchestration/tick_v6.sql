-- Four explicitly admitted routes, preserving the original three priorities and cron command.
CREATE OR REPLACE FUNCTION investment_os_internal.br_control_tick_v1()
RETURNS jsonb
LANGUAGE plpgsql
VOLATILE
SECURITY INVOKER
SET search_path = ''
AS $function$
DECLARE
    treasury constant text := 'B.TREASURY.CAPTURE.001';
    nbp constant text := 'B.NBP.CAPTURE.001';
    bls constant text := 'B.BLS.CAPTURE.001';
    iuit constant text := 'B.EODHD.IUIT.001';
    pending record;
    treasury_result jsonb;
    nbp_result jsonb;
    bls_result jsonb;
    iuit_result jsonb;
    tick_at timestamptz;
BEGIN
    IF NOT pg_try_advisory_xact_lock(hashtextextended('br.shared.scheduler',0))
       OR NOT pg_try_advisory_xact_lock(hashtextextended(treasury,0))
       OR NOT pg_try_advisory_xact_lock(hashtextextended(nbp,0))
       OR NOT pg_try_advisory_xact_lock(hashtextextended(bls,0))
       OR NOT pg_try_advisory_xact_lock(hashtextextended(iuit,0)) THEN
        RETURN jsonb_build_object('status','BUSY');
    END IF;
    -- Reject duplicate or unadmitted pending routes before any side effects.
    IF EXISTS (
        SELECT process_id FROM investment_os_internal.br_control_execution_v1
        WHERE state='REQUESTED' GROUP BY process_id
        HAVING count(*)>1 OR process_id NOT IN (treasury,nbp,bls,iuit)
    ) THEN RAISE EXCEPTION 'CONTROL_TICK_INVALID_PENDING'; END IF;
    IF EXISTS (SELECT 1 FROM investment_os_internal.br_control_execution_v1
        WHERE state='REQUESTED' AND (
            (process_id=treasury AND transport_kind IS DISTINCT FROM 'EDGE_CLAIM')
            OR (process_id=nbp AND transport_kind IS DISTINCT FROM 'DIRECT_PAIR')
            OR (process_id=bls AND transport_kind IS DISTINCT FROM 'DIRECT_SINGLE')
            OR (process_id=iuit AND (transport_kind IS DISTINCT FROM 'EDGE_CLAIM'
                OR response_role IS DISTINCT FROM 'RECEIPT'))
        )
    ) THEN RAISE EXCEPTION 'CONTROL_TICK_WRONG_TRANSPORT'; END IF;
    SELECT execution_id,process_id,transport_kind INTO pending
    FROM investment_os_internal.br_control_execution_v1
    WHERE state='REQUESTED' ORDER BY requested_at,execution_id LIMIT 1;
    IF FOUND THEN
        IF pending.process_id=treasury AND pending.transport_kind='EDGE_CLAIM' THEN
            RETURN investment_os_internal.br_control_finalize_execution_v3(pending.execution_id)
                ||jsonb_build_object('process_id',treasury);
        ELSIF pending.process_id=nbp AND pending.transport_kind='DIRECT_PAIR' THEN
            RETURN investment_os_internal.br_control_finish_nbp_pair_v1(pending.execution_id)
                ||jsonb_build_object('process_id',nbp);
        ELSIF pending.process_id=bls AND pending.transport_kind='DIRECT_SINGLE' THEN
            RETURN investment_os_internal.br_control_finish_bls_single_v1(pending.execution_id)
                ||jsonb_build_object('process_id',bls);
        ELSIF pending.process_id=iuit AND pending.transport_kind='EDGE_CLAIM' THEN
            RETURN investment_os_internal.br_eodhd_finalize_direct_v1(pending.execution_id,NULL,NULL)
                ||jsonb_build_object('process_id',iuit);
        END IF;
        RAISE EXCEPTION 'CONTROL_TICK_WRONG_TRANSPORT';
    END IF;
    treasury_result:=investment_os_internal.br_control_dispatch_execution_v1(treasury);
    IF treasury_result->>'status' NOT IN ('BLOCKED_CONFIGURATION','BLOCKED_AUTHORIZATION',
        'DISABLED','NOT_DUE','SLOT_USED') THEN
        RETURN treasury_result||jsonb_build_object('process_id',treasury);
    END IF;
    nbp_result:=investment_os_internal.br_control_dispatch_nbp_pair_v1();
    IF nbp_result->>'status' NOT IN ('BLOCKED_CONFIGURATION','BLOCKED_AUTHORIZATION',
        'PENDING_OR_LEGACY_ACTIVE','DAILY_REQUEST_CAP','NO_DUE_OCCURRENCE',
        'BLOCKED_OCCURRENCE','SLOT_ALREADY_ATTEMPTED') THEN
        RETURN nbp_result||jsonb_build_object('process_id',nbp);
    END IF;
    bls_result:=investment_os_internal.br_control_dispatch_bls_single_v1();
    IF bls_result->>'status' NOT IN ('BLOCKED_CONFIGURATION','BLOCKED_AUTHORIZATION','BLOCKED_LEGACY_ROUTE',
        'PENDING_OR_LEGACY_ACTIVE','DAILY_REQUEST_CAP','NO_DUE_OCCURRENCE',
        'BLOCKED_OCCURRENCE','SLOT_ALREADY_ATTEMPTED') THEN
        RETURN bls_result||jsonb_build_object('process_id',bls);
    END IF;
    tick_at:=clock_timestamp();
    iuit_result:=investment_os_internal.br_eodhd_reconcile_iuit_v1(tick_at);
    IF iuit_result->>'status' IS DISTINCT FROM 'IDLE' THEN
        RETURN iuit_result||jsonb_build_object('process_id',iuit);
    END IF;
    iuit_result:=investment_os_internal.br_eodhd_dispatch_iuit_v1(tick_at);
    IF iuit_result->>'status' NOT IN ('BLOCKED_CONFIGURATION','BLOCKED_AUTHORIZATION',
        'NOT_DUE','SLOT_USED','DAILY_REQUEST_CAP') THEN
        RETURN iuit_result||jsonb_build_object('process_id',iuit);
    END IF;
    RETURN jsonb_build_object('status','IDLE','treasury',treasury_result->>'status',
        'nbp',nbp_result->>'status','bls',bls_result->>'status','iuit',iuit_result->>'status');
END;
$function$;
REVOKE ALL ON FUNCTION investment_os_internal.br_control_tick_v1()
    FROM PUBLIC, anon, authenticated, service_role;
