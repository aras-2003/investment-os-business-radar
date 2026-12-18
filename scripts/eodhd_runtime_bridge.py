"""Exact disabled P01 runtime bridge: guarded SQL and full inverse rehearsal.

No database credentials or protected package admission in this module.
"""

from dataclasses import dataclass

from scripts.check_eodhd_bridge import (
    ARTIFACTS,
    BRIDGE,
    PLAN,
    PLAN_ARTIFACTS,
    PLAN_ROLLBACK,
    ROLLBACK,
)
from scripts.eodhd_stage_candidate import HEX
from scripts.eodhd_stage_corrective import STAGE_FINGERPRINT
from scripts.eodhd_stage_release import (
    CRON,
    EXECUTION,
    SCHEMA,
    SHA,
    TABLE,
    digest,
    read_commit_file,
)
from scripts.eodhd_stage_scope import TABLE as BRONZE
from scripts.eodhd_stage_target import LOCKS, PREFIX, _hash, inventory_sql

CLAIM = f"{SCHEMA}.br_eodhd_claim_and_reserve_v1(uuid,text)"
PRIVATE = "br_worker_private.claim_eodhd_v1(uuid,text)"
PUBLIC = "public.br_worker_claim_eodhd_v1(uuid,text)"
MASKED_STAGE = STAGE_FINGERPRINT.replace(f"('{CLAIM}'), ", "")
PRESERVED = _hash(inventory_sql(preservation=True))
SCHEMA_FINGERPRINT = """SELECT encode(sha256(convert_to(jsonb_build_array(
 (SELECT jsonb_build_array(pg_get_userbyid(nspowner),nspacl::text)
  FROM pg_namespace WHERE nspname='br_worker_private'),
 (SELECT jsonb_agg(jsonb_build_array(pg_get_functiondef(p.oid),
    pg_get_userbyid(p.proowner),p.proacl::text) ORDER BY p.oid)
  FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace
  WHERE n.nspname='br_worker_private'
    AND p.oid<>coalesce(to_regprocedure('br_worker_private.claim_eodhd_v1(uuid,text)')::oid,0)))::text,'UTF8')),'hex')"""
IDLE = f"""IF EXISTS (SELECT 1 FROM {TABLE})
 OR EXISTS (SELECT 1 FROM {BRONZE} WHERE source_profile='EODHD_CURRENT_EOD_V1')
 OR EXISTS (SELECT 1 FROM {EXECUTION} WHERE process_id LIKE 'B.EODHD.%')
 OR EXISTS (SELECT 1 FROM vault.decrypted_secrets WHERE name ~ '^br_control_eodhd_route_.*_v1$')
 THEN RAISE EXCEPTION 'P01_RUNTIME_NOT_IDLE'; END IF;"""
BOUNDARY = f"""IF current_user<>'postgres'
 OR NOT EXISTS (SELECT 1 FROM pg_namespace WHERE nspname='br_worker_private'
    AND pg_get_userbyid(nspowner)='postgres')
 OR NOT has_schema_privilege('service_role','br_worker_private','USAGE')
 OR has_schema_privilege('service_role','br_worker_private','CREATE')
 OR has_schema_privilege('anon','br_worker_private','USAGE')
 OR has_schema_privilege('authenticated','br_worker_private','USAGE')
 OR EXISTS (SELECT 1 FROM unnest(ARRAY['anon','authenticated','service_role']) r
     WHERE has_function_privilege(r,'{CLAIM}','EXECUTE'))
 THEN RAISE EXCEPTION 'P01_RUNTIME_BOUNDARY'; END IF;"""
ABSENT = f"""IF to_regprocedure('{PRIVATE}') IS NOT NULL OR to_regprocedure('{PUBLIC}') IS NOT NULL
 THEN RAISE EXCEPTION 'P01_RUNTIME_BRIDGE_EXISTS'; END IF;"""
