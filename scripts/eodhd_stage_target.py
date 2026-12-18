"""Offline P01 exact target rehearsal and guarded inverse planner.

No DB connection, production authorization, COMMIT path, or private pins.
"""

import base64
import json

from scripts.eodhd_stage_candidate import HEX
from scripts.eodhd_stage_corrective import STAGE_FINGERPRINT, prepare_corrective
from scripts.eodhd_stage_release import (
    EXECUTION,
    PREREQUISITE_FUNCTIONS,
    PREREQUISITE_RELATIONS,
    SCHEMA,
    SHA,
    digest,
    prepare_rehearsal,
    read_commit_file,
)
from scripts.eodhd_stage_scope import TABLE as BRONZE
from scripts.eodhd_stage_scope import union_block

RELATIONS = tuple(f"{SCHEMA}.{name}" for name in PREREQUISITE_RELATIONS)
IDENTITIES = {
    **dict.fromkeys(RELATIONS, "relation"),
    **dict.fromkeys(PREREQUISITE_FUNCTIONS, "function"),
}
COMPONENTS = ("acl_sha", "structure_sha", "triggers_sha", "policies_sha")
FIELDS = {"id", "kind", "owner", *COMPONENTS}
PREFIX = "BEGIN;\nSET LOCAL lock_timeout='3s';\nSET LOCAL statement_timeout='30s';\n"
LOCKS = f"LOCK TABLE {BRONZE}, {EXECUTION} IN ACCESS EXCLUSIVE MODE;\n" + (
    "LOCK TABLE "
    + ", ".join(sorted(set(RELATIONS) - {BRONZE, EXECUTION}))
    + " IN SHARE ROW EXCLUSIVE MODE;\n"
)
DETAILS = """
SELECT r.id,'relation' kind,pg_get_userbyid(c.relowner) owner,
(SELECT jsonb_agg(jsonb_build_array(pg_get_userbyid(a.grantor),CASE WHEN a.grantee=0 THEN 'PUBLIC' ELSE pg_get_userbyid(a.grantee) END,a.privilege_type,a.is_grantable) ORDER BY pg_get_userbyid(a.grantor),CASE WHEN a.grantee=0 THEN 'PUBLIC' ELSE pg_get_userbyid(a.grantee) END,a.privilege_type,a.is_grantable) FROM aclexplode(coalesce(c.relacl,acldefault('r',c.relowner))) a) acl,
jsonb_build_array(c.relkind,c.relrowsecurity,c.relforcerowsecurity,c.reloptions,
(SELECT jsonb_agg(jsonb_build_array(a.attname,format_type(a.atttypid,a.atttypmod),a.attnotnull,a.attgenerated,a.attidentity,pg_get_expr(d.adbin,d.adrelid),a.attacl::text) ORDER BY a.attnum) FROM pg_attribute a LEFT JOIN pg_attrdef d ON d.adrelid=a.attrelid AND d.adnum=a.attnum WHERE a.attrelid=c.oid AND a.attnum>0 AND NOT a.attisdropped),
(SELECT jsonb_agg(jsonb_build_array(k.conname,pg_get_constraintdef(k.oid),k.convalidated,k.condeferrable,k.condeferred) ORDER BY k.conname) FROM pg_constraint k WHERE k.conrelid=c.oid {constraint_filter}),
(SELECT jsonb_agg(pg_get_indexdef(i.indexrelid) ORDER BY pg_get_indexdef(i.indexrelid)) FROM pg_index i WHERE i.indrelid=c.oid)
) structure,
(SELECT jsonb_agg(jsonb_build_array(t.tgname,pg_get_triggerdef(t.oid),t.tgenabled) ORDER BY t.tgname) FROM pg_trigger t WHERE t.tgrelid=c.oid AND NOT t.tgisinternal {trigger_filter}) triggers,
(SELECT jsonb_agg(jsonb_build_array(p.polname,p.polcmd,p.polpermissive,pg_get_expr(p.polqual,p.polrelid),pg_get_expr(p.polwithcheck,p.polrelid),ARRAY(SELECT pg_get_userbyid(a) FROM unnest(p.polroles) a ORDER BY pg_get_userbyid(a))) ORDER BY p.polname) FROM pg_policy p WHERE p.polrelid=c.oid) policies
FROM rels r JOIN pg_class c ON c.oid=to_regclass(r.id)
UNION ALL SELECT f.id,'function',pg_get_userbyid(p.proowner),
(SELECT jsonb_agg(jsonb_build_array(pg_get_userbyid(a.grantor),CASE WHEN a.grantee=0 THEN 'PUBLIC' ELSE pg_get_userbyid(a.grantee) END,a.privilege_type,a.is_grantable) ORDER BY pg_get_userbyid(a.grantor),CASE WHEN a.grantee=0 THEN 'PUBLIC' ELSE pg_get_userbyid(a.grantee) END,a.privilege_type,a.is_grantable) FROM aclexplode(coalesce(p.proacl,acldefault('f',p.proowner))) a),
to_jsonb(pg_get_functiondef(p.oid)),NULL::jsonb,NULL::jsonb FROM funcs f JOIN pg_proc p ON p.oid=to_regprocedure(f.id))
SELECT id,kind,owner,encode(sha256(convert_to(coalesce(acl::text,'null'),'UTF8')),'hex') acl_sha,encode(sha256(convert_to(coalesce(structure::text,'null'),'UTF8')),'hex') structure_sha,encode(sha256(convert_to(coalesce(triggers::text,'null'),'UTF8')),'hex') triggers_sha,encode(sha256(convert_to(coalesce(policies::text,'null'),'UTF8')),'hex') policies_sha FROM details ORDER BY id"""


