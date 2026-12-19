"""Install only the seven qualified direct receipt/helper SQL artifacts, never tick v6."""

import re
from datetime import datetime

from scripts.eodhd_direct_profiles import DIRECT_PROFILES
from scripts.eodhd_dispatch_profiles import DISPATCH_PROFILES
from scripts.eodhd_runtime_bridge import BOUNDARY, BRIDGES, CRON, IDLE, PRESERVED, _block
from scripts.eodhd_runtime_bridge_release import FINGERPRINT, canonical
from scripts.eodhd_stage_release import TABLE
from scripts.eodhd_stage_target import LOCKS, PREFIX
from scripts.release_evidence import SHA, digest, read_commit_file, verify_main

PACKAGE = "EODHD_DIRECT_SQL"
SCOPE = "EODHD_DISABLED_DIRECT_SQL_PRODUCTION_RELEASE_V1"
HEX = re.compile(r"[0-9a-f]{64}")
PROFILES = list(DIRECT_PROFILES.values()) + [
    p for key, p in DISPATCH_PROFILES.items() if key != "bounded_control_tick_v6"
]
SIGNATURES = (
    "investment_os_internal.br_eodhd_validate_direct_v1(investment_os_internal.br_control_execution_v1,jsonb,jsonb,timestamptz)",
    "investment_os_internal.br_eodhd_terminal_proof_v1(investment_os_internal.br_control_execution_v1,text,date)",
    "investment_os_internal.br_eodhd_finalize_direct_v1(uuid,text,jsonb)",
    "br_worker_private.submit_eodhd_receipt_v1(uuid,text,jsonb)",
    "public.br_worker_submit_eodhd_receipt_v1(uuid,text,jsonb)",
    "investment_os_internal.br_eodhd_plan_iuit_slot_v1(timestamptz)",
    "investment_os_internal.br_eodhd_dispatch_iuit_v1(timestamptz)",
    "investment_os_internal.br_eodhd_reconcile_iuit_v1(timestamptz)",
)
VALUES = ",".join(
    f"('{s}',{'true' if i in (3, 4) else 'false'},{'true' if i == 3 else 'false'})"
    for i, s in enumerate(SIGNATURES)
)
REVIEWS = {"exact_source", "target_baseline", "hosted_inverse", "inactive_only", "acl"}
HOLD = """IF EXISTS (SELECT 1 FROM vault.decrypted_secrets
 WHERE name='br_control_eodhd_wake_iuit_v1')
 THEN RAISE EXCEPTION 'P01_DIRECT_WAKE_CONFIG_PRESENT'; END IF;"""
ABSENT = f"""IF EXISTS (SELECT 1 FROM (VALUES {VALUES}) s(sig,service,definer)
 WHERE to_regprocedure(s.sig) IS NOT NULL)
 THEN RAISE EXCEPTION 'P01_DIRECT_ALREADY_PRESENT'; END IF;"""
ACL = f"""IF EXISTS (SELECT 1 FROM (VALUES {VALUES}) s(sig,service,definer)
 LEFT JOIN pg_proc p ON p.oid=to_regprocedure(s.sig)
 WHERE p.oid IS NULL OR pg_get_userbyid(p.proowner)<>'postgres'
 OR p.prosecdef<>s.definer OR ('search_path=""'=ANY(p.proconfig)) IS DISTINCT FROM true
 OR has_function_privilege('service_role',p.oid,'EXECUTE') IS DISTINCT FROM s.service
 OR has_function_privilege('anon',p.oid,'EXECUTE')
 OR has_function_privilege('authenticated',p.oid,'EXECUTE')
 OR EXISTS (SELECT 1 FROM aclexplode(coalesce(p.proacl,acldefault('f',p.proowner))) a
 WHERE a.grantee<>p.proowner AND (NOT s.service OR
 a.grantee<>(SELECT oid FROM pg_roles WHERE rolname='service_role') OR a.is_grantable)))
 THEN RAISE EXCEPTION 'P01_DIRECT_ACL'; END IF;"""
NEW_FINGERPRINT = f"""SELECT encode(sha256(convert_to(jsonb_agg(jsonb_build_array(
 s.sig,pg_get_functiondef(p.oid),pg_get_userbyid(p.proowner),p.proacl::text,
 p.prosecdef,p.proconfig) ORDER BY s.sig)::text,'UTF8')),'hex')
 FROM (VALUES {VALUES}) s(sig,service,definer) JOIN pg_proc p ON p.oid=to_regprocedure(s.sig)"""
BASELINE = f"""SELECT encode(sha256(convert_to(jsonb_build_array(
 ({FINGERPRINT}),({PRESERVED}),({CRON}),
 pg_get_functiondef('investment_os_internal.br_control_tick_v1()'::regprocedure),
 (SELECT jsonb_agg(jsonb_build_array(pg_get_functiondef(p.oid),pg_get_userbyid(p.proowner),
 p.proacl::text) ORDER BY p.oid) FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace
 WHERE n.nspname='br_worker_private'
 AND p.oid<>coalesce(to_regprocedure('{SIGNATURES[3]}')::oid,0)),
 (SELECT jsonb_build_array(pg_get_userbyid(nspowner),nspacl::text)
 FROM pg_namespace WHERE nspname='br_worker_private'))::text,'UTF8')),'hex')"""