BRIDGES = f"""IF EXISTS (SELECT 1 FROM (VALUES ('{PRIVATE}',true),('{PUBLIC}',false)) s(sig,definer)
 LEFT JOIN pg_proc p ON p.oid=to_regprocedure(s.sig)
 WHERE p.oid IS NULL OR pg_get_userbyid(p.proowner)<>'postgres' OR p.prosecdef<>s.definer
 OR p.proconfig IS DISTINCT FROM ARRAY['search_path=""']::text[]
 OR NOT has_function_privilege('service_role',p.oid,'EXECUTE')
 OR has_function_privilege('anon',p.oid,'EXECUTE')
 OR has_function_privilege('authenticated',p.oid,'EXECUTE')
 OR EXISTS (SELECT 1 FROM aclexplode(coalesce(p.proacl,acldefault('f',p.proowner))) a
     WHERE a.grantee NOT IN (p.proowner,(SELECT oid FROM pg_roles WHERE rolname='service_role'))
     OR a.grantor<>p.proowner OR (a.grantee<>p.proowner AND a.is_grantable)))
 THEN RAISE EXCEPTION 'P01_RUNTIME_BRIDGE_ACL'; END IF;"""


def _block(body):
    return "DO $runtime$ BEGIN\n" + body + "\nEND $runtime$;\n"


def _pinned(commit, path, read):
    raw = read(commit, path)
    if digest(raw) != (ARTIFACTS | PLAN_ARTIFACTS)[path]:
        raise ValueError("Runtime bridge source drift")
    return raw.decode() + "\n"


@dataclass(frozen=True)
class BridgePlan:
    commit: str
    baseline: str
    preserved: str
    cron: str
    setup: str
    forward: str
    inverse: str
    verify: str
    restored: str

    def rehearsal(self, inverse=False):
        return (
            self.setup
            + self.forward
            + self.verify
            + (self.inverse + self.restored if inverse else "")
            + "ROLLBACK;\n"
        )


def prepare(commit, installed, preserved, cron, read=read_commit_file):
    if not SHA.fullmatch(commit) or not all(HEX.fullmatch(v) for v in (installed, preserved, cron)):
        raise ValueError("Exact installed stage receipt required")
    if MASKED_STAGE == STAGE_FINGERPRINT:
        raise ValueError("Claim fingerprint not masked")
    unchanged = f"""IF ({PRESERVED}) IS DISTINCT FROM '{preserved}' OR ({CRON}) IS DISTINCT FROM '{cron}'
 OR ({MASKED_STAGE}) IS DISTINCT FROM current_setting('br.p01.runtime.masked')
 OR ({SCHEMA_FINGERPRINT}) IS DISTINCT FROM current_setting('br.p01.runtime.schema')
 THEN RAISE EXCEPTION 'P01_RUNTIME_PRESERVATION'; END IF;"""
    setup = (
        PREFIX
        + LOCKS
        + f"LOCK TABLE {TABLE} IN ACCESS EXCLUSIVE MODE;\n"
        + _block(
            f"""IF NOT pg_try_advisory_xact_lock(hashtextextended('br.p01.runtime.bridge',0))
 OR ({STAGE_FINGERPRINT}) IS DISTINCT FROM '{installed}'
 OR ({PRESERVED}) IS DISTINCT FROM '{preserved}' OR ({CRON}) IS DISTINCT FROM '{cron}'
 THEN RAISE EXCEPTION 'P01_RUNTIME_BASELINE'; END IF;\n"""
            + IDLE
            + BOUNDARY
            + ABSENT
            + f"""
 PERFORM set_config('br.p01.runtime.masked',({MASKED_STAGE}),true);
 PERFORM set_config('br.p01.runtime.schema',({SCHEMA_FINGERPRINT}),true);"""
        )
    )
    forward = _pinned(commit, PLAN, read) + _pinned(commit, BRIDGE, read)
    inverse = _pinned(commit, ROLLBACK, read) + _pinned(commit, PLAN_ROLLBACK, read)
    verify = _block(IDLE + BOUNDARY + BRIDGES + unchanged)
    restored = _block(
        IDLE
        + BOUNDARY
        + ABSENT
        + unchanged
        + f"""
 IF ({STAGE_FINGERPRINT}) IS DISTINCT FROM '{installed}'
 THEN RAISE EXCEPTION 'P01_RUNTIME_RESTORE'; END IF;"""
    )
    return BridgePlan(commit, installed, preserved, cron, setup, forward, inverse, verify, restored)
