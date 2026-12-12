-- Synthetic bound responses only; no source access.
DO $test$
DECLARE
    e investment_os_internal.br_control_execution_v1%ROWTYPE;
    g jsonb;
BEGIN
    SELECT * INTO STRICT e FROM investment_os_internal.br_control_execution_v1
    WHERE process_id='B.NBP.CAPTURE.001' AND state='REQUESTED';
    g:=investment_os_internal.br_control_read_nbp_pair_v1(e.execution_id);
    IF g->>'status'<>'PENDING' THEN RAISE EXCEPTION 'PAIR_NOT_PENDING'; END IF;
    INSERT INTO net._http_response VALUES
        (e.request_id,200,'application/json; charset=utf-8',false,NULL,e.requested_at,'{}');
    g:=investment_os_internal.br_control_read_nbp_pair_v1(e.execution_id);
    IF g->>'status'<>'PENDING' THEN RAISE EXCEPTION 'SINGLE_RESPONSE_ACCEPTED'; END IF;
    INSERT INTO net._http_response VALUES
        (e.secondary_request_id,200,'text/html; charset=UTF-8',false,NULL,e.requested_at,'<html/>');
    g:=investment_os_internal.br_control_read_nbp_pair_v1(e.execution_id);
    IF g->>'status'<>'READY' OR g->>'representation'<>'PG_NET_DECODED_UTF8'
       OR g->>'api_sha256' IS DISTINCT FROM encode(sha256(convert_to('{}','UTF8')),'hex')
       OR g ? 'body' THEN RAISE EXCEPTION 'PAIR_EVIDENCE'; END IF;
    UPDATE net._http_response SET content_type='text/plain' WHERE id=e.request_id;
    g:=investment_os_internal.br_control_read_nbp_pair_v1(e.execution_id);
    IF g->>'status'<>'RESPONSE_INVALID' THEN RAISE EXCEPTION 'MEDIA_GATE'; END IF;
    UPDATE net._http_response SET content_type='application/json',created=e.requested_at-interval '1 second'
    WHERE id=e.request_id;
    g:=investment_os_internal.br_control_read_nbp_pair_v1(e.execution_id);
    IF g->>'status'<>'RESPONSE_INVALID' THEN RAISE EXCEPTION 'TRANSPORT_TIME_GATE'; END IF;
    UPDATE net._http_response SET created=e.requested_at WHERE id=e.request_id;
    UPDATE public.ci_nbp_occurrence SET status='RESOLVED';
    g:=investment_os_internal.br_control_read_nbp_pair_v1(e.execution_id);
    IF g->>'status'<>'OCCURRENCE_NOT_DUE' THEN RAISE EXCEPTION 'OCCURRENCE_GATE'; END IF;
    UPDATE public.ci_nbp_occurrence SET status='DUE';
    UPDATE vault.decrypted_secrets SET decrypted_secret=jsonb_set(
        decrypted_secret::jsonb,'{enabled}','false'::jsonb)::text;
    g:=investment_os_internal.br_control_read_nbp_pair_v1(e.execution_id);
    IF g->>'status'<>'READY' THEN RAISE EXCEPTION 'DISABLED_COMPLETION_GATE'; END IF;
    UPDATE vault.decrypted_secrets SET decrypted_secret=jsonb_set(
        decrypted_secret::jsonb,'{approved}','false'::jsonb)::text;
    g:=investment_os_internal.br_control_read_nbp_pair_v1(e.execution_id);
    IF g->>'status'<>'AUTHORIZATION_REVOKED' THEN RAISE EXCEPTION 'REVOKED_GATE'; END IF;
    UPDATE vault.decrypted_secrets SET decrypted_secret=jsonb_set(
        decrypted_secret::jsonb,'{approved}','true'::jsonb)::text;
    UPDATE investment_os_internal.br_control_execution_v1
    SET slot_at=e.requested_at-interval '20 minutes',
        requested_at=e.requested_at-interval '20 minutes',
        expires_at=e.requested_at-interval '10 minutes'
    WHERE execution_id=e.execution_id;
    g:=investment_os_internal.br_control_read_nbp_pair_v1(e.execution_id);
    IF g->>'status'<>'RESPONSE_EXPIRED' THEN RAISE EXCEPTION 'EXPIRY_GATE'; END IF;
    IF NOT EXISTS (SELECT 1 FROM investment_os_internal.br_control_execution_v1
        WHERE execution_id=e.execution_id AND state='REQUESTED' AND result_ref IS NULL)
    THEN RAISE EXCEPTION 'READ_MARKED_SUCCESS'; END IF;
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname IN ('anon','authenticated','service_role')
        AND has_function_privilege(oid,'investment_os_internal.br_control_read_nbp_pair_v1(uuid)','EXECUTE'))
    THEN RAISE EXCEPTION 'READ_ACL'; END IF;
END
$test$;
