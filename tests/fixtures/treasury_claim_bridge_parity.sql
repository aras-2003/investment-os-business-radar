-- Isolated synthetic data and roles only; no real queue or network.
DO $setup$
DECLARE
    t timestamptz := statement_timestamp();
    p text := 'B.TREASURY.CAPTURE.001';
BEGIN
    INSERT INTO investment_os_internal.br_control_execution_v1
        (execution_id,process_id,slot_at,request_id,claim_sha256,requested_at,expires_at)
    VALUES
        ('00000000-0000-4000-8000-000000000011',p,t,9001,
         encode(sha256(convert_to(repeat('a',64),'UTF8')),'hex'),t,t+interval '2 minutes'),
        ('00000000-0000-4000-8000-000000000012','B.OTHER.CAPTURE.001',t,9002,
         encode(sha256(convert_to(repeat('b',64),'UTF8')),'hex'),t,t+interval '2 minutes'),
        ('00000000-0000-4000-8000-000000000013',p,t-interval '1 day',9003,
         encode(sha256(convert_to(repeat('c',64),'UTF8')),'hex'),
         t-interval '1 day',t-interval '1 day'+interval '2 minutes');
    INSERT INTO vault.decrypted_secrets VALUES ('br_control_treasury_route_v1',
        '{"process_id":"B.TREASURY.CAPTURE.001","source_profile":"US_TREASURY_STATIC","approved":false}');
    IF public.br_worker_claim_treasury_v1('00000000-0000-4000-8000-000000000011',repeat('a',64))
    THEN RAISE EXCEPTION 'BRIDGE_OWNER_BYPASS'; END IF;
    IF has_schema_privilege('service_role','investment_os_internal','USAGE')
       OR has_any_column_privilege('service_role','investment_os_internal.br_control_execution_v1','SELECT,UPDATE')
       OR has_any_column_privilege('service_role','investment_os_internal.br_bronze_capture_v1','SELECT,INSERT')
       OR has_function_privilege('service_role',
           'investment_os_internal.br_control_claim_execution_v1(uuid,text,text)','EXECUTE')
    THEN RAISE EXCEPTION 'BRIDGE_BROAD_ACCESS'; END IF;
    IF EXISTS (SELECT 1 FROM unnest(ARRAY['anon','authenticated']) r
        WHERE has_schema_privilege(r,'br_worker_private','USAGE')
        OR has_function_privilege(r,'public.br_worker_claim_treasury_v1(uuid,text)','EXECUTE')
        OR has_function_privilege(r,'br_worker_private.claim_treasury_v1(uuid,text)','EXECUTE'))
    THEN RAISE EXCEPTION 'BRIDGE_CLIENT_ACL'; END IF;
END;
$setup$;
SET LOCAL ROLE service_role;
SELECT set_config('request.jwt.claims','{"role":"service_role"}',true);
DO $denied$
BEGIN
    IF public.br_worker_claim_treasury_v1('00000000-0000-4000-8000-000000000011',repeat('a',64))
    THEN RAISE EXCEPTION 'BRIDGE_UNAPPROVED'; END IF;
END;
$denied$;
RESET ROLE;
UPDATE vault.decrypted_secrets SET decrypted_secret=
    '{"process_id":"B.TREASURY.CAPTURE.001","source_profile":"US_TREASURY_STATIC","approved":true}'
WHERE name='br_control_treasury_route_v1';
SET LOCAL ROLE service_role;
SELECT set_config('request.jwt.claims','{"role":"anon"}',true);
DO $wrong_claims$
BEGIN
    IF public.br_worker_claim_treasury_v1('00000000-0000-4000-8000-000000000011',repeat('a',64))
    THEN RAISE EXCEPTION 'BRIDGE_WRONG_JWT_ROLE'; END IF;
END;
$wrong_claims$;
SELECT set_config('request.jwt.claims','{"role":"service_role"}',true);
DO $valid$
BEGIN
    IF public.br_worker_claim_treasury_v1('00000000-0000-4000-8000-000000000011',repeat('d',64))
       OR public.br_worker_claim_treasury_v1('00000000-0000-4000-8000-000000000012',repeat('b',64))
       OR public.br_worker_claim_treasury_v1('00000000-0000-4000-8000-000000000013',repeat('c',64))
    THEN RAISE EXCEPTION 'BRIDGE_INVALID_CLAIM'; END IF;
    IF NOT public.br_worker_claim_treasury_v1('00000000-0000-4000-8000-000000000011',repeat('a',64))
    THEN RAISE EXCEPTION 'BRIDGE_VALID_CLAIM'; END IF;
    IF public.br_worker_claim_treasury_v1('00000000-0000-4000-8000-000000000011',repeat('a',64))
    THEN RAISE EXCEPTION 'BRIDGE_REPLAY'; END IF;
END;
$valid$;
RESET ROLE;
DO $verify$
BEGIN
    IF (SELECT count(*) FROM investment_os_internal.br_control_execution_v1
        WHERE request_id BETWEEN 9001 AND 9003 AND claimed_at IS NOT NULL) <> 1
    THEN RAISE EXCEPTION 'BRIDGE_CLAIM_COUNT'; END IF;
END;
$verify$;
DELETE FROM investment_os_internal.br_control_execution_v1 WHERE request_id BETWEEN 9001 AND 9003;
DELETE FROM vault.decrypted_secrets WHERE name='br_control_treasury_route_v1';
