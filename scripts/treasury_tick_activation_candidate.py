"""TEST-only exact Treasury caller successor, no production deployment authority."""

from pathlib import Path

from scripts.release_evidence import digest

ROOT = Path(__file__).resolve().parents[1]
TICK = "business-radar/control-plane/orchestration/tick_v4.sql"
BASELINE = "d3b256f41cbbec40f6ab19167a46608c24cd2bfa8a3b05eec0758a1353c50bd2"
SUCCESSOR = "5b52577b33745e49e144c9dc1754396583988f44f649f302284d7ea37cabad8d"
OLD = "br_control_finalize_execution_v2(pending.execution_id)"
NEW = "br_control_finalize_execution_v3(pending.execution_id)"
EVENT = "business-radar/control-plane/audit/retrieval_event_schema_v1.sql"
FINALIZER = "business-radar/control-plane/orchestration/finalize_execution_v3.sql"


def source(path):
    return (ROOT / path).read_text(encoding="utf-8")


def successor(baseline):
    if digest(baseline.encode()) != BASELINE or baseline.count(OLD) != 1:
        raise ValueError("Treasury tick baseline drift")
    candidate = baseline.replace(OLD, NEW, 1)
    if digest(candidate.encode()) != SUCCESSOR:
        raise ValueError("Treasury tick successor drift")
    return candidate


def replace_once(sql, old, new):
    if sql.count(old) != 1:
        raise ValueError("Nonunique routing test anchor")
    return sql.replace(old, new, 1)


def treasury_dependencies():
    return "\n".join(source(path) for path in (EVENT, FINALIZER))


def nbp_candidate(sql):
    # Existing NBP fixture uses real NBP functions and Treasury transport doubles.
    # Preserve all baseline assertions; add the BLS scope and idle BLS doubles.
    prefix = "\n".join(
        (
            source("business-radar/control-plane/audit/execution_schema_v3.sql"),
            treasury_dependencies(),
            """CREATE FUNCTION investment_os_internal.br_control_dispatch_bls_single_v1()
RETURNS jsonb LANGUAGE sql AS $mock$ SELECT '{"status":"NO_DUE_OCCURRENCE"}'::jsonb $mock$;
CREATE FUNCTION investment_os_internal.br_control_finish_bls_single_v1(uuid)
RETURNS jsonb LANGUAGE sql AS $mock$ SELECT '{"status":"PENDING"}'::jsonb $mock$;
""",
            successor(source(TICK)),
        )
    )
    base = "business-radar/control-plane/orchestration/"
    sql = replace_once(sql, source(base + "tick_v2.sql"), prefix)
    return replace_once(sql, source(base + "tick_v3.sql"), "")


def bls_candidate(sql):
    # Existing BLS fixture exercises real BLS functions; NBP remains a double.
    prefix = "\n".join(
        (
            source("business-radar/bronze/treasury/parse_snapshot_v1.sql"),
            source("business-radar/bronze/treasury/capture_snapshot_v1.sql"),
            treasury_dependencies(),
            successor(source(TICK)),
        )
    )
    return replace_once(sql, source(TICK), prefix)
