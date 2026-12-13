"""Create-only Treasury retrieval event and finalizer v3; caller stays on v2."""

import re

from scripts import treasury_silver_release as silver
from scripts.check_control_runtime import PROFILES
from scripts.release_evidence import SHA, digest, read_commit_file, verify_main
from scripts.treasury_warsaw_release import function_guard

PACKAGE = "TREASURY_FINALIZER_V3"
SCOPE = "TREASURY_FINALIZER_V3_DISABLED_PRODUCTION_RELEASE_V1"
EVENT = "investment_os_internal.br_bronze_retrieval_event_v1"
FINALIZER = "investment_os_internal.br_control_finalize_execution_v3(uuid)"
EVENT_PATH = "business-radar/control-plane/audit/retrieval_event_schema_v1.sql"
EVENT_SHA = "2d42e626b04a5096de8106f5e9546a43ff608de193bf460aba54ad71fa9ba73d"
EVENT_CATALOG = silver.CATALOG.replace("br_bronze_capture_v1", "br_bronze_retrieval_event_v1")
SETTINGS = silver.SETTINGS | {"event_catalog": "event_catalog_sha256"}
SETUP = silver.SETUP + "SELECT set_config('br.finalizer.event_catalog', :'event_catalog', true);\n"
REVIEWS = silver.REVIEWS
ABSENT = f"SELECT to_regclass('{EVENT}') IS NULL AND to_regprocedure('{FINALIZER}') IS NULL;"
BEFORE = f"""DO $before$
BEGIN
    IF to_regclass('{EVENT}') IS NOT NULL OR to_regprocedure('{FINALIZER}') IS NOT NULL
       OR NOT pg_try_advisory_xact_lock(hashtextextended('br.shared.scheduler',0))
       OR NOT pg_try_advisory_xact_lock(hashtextextended('B.TREASURY.CAPTURE.001',0))
       OR EXISTS (SELECT 1 FROM investment_os_internal.br_control_execution_v1
            WHERE state='REQUESTED')
    THEN RAISE EXCEPTION 'TREASURY_FINALIZER_V3_EXISTS_OR_BUSY'; END IF;
END;
$before$;
"""
POST = f"""DO $event_guard$
BEGIN
    IF ({EVENT_CATALOG}) IS DISTINCT FROM current_setting('br.finalizer.event_catalog')
        OR EXISTS (SELECT 1 FROM {EVENT})
        OR NOT EXISTS (SELECT 1 FROM pg_class WHERE oid='{EVENT}'::regclass
            AND relowner='postgres'::regrole AND relrowsecurity)
        OR EXISTS (SELECT 1 FROM pg_roles r WHERE r.rolname IN ('anon','authenticated','service_role')
            AND (has_table_privilege(r.oid,'{EVENT}',
                'SELECT,INSERT,UPDATE,DELETE,TRUNCATE,REFERENCES,TRIGGER')
                OR has_any_column_privilege(r.oid,'{EVENT}','SELECT,INSERT,UPDATE,REFERENCES')))
    THEN RAISE EXCEPTION 'TREASURY_FINALIZER_V3_EVENT_CATALOG'; END IF;
END;
$event_guard$;
"""


def pinned(commit, profile, read):
    item = PROFILES[profile]
    raw = read(commit, item["source"])
    if digest(raw) != item["sha256"]:
        raise ValueError("Treasury finalizer dependency drift")
    return raw.decode()


def sources(commit, read=read_commit_file):
    if not SHA.fullmatch(commit):
        raise ValueError("Invalid Treasury finalizer commit")
    raw = read(commit, EVENT_PATH)
    if digest(raw) != EVENT_SHA:
        raise ValueError("Treasury retrieval event schema drift")
    return raw.decode(), pinned(commit, "bounded_control_finalize_v3", read)


def baseline(commit, read):
    dependencies = (
        ("bounded_control_finalize_v2", "br_control_finalize_execution_v2(uuid)"),
        ("bounded_control_tick_v4", "br_control_tick_v1()"),
        (
            "bounded_bronze_capture_v1",
            "br_bronze_treasury_capture_snapshot_v1(bytea,text,timestamptz)",
        ),
    )
    return silver.BASE + "".join(
        function_guard(pinned(commit, profile, read), "investment_os_internal." + signature, "v")
        for profile, signature in dependencies
    )


def post(commit, read):
    return baseline(commit, read) + function_guard(sources(commit, read)[1], FINALIZER, "v") + POST


def make_forward(commit, read=read_commit_file):
    return (
        "BEGIN ISOLATION LEVEL REPEATABLE READ;\n"
        + SETUP
        + baseline(commit, read)
        + BEFORE
        + "\n".join(sources(commit, read))
        + post(commit, read)
        + "COMMIT;\n"
    )


def make_readback(commit, read=read_commit_file):
    return "BEGIN READ ONLY;\n" + SETUP + post(commit, read) + "ROLLBACK;\n"


def candidate_digest(commit):
    return digest((make_forward(commit) + make_readback(commit)).encode())


def verify(repo, commit, run_id):
    verify_main(repo, commit, run_id)
    return candidate_digest(commit)


def validate_evidence(evidence, commit, candidate, now):
    if (
        evidence["scope"] != SCOPE
        or not re.fullmatch(r"[a-f0-9]{64}", evidence["event_catalog_sha256"])
        or evidence["activation_allowed"] is not False
    ):
        raise ValueError("Treasury finalizer evidence identity")
    silver.validate_evidence(evidence | {"scope": silver.SCOPE}, commit, candidate, now)
