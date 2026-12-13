"""Isolated exact smoke transaction rehearsal; synthetic transport and Vault only."""

from scripts.treasury_smoke_candidate import (
    execution_id,
    make_dispatch,
    make_finalize,
    make_readback,
    terminal_status,
    validate_readback,
)

MOCK_UPDATE = """ALTER TABLE vault.decrypted_secrets
    ADD COLUMN id uuid NOT NULL DEFAULT gen_random_uuid() UNIQUE;
CREATE FUNCTION vault.update_secret(uuid,text,text DEFAULT NULL,text DEFAULT NULL,uuid DEFAULT NULL)
RETURNS void LANGUAGE plpgsql AS $mock$
BEGIN
    UPDATE vault.decrypted_secrets SET decrypted_secret=$2 WHERE id=$1;
    IF NOT FOUND THEN RAISE EXCEPTION 'MOCK_VAULT_MISSING'; END IF;
END;
$mock$;
"""

RECEIPT = """DO $receipt$
DECLARE
    a investment_os_internal.br_control_execution_v1%ROWTYPE;
    q net.mock_queue%ROWTYPE;
    acquired timestamptz;
    bytes bytea;
    payload jsonb;
BEGIN
    SELECT * INTO STRICT a FROM investment_os_internal.br_control_execution_v1;
    SELECT * INTO STRICT q FROM net.mock_queue WHERE id=a.request_id;
    IF q.url IS DISTINCT FROM
        'https://xxxxxxxxxxxxxxxxxxxx.supabase.co/functions/v1/br-treasury-worker-v1'
       OR q.body->>'execution_id' IS DISTINCT FROM a.execution_id::text
       OR q.body->>'process_id' IS DISTINCT FROM a.process_id
       OR q.timeout_ms<>20000
    THEN RAISE EXCEPTION 'SMOKE_FIXTURE_DISPATCH'; END IF;
    IF NOT investment_os_internal.br_control_claim_execution_v1(
        a.execution_id,a.process_id,q.headers->>'x-br-claim-token')
    THEN RAISE EXCEPTION 'SMOKE_FIXTURE_CLAIM'; END IF;
    IF investment_os_internal.br_control_claim_execution_v1(
        a.execution_id,a.process_id,q.headers->>'x-br-claim-token')
    THEN RAISE EXCEPTION 'SMOKE_FIXTURE_REPLAY_CLAIM'; END IF;
    acquired:=clock_timestamp();
    bytes:=convert_to(
        '<QR_BC_CM><LIST_G_WEEK_OF_MONTH><G_WEEK_OF_MONTH><LIST_G_NEW_DATE>'
        || '<G_NEW_DATE><BID_CURVE_DATE>'
        || upper(to_char((acquired AT TIME ZONE 'UTC')::date-1,'DD-MON-YY'))
        || '</BID_CURVE_DATE><LIST_G_BC_CAT><G_BC_CAT>'
        || '<BC_3MONTH>4.25</BC_3MONTH><BC_2YEAR>4.0</BC_2YEAR>'
        || '<BC_10YEAR>3.75</BC_10YEAR><BC_30YEAR>4.5</BC_30YEAR>'
        || '</G_BC_CAT></LIST_G_BC_CAT></G_NEW_DATE>'
        || '</LIST_G_NEW_DATE></G_WEEK_OF_MONTH></LIST_G_WEEK_OF_MONTH></QR_BC_CM>',
        'UTF8');
    payload:=jsonb_build_object(
        'status','PASS','execution_id',a.execution_id,'process_id',a.process_id,
        'source_url','https://home.treasury.gov/sites/default/files/interest-rates/yield.xml',
        'media_type','application/xml','body_bytes',octet_length(bytes),
        'body_sha256',encode(sha256(bytes),'hex'),
        'body_base64',replace(encode(bytes,'base64'),chr(10),''),
        'retrieved_at',to_char(acquired AT TIME ZONE 'UTC','YYYY-MM-DD"T"HH24:MI:SS.US"Z"'));
    INSERT INTO net._http_response VALUES (a.request_id,200,false,NULL,acquired,payload::text);
END;
$receipt$;
"""


def rehearse(sql, commit, expected, route_extra):
    def execute(body, *, extra=route_extra, failure=None):
        return sql(body, fingerprint=expected, extra=extra, failure=failure)

    sql(MOCK_UPDATE)
    dispatch = make_dispatch(commit)
    execute(dispatch.removesuffix("COMMIT;\n") + "ROLLBACK;\n")
    sql("SELECT count(*) FROM net.mock_queue;", "0")
    sql("SELECT count(*) FROM investment_os_internal.br_control_execution_v1;", "0")
    ident = execution_id(execute(dispatch))
    bound = (*route_extra, "-v", f"execution_id={ident}")
    wrong = (*route_extra, "-v", "execution_id=00000000-0000-4000-8000-000000000001")
    execute(make_finalize(), extra=wrong, failure="TREASURY_SMOKE_BINDING")
    execute(dispatch, failure="TREASURY_BRIDGE_BASELINE")
    sql("SELECT count(*) FROM net.mock_queue;", "1")
    if terminal_status(execute(make_finalize(), extra=bound)) != "PENDING":
        raise ValueError("Treasury smoke should await response")
    sql(RECEIPT)
    if terminal_status(execute(make_finalize(), extra=bound)) != "SUCCEEDED":
        raise ValueError("Treasury smoke synthetic completion failed")
    result = validate_readback(execute(make_readback(), extra=bound), ident)
    if terminal_status(execute(make_finalize(), extra=bound)) != "SUCCEEDED":
        raise ValueError("Treasury smoke finalizer replay failed")
    if validate_readback(execute(make_readback(), extra=bound), ident) != result:
        raise ValueError("Treasury smoke replay changed evidence")
    sql("SELECT count(*) FROM investment_os_internal.br_bronze_capture_v1;", "1")
    sql("SELECT count(*) FROM net.mock_queue;", "1")
    print("PASS: one-shot Treasury smoke rollback, exact binding, completion and replay")