INVERSE = "".join(f"DROP FUNCTION {s};\n" for s in reversed(SIGNATURES))


def source(commit, read=read_commit_file):
    if not SHA.fullmatch(commit):
        raise ValueError("Invalid source commit")
    pins, sql = {}, []
    for profile in PROFILES:
        path = profile["source"]
        raw = read(commit, path)
        pins[path] = digest(raw)
        if pins[path] != profile["sha256"]:
            raise ValueError("Direct artifact drift")
        sql.append(raw.decode())
    return pins, "\n".join(sql) + "\n"


def candidate_digest(commit, read=read_commit_file):
    pins, _ = source(commit, read)
    return digest(canonical({"commit": commit, "scope": SCOPE, "artifacts": pins}))


def verify(repo, commit, run_id):
    verify_main(repo, commit, run_id)
    return candidate_digest(commit)


def validate_evidence(e, commit, candidate, now):
    if (
        e["scope"] != SCOPE
        or e["commit"] != commit
        or not SHA.fullmatch(commit)
        or e["candidate_sha256"] != candidate
        or not HEX.fullmatch(candidate)
        or not re.fullmatch(r"[a-z0-9]{20}", e["project_ref"])
        or not re.fullmatch(r"[a-z0-9]{20}", e["test_project_ref"])
        or e["project_ref"] == e["test_project_ref"]
        or e["activation_allowed"] is not False
        or e["transport_hold"] is not True
        or e["test_status"] != "HOSTED_INVERSE_PASS"
        or not HEX.fullmatch(e["baseline_sha256"])
        or not HEX.fullmatch(e["test_receipt_sha256"])
    ):
        raise ValueError("Direct SQL identity")
    stamp = datetime.fromisoformat(e["reviewed_at"])
    reviews = e["reviews"]
    if (
        stamp.tzinfo is None
        or not 0 <= (now - stamp).total_seconds() <= 86400
        or not isinstance(reviews, dict)
        or set(reviews) != REVIEWS
        or not all(isinstance(v, str) and v.strip() for v in reviews.values())
        or not isinstance(e["rulesets"], dict)
    ):
        raise ValueError("Direct SQL review")


def baseline_guard(pin):
    if not HEX.fullmatch(pin):
        raise ValueError("Invalid baseline SHA")
    return _block(
        BOUNDARY
        + BRIDGES
        + HOLD
        + f"IF ({BASELINE}) IS DISTINCT FROM '{pin}' THEN RAISE EXCEPTION 'P01_DIRECT_DRIFT'; END IF;"
    )


def plan(commit, pin, read=read_commit_file):
    _, forward = source(commit, read)
    guard = baseline_guard(pin)
    locks = _block("""IF NOT pg_try_advisory_xact_lock(hashtextextended('br.shared.scheduler',0))
 OR NOT pg_try_advisory_xact_lock(hashtextextended('B.EODHD.IUIT.001',0))
 THEN RAISE EXCEPTION 'P01_DIRECT_BUSY'; END IF;""")
    start = (
        PREFIX
        + locks
        + LOCKS
        + f"LOCK TABLE {TABLE} IN ACCESS EXCLUSIVE MODE;\n"
        + guard
        + _block(IDLE + ABSENT)
    )
    verify_sql = guard + _block(IDLE + ACL)
    return start + forward + verify_sql, INVERSE + guard + _block(IDLE + ABSENT), verify_sql


def execute(commit, pin, *, authorize, run, before_commit, read=read_commit_file):
    body, inverse, verify_sql = plan(commit, pin, read)
    if authorize() is not True:
        raise ValueError("Protected authorization failed")
    select = NEW_FINGERPRINT + ";\n"
    receipt = run(body + select + "ROLLBACK;\n").strip()
    if not HEX.fullmatch(receipt):
        raise ValueError("Invalid direct SQL rehearsal receipt")
    pin_new = _block(
        f"IF ({NEW_FINGERPRINT}) IS DISTINCT FROM '{receipt}' "
        "THEN RAISE EXCEPTION 'P01_DIRECT_RECEIPT_DRIFT'; END IF;"
    )
    if run(body + pin_new + select + inverse + "ROLLBACK;\n").strip() != receipt:
        raise ValueError("Direct SQL inverse drift")
    if authorize() is not True:
        raise ValueError("Protected authorization failed")
    before_commit()
    if run(body + pin_new + select + "COMMIT;\n").strip() != receipt:
        raise ValueError("Direct SQL commit receipt mismatch")
    if run("BEGIN READ ONLY;\n" + verify_sql + pin_new + select + "ROLLBACK;\n").strip() != receipt:
        raise ValueError("Direct SQL readback mismatch")
    return receipt
