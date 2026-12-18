"""Generate isolated synthetic rollback-only SQL (never deploy this fixture)."""

import hashlib
import re
import sys
from pathlib import Path

from scripts.p01_direct_receipt_candidate import BRIDGE, SOURCE, direct
from scripts.run_eodhd_finalizer import DEPENDENCIES

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests/fixtures"
PINS = {
    "p01_eodhd_route_dependencies.sql": "84786daf4d66219dd18f8dddc5b7640d5c3601ed99f8282aab4109efd85445fb",
    "p01_eodhd_claim_dependencies.sql": "1bbf2d3d4d99e3da64e2ecaa88eb88be24f11e6237a31857fc4bf5de93c2d246",
    "p01_eodhd_finalizer_dependencies.sql": "3688356f3f2f36f4f52200b637ae22a0e59f20bf0385a0956024756c49b5e274",
}
FIXTURE_SHA = "8fd2f36bb3c656cf46c902b41399ea522273f625b7c6919b3fe581c263fb33eb"


def sha(raw):
    return hashlib.sha256(raw.encode()).hexdigest()


def parity():
    case = (FIXTURES / "p01_eodhd_finalizer_parity.sql").read_text()
    if sha(case) != FIXTURE_SHA:
        raise ValueError("Parity fixture drift")
    old = "investment_os_internal.br_eodhd_finalize_receipt_v1(eid)"
    new = "investment_os_internal.br_eodhd_finalize_direct_v1(eid,NULL,NULL)"
    case = case.replace(old, new)
    marker = "        INSERT INTO net._http_response VALUES(variant,claimed,200,false,NULL,receipt::text);\n"
    if case.count(marker) != 1:
        raise ValueError("Fixture drift")
    case = case.replace(
        marker + "        proof := " + new + ";",
        marker
        + """
        IF variant<>6 THEN
            proof := investment_os_internal.br_eodhd_finalize_direct_v1(eid,NULL,NULL);
            IF proof->>'status' IS DISTINCT FROM 'PENDING' THEN RAISE EXCEPTION 'forged queue response'; END IF;
        END IF;
        proof := investment_os_internal.br_eodhd_finalize_direct_v1(eid,repeat('f',64),receipt);
        IF proof->>'status' IS DISTINCT FROM 'CLAIM_REJECTED' THEN RAISE EXCEPTION 'wrong receipt token'; END IF;
        proof := investment_os_internal.br_eodhd_finalize_direct_v1(eid,token,receipt);""",
    )
    case = case.replace(
        "        IF variant=3 THEN receipt :=",
        "        IF variant=1 THEN PERFORM set_config('p01.fixture_replay_receipt',receipt::text,true); END IF;\n        IF variant=3 THEN receipt :=",
    )
    case = case.replace(
        "br_eodhd_finalize_receipt_v1(uuid)", "br_eodhd_finalize_direct_v1(uuid,text,jsonb)"
    )
    return case


