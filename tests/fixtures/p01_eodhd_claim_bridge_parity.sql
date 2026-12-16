-- Disposable fixture only, after admitted EODHD closure and existing private bridge schema.
DO $setup$
DECLARE t timestamptz;
BEGIN
    t:=clock_timestamp();
    INSERT INTO investment_os_internal.br_control_execution_v1
        (execution_id,process_id,slot_at,request_id,claim_sha256,requested_at,expires_at)
    VALUES
        ('00000000-0000-4000-8000-000000000091','B.EODHD.IUIT.001',t,9001,
         encode(sha256(convert_to(repeat('a',64),'UTF8')),'hex'),t,t+interval '2 minutes'),
        ('00000000-0000-4000-8000-000000000092','B.OTHER.CAPTURE.001',t,9002,
         encode(sha256(convert_to(repeat('b',64),'UTF8')),'hex'),t,t+interval '2 minutes'),
        ('00000000-0000-4000-8000-000000000093','B.EODHD.IUIT.001',t-interval '4 minutes',9003,
         encode(sha256(convert_to(repeat('c',64),'UTF8')),'hex'),t-interval '4 minutes',t-interval '2 minutes');
    IF public.br_worker_claim_eodhd_v1('00000000-0000-4000-8000-000000000091',repeat('a',64))
        ->'allowed' IS DISTINCT FROM 'false'::jsonb THEN RAISE EXCEPTION 'OWNER_BYPASS'; END IF;
    IF EXISTS (SELECT 1 FROM unnest(ARRAY['anon','authenticated']) r
        WHERE has_function_privilege(r,'public.br_worker_claim_eodhd_v1(uuid,text)','EXECUTE')
        OR has_function_privilege(r,'br_worker_private.claim_eodhd_v1(uuid,text)','EXECUTE'))
        OR has_function_privilege('service_role',
            'investment_os_internal.br_eodhd_claim_and_reserve_v1(uuid,text)','EXECUTE')
        OR has_schema_privilege('service_role','investment_os_internal','USAGE')
        OR has_any_column_privilege('service_role','investment_os_internal.br_control_execution_v1','SELECT,UPDATE')
        THEN RAISE EXCEPTION 'BROAD_ACCESS'; END IF;
END;
$setup$;
SET LOCAL ROLE service_role;
SELECT set_config('request.jwt.claims','{"role":"anon"}',true);
DO $denied$
BEGIN
    IF public.br_worker_claim_eodhd_v1('00000000-0000-4000-8000-000000000091',repeat('a',64))
        ->'allowed' IS DISTINCT FROM 'false'::jsonb THEN RAISE EXCEPTION 'WRONG_JWT_ROLE'; END IF;
END;
$denied$;
SELECT set_config('request.jwt.claims','{"role":"service_role"}',true);
DO $valid$
DECLARE proof jsonb;
BEGIN
    IF public.br_worker_claim_eodhd_v1('00000000-0000-4000-8000-000000000091',repeat('d',64))
        ->'allowed' IS DISTINCT FROM 'false'::jsonb
        OR public.br_worker_claim_eodhd_v1('00000000-0000-4000-8000-000000000092',repeat('b',64))
        ->'allowed' IS DISTINCT FROM 'false'::jsonb
        OR public.br_worker_claim_eodhd_v1('00000000-0000-4000-8000-000000000093',repeat('c',64))
        ->'allowed' IS DISTINCT FROM 'false'::jsonb
        THEN RAISE EXCEPTION 'INVALID_CLAIM'; END IF;
    proof:=public.br_worker_claim_eodhd_v1('00000000-0000-4000-8000-000000000091',repeat('a',64));
    IF NOT (proof @> '{"allowed":true,"ticker":"IUIT","symbol":"IUIT.LSE","reserved_calls":2}'::jsonb)
        THEN RAISE EXCEPTION 'VALID_CLAIM_REJECTED'; END IF;
    IF public.br_worker_claim_eodhd_v1('00000000-0000-4000-8000-000000000091',repeat('a',64))
        ->'allowed' IS DISTINCT FROM 'false'::jsonb THEN RAISE EXCEPTION 'REPLAY'; END IF;
END;
$valid$;
RESET ROLE;
DO $verify$
BEGIN
    IF (SELECT count(*) FROM investment_os_internal.br_control_execution_v1 WHERE claimed_at IS NOT NULL)<>1
        OR (SELECT count(*) FROM investment_os_internal.eodhd_capture_transport_tickets_v1)<>1
        OR (SELECT sum(reserved_calls) FROM investment_os_internal.eodhd_quota_daily)<>2
        THEN RAISE EXCEPTION 'CLAIM_QUOTA_CARDINALITY'; END IF;
END;
$verify$;