def _values(items):
    return ", ".join(f"('{item}')" for item in sorted(items))


def inventory_sql(preservation=False):
    """Same component contract as read-only qualification; mask only two intended changes."""
    filters = (
        {
            "constraint_filter": f"AND NOT (c.oid=to_regclass('{BRONZE}') AND k.conname='capture_source_scope')",
            "trigger_filter": f"AND NOT (c.oid=to_regclass('{EXECUTION}') AND t.tgname='br_control_guard_eodhd_v1')",
        }
        if preservation
        else dict.fromkeys(("constraint_filter", "trigger_filter"), "")
    )
    body = (
        f"WITH rels(id) AS (VALUES {_values(RELATIONS)}), "
        f"funcs(id) AS (VALUES {_values(PREREQUISITE_FUNCTIONS)}), details AS ("
        + DETAILS.format(**filters)
    )
    return f"SELECT coalesce(jsonb_agg(to_jsonb(i) ORDER BY i.id), '[]'::jsonb) FROM ({body}) i"


def _canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def validate_inventory(rows):
    if (
        not isinstance(rows, list)
        or len(rows) != len(IDENTITIES)
        or any(
            not isinstance(row, dict)
            or set(row) != FIELDS
            or IDENTITIES.get(row["id"]) != row["kind"]
            or not isinstance(row["owner"], str)
            or not row["owner"]
            or any(not isinstance(row[k], str) or not HEX.fullmatch(row[k]) for k in COMPONENTS)
            for row in rows
        )
        or {row["id"] for row in rows} != set(IDENTITIES)
    ):
        raise ValueError("Exact target component inventory required")
    return sorted(rows, key=lambda row: row["id"])


def _literal(rows):
    encoded = base64.b64encode(_canonical(validate_inventory(rows)).encode()).decode()
    return f"convert_from(decode('{encoded}','base64'),'UTF8')::jsonb"


def _hash(query):
    return f"encode(sha256(convert_to(({query})::text,'UTF8')),'hex')"


def _pin_guard(rows, marker):
    return f"""DO $p01_pin$
BEGIN
 IF ({inventory_sql()}) IS DISTINCT FROM {_literal(rows)}
 THEN RAISE EXCEPTION '{marker}'; END IF;
END $p01_pin$;
"""


def _identity(commit, baseline, rows):
    if not SHA.fullmatch(commit) or not HEX.fullmatch(baseline):
        raise ValueError("Exact immutable source and baseline required")
    return digest(_canonical([commit, baseline, validate_inventory(rows)]).encode())


def prepare_target_rehearsal(commit, baseline, rows, read=read_commit_file):
    identity = _identity(commit, baseline, rows)
    plan = prepare_rehearsal(commit, read)
    if not plan.sql.startswith(PREFIX) or not plan.sql.endswith("ROLLBACK;\n"):
        raise ValueError("Unexpected stage transaction envelope")
    body = plan.sql.removeprefix(PREFIX).removesuffix("ROLLBACK;\n")
    preserve = _hash(inventory_sql(preservation=True))
    return (
        PREFIX
        + LOCKS
        + _pin_guard(rows, "P01_TARGET_DEPENDENCY_DRIFT")
        + f"SELECT set_config('br.p01.target.preserved', {preserve}, true);\n"
        + union_block(commit, baseline, read)
        + body
        + f"""DO $p01_preserve$
BEGIN
 IF {preserve} IS DISTINCT FROM current_setting('br.p01.target.preserved',true)
 THEN RAISE EXCEPTION 'P01_TARGET_DEPENDENCY_CHANGED'; END IF;
END $p01_preserve$;
SELECT jsonb_build_object('status','REHEARSAL_ONLY','identity','{identity}',
 'installed',({STAGE_FINGERPRINT}),
 'preserved',current_setting('br.p01.target.preserved',true));
ROLLBACK;
"""
    )


def prepare_target_corrective(commit, prior, baseline, rows, receipt):
    identity = _identity(commit, baseline, rows)
    if (
        not isinstance(receipt, dict)
        or set(receipt) != {"status", "identity", "installed", "preserved"}
        or receipt["status"] != "REHEARSAL_ONLY"
        or receipt["identity"] != identity
        or any(
            not isinstance(receipt[k], str) or not HEX.fullmatch(receipt[k])
            for k in ("installed", "preserved")
        )
    ):
        raise ValueError("Exact target rehearsal receipt required")
    inverse = prepare_corrective(prior, baseline, receipt["installed"])
    if not inverse.startswith(PREFIX) or not inverse.endswith("ROLLBACK;\n"):
        raise ValueError("Unexpected corrective transaction envelope")
    preserve = _hash(inventory_sql(preservation=True))
    guard = f"""DO $p01_inverse_dependencies$
BEGIN
 IF {preserve} IS DISTINCT FROM '{receipt["preserved"]}'
 THEN RAISE EXCEPTION 'P01_TARGET_INVERSE_DEPENDENCY_DRIFT'; END IF;
END $p01_inverse_dependencies$;
"""
    return (
        PREFIX
        + LOCKS
        + guard
        + inverse.removeprefix(PREFIX).removesuffix("ROLLBACK;\n")
        + _pin_guard(rows, "P01_TARGET_INVERSE_READBACK_DRIFT")
        + "ROLLBACK;\n"
    )