def fixture_tail():
    return """
DO $expiry$
DECLARE
    eid uuid := gen_random_uuid();
    now_at timestamptz := clock_timestamp();
    proof jsonb;
BEGIN
    INSERT INTO investment_os_internal.br_control_execution_v1
     (execution_id,process_id,slot_at,request_id,claim_sha256,requested_at,expires_at)
    VALUES(eid,'B.EODHD.IUIT.001',now_at-interval '4 seconds',100,
      encode(sha256(convert_to(repeat('e',64),'UTF8')),'hex'),
      now_at-interval '4 seconds',now_at-interval '1 second');
    INSERT INTO net._http_response VALUES(100,now_at,200,false,NULL,'{"status":"PASS"}');
    proof := investment_os_internal.br_eodhd_finalize_direct_v1(eid,NULL,NULL);
    IF proof->>'status' IS DISTINCT FROM 'FAILED' OR proof->>'reason' IS DISTINCT FROM 'RESPONSE_EXPIRED'
       OR EXISTS(SELECT 1 FROM investment_os_internal.br_bronze_retrieval_event_v1 WHERE execution_id=eid)
    THEN RAISE EXCEPTION 'EXPIRY_UNTRUSTED_QUEUE'; END IF;
END;
$expiry$;
DO $acl$
BEGIN
 IF has_function_privilege('anon','public.br_worker_submit_eodhd_receipt_v1(uuid,text,jsonb)','EXECUTE')
    OR has_function_privilege('authenticated','public.br_worker_submit_eodhd_receipt_v1(uuid,text,jsonb)','EXECUTE')
    OR NOT has_function_privilege('service_role','public.br_worker_submit_eodhd_receipt_v1(uuid,text,jsonb)','EXECUTE')
 THEN RAISE EXCEPTION 'DIRECT_ACL'; END IF;
END;
$acl$;
GRANT USAGE ON SCHEMA public, br_worker_private TO service_role;
SELECT set_config('p01.fixture_replay_id',(SELECT execution_id::text
    FROM investment_os_internal.br_control_execution_v1 WHERE request_id=1),true);
SET LOCAL ROLE service_role;
SET LOCAL request.jwt.claims='{"role":"authenticated"}';
DO $denied$
BEGIN
 IF public.br_worker_submit_eodhd_receipt_v1(gen_random_uuid(),repeat('1',64),'{}')->>'status'
    IS DISTINCT FROM 'CLAIM_REJECTED' THEN RAISE EXCEPTION 'JWT rejected'; END IF;
END;
$denied$;
SET LOCAL request.jwt.claims='{"role":"service_role"}';
DO $allowed$
BEGIN
 IF public.br_worker_submit_eodhd_receipt_v1(gen_random_uuid(),repeat('1',64),'{}')->>'status'
    IS DISTINCT FROM 'UNKNOWN_EXECUTION' THEN RAISE EXCEPTION 'service role route'; END IF;
 IF public.br_worker_submit_eodhd_receipt_v1(current_setting('p01.fixture_replay_id')::uuid,
    lpad('1',64,'0'),current_setting('p01.fixture_replay_receipt')::jsonb)->>'status' IS DISTINCT FROM 'ALREADY_RECORDED'
 THEN RAISE EXCEPTION 'authenticated terminal replay'; END IF;
 IF public.br_worker_submit_eodhd_receipt_v1(current_setting('p01.fixture_replay_id')::uuid,
    lpad('1',64,'0'),'{}')->>'status' IS DISTINCT FROM 'CLAIM_REJECTED'
 THEN RAISE EXCEPTION 'conflicting terminal replay'; END IF;
 IF public.br_worker_submit_eodhd_receipt_v1(gen_random_uuid(),repeat('1',64),NULL)->>'status'
    IS DISTINCT FROM 'CLAIM_REJECTED' THEN RAISE EXCEPTION 'expiry private'; END IF;
END;
$allowed$;
RESET ROLE;
"""


def build(prefix, artifacts=None, test_sql=None):
    if not re.fullmatch(r"p01d_[a-z0-9]{8}", prefix):
        raise ValueError("Invalid isolated schema prefix")
    chunks = [f"CREATE SCHEMA {prefix}_pub;", f"CREATE SCHEMA {prefix}_worker;"]
    for path, digest in PINS.items():
        raw = (FIXTURES / path).read_text()
        if sha(raw) != digest:
            raise ValueError("Fixture drift: " + path)
        chunks.append(raw)
    for _, path, digest in DEPENDENCIES:
        raw = (ROOT / path).read_text()
        if sha(raw) != digest:
            raise ValueError("Dependency drift: " + path)
        chunks.append(raw)
    if artifacts is None:
        chunks.extend([direct(SOURCE.read_text()), BRIDGE])
    else:
        chunks.extend(artifacts)
    if test_sql is None:
        chunks.extend([parity(), fixture_tail()])
    else:
        chunks.append(test_sql)
    sql = "\n".join(chunks)
    for old, new in (
        ("investment_os_internal", prefix + "_internal"),
        ("vault", prefix + "_vault"),
        ("net", prefix + "_net"),
        ("br_worker_private", prefix + "_worker"),
        ("public", prefix + "_pub"),
    ):
        sql = re.sub(r"\b" + old + r"(?=\.|\s*;|\s*,|\s+TO\b)", new, sql)
    # No actual writes: exact same SQL shapes in fresh synthetic namespaces only.
    return (
        "BEGIN; SET LOCAL lock_timeout='2s'; SET LOCAL statement_timeout='30s';\n"
        + sql
        + "\nSELECT 'PASS_DIRECT_RECEIPT_ROLLBACK' AS outcome; ROLLBACK;"
    )


if __name__ == "__main__":
    print(build(sys.argv[1]))
