"""Exact batch route composition on private temporary clones and synthetic HTTP."""

import hashlib
import json
import subprocess
from pathlib import Path

from scripts.check_control_runtime import PROFILES, runtime_profile_valid
from scripts.run_etfiq_page_finalizer import DEPENDENCIES as PAGE_DEPENDENCIES
from scripts.run_etfiq_prepare_response import remap
from scripts.run_etfiq_receipt_verifier import verified_bytes
from scripts.run_etfiq_reservation import CLONE

ROOT = Path(__file__).resolve().parents[1]

EXTRA = (
    ("BR-C-ETFIQ-PAGEFINAL-01", "bounded_etfiq_page_finalizer_v1"),
    ("BR-C-ETFIQ-FAILSCOPE-01", "bounded_etfiq_failure_scope_v1"),
    ("BR-C-ETFIQ-PROOF-01", "bounded_etfiq_page_transport_proof_v1"),
    ("BR-C-ETFIQ-FAILURE-01", "bounded_etfiq_failure_bind_v1"),
    ("BR-C-ETFIQ-FAILFINAL-01", "bounded_etfiq_failure_finalizer_v1"),
    ("BR-C-ETFIQ-RECEIPTSET-01", "bounded_etfiq_batch_receipts_v1"),
    ("BR-C-ETFIQ-ATTEMPT-01", "bounded_etfiq_failure_attempt_v1"),
    ("BR-C-ETFIQ-BATCHFINAL-01", "bounded_etfiq_batch_finalizer_v1"),
    ("BR-C-ETFIQ-AUDIT-01", "bounded_etfiq_batch_audit_v1"),
)


def admitted(ledger, migration_id, path, digest):
    entries = [row for row in ledger["migrations"] if row["id"] == migration_id]
    if len(entries) != 1:
        raise ValueError("Missing or duplicate ETFIQ route dependency")
    row = entries[0]
    if row["path"] != path or row["sha256"] != digest or row["status"] != "TEST_ONLY":
        raise ValueError("Unverified ETFIQ route dependency")
    return remap(verified_bytes(path, digest))


FAMILY_INPUTS = (
    (
        "tests/fixtures/p02_family_isolation_candidate.json",
        "91b8cbdcdf4645701208b668f7ae0e3585107084ad78debc4a77d8baf8d24b6f",
    ),
    (
        "tests/fixtures/p02_family_isolation_parser_doubles.sql",
        "bb12fc7e9ae9b4139199658db2fb2050553c8614e526c8c8ab13c0842b590144",
    ),
    (
        "tests/fixtures/p02_family_isolation_runtime.sql",
        "76875b532377683642b4946a5451305304591250a9e75109ed517e3fbcf3cc66",
    ),
)


def validate_family_parser_fixture():
    """Exact TEST-only parser/formatter gate for the temporary doubles."""
    return validate_parser_fixture(
        FAMILY_INPUTS[1],
        [["pg_temp", "parse_etfiq_returns_v1"], ["pg_temp", "parse_etfiq_flows_v1"]],
    )


def validate_parser_fixture(source, expected_names):
    """Qualify only the explicitly named temporary parser fixtures."""
    from pglast.parser import parse_sql_json

    from scripts.check_plpgsql import format_function, inspect_function

    path, sha = source
    raw = verified_bytes(path, sha).decode()
    statements = json.loads(parse_sql_json(raw))["stmts"]
    names = []
    for statement in statements:
        node = statement["stmt"].get("CreateFunctionStmt")
        if node is None:
            raise ValueError("Unexpected family parser fixture statement")
        names.append([part["String"]["sval"] for part in node["funcname"]])
        for option in node["options"]:
            item = option["DefElem"]
            if item["defname"] == "security" and item.get("arg", {}).get("Boolean", {}).get(
                "boolval"
            ):
                raise ValueError("Family parser fixture cannot be SECURITY DEFINER")
    if names != expected_names:
        raise ValueError("Unexpected family parser fixture scope")
    functions = [part + "$fixture$;" for part in raw.split("$fixture$;") if part.strip()]
    if len(functions) != len(expected_names):
        raise ValueError("Unexpected family parser fixture count")
    for function in functions:
        before = inspect_function(function)
        formatted = format_function(function)
        if (
            before != inspect_function(formatted)
            or before["nesting"] > 3
            or before["dynamic_statements"]
            or sum(bool(line.strip()) for line in formatted.splitlines()) > 100
        ):
            raise ValueError("Family parser fixture procedural budget")
    return []


def render_family_candidate(ledger):
    """Render only the pinned, reversible predecessor delta."""
    manifest = json.loads(verified_bytes(*FAMILY_INPUTS[0]))
    entry = next(row for row in ledger["migrations"] if row["id"] == manifest["base_migration"])
    if (
        entry["path"] != manifest["path"]
        or entry["sha256"] != manifest["base_sha256"]
        or entry["status"] != "TEST_ONLY"
        or manifest["status"] != "TEST_ONLY_CANDIDATE_NOT_ADMITTED"
    ):
        raise ValueError("Unverified ETFIQ family predecessor")
    candidate = verified_bytes(entry["path"], entry["sha256"]).decode()
    for change in manifest["replacements"]:
        if candidate.count(change["anchor"]) != change["count"]:
            raise ValueError("ETFIQ family delta mismatch")
        candidate = candidate.replace(change["anchor"], change["replacement"])
    if hashlib.sha256(candidate.encode()).hexdigest() != manifest["candidate_sha256"]:
        raise ValueError("ETFIQ family candidate digest mismatch")
    return candidate


def format_family_registration(candidate):
    """Wrap exactly one overlong SQL line; preserve the historical candidate bytes."""
    anchor = (
        "            PERFORM investment_os_internal.br_silver_etfiq_project_v1("
        "flow_rows,(stamp AT TIME ZONE 'America/New_York')::date);"
    )
    wrapped = (
        "            PERFORM investment_os_internal.br_silver_etfiq_project_v1(\n"
        "                flow_rows,(stamp AT TIME ZONE 'America/New_York')::date);"
    )
    if candidate.count(anchor) != 1 or wrapped in candidate:
        raise ValueError("ETFIQ family registration format mismatch")
    return candidate.replace(anchor, wrapped)


def registered_family_candidate(ledger):
    """Require the exact registered v3 bytes and the verified reversible delta."""
    profile = PROFILES["bounded_etfiq_family_prepare_v3"]
    entries = [row for row in ledger["migrations"] if row["id"] == "BR-C-ETFIQ-PREPARE-03"]
    if len(entries) != 1:
        raise ValueError("Missing or duplicate ETFIQ family migration")
    entry = entries[0]
    if (
        not runtime_profile_valid(entry["contract"])
        or entry["contract"]["test_profile"] != "bounded_etfiq_family_prepare_v3"
        or entry["process_id"] != profile["id"]
        or entry["version"] != profile["version"]
        or entry["path"] != profile["source"]
        or entry["sha256"] != profile["sha256"]
        or entry["status"] != "TEST_ONLY"
        or entry["test"] != profile["test"]
        or "BR-C-ETFIQ-PREPARE-02" not in entry["depends_on"]
        or (profile["dependency_fixture"], profile["dependency_fixture_sha256"]) != FAMILY_INPUTS[1]
        or (profile["test"], profile["test_sha256"]) != FAMILY_INPUTS[2]
    ):
        raise ValueError("Unverified ETFIQ family migration contract")
    raw = verified_bytes(entry["path"], entry["sha256"])
    if raw != format_family_registration(render_family_candidate(ledger)).encode():
        raise ValueError("Registered ETFIQ family bytes differ from reviewed candidate")
    return raw


VINTAGE_INPUT = (
    "tests/fixtures/p02_prepare_vintage_runtime.sql",
    "a4b56693f69f1dfa5389d48c8c8e9fc94901a24f6159896c95343386287817fd",
)


def render_vintage_candidate(ledger):
    """Preserve the admitted v3 composition and the TEST stale-vintage diagnostic."""
    original = registered_family_candidate(ledger)
    candidate = original
    changes = []
    for family, indent in ((b"PRICE", b"            "), (b"FLOW", b"                ")):
        date = family.lower() + b"_date"
        cutoff = date + b"<(stamp AT TIME ZONE 'America/New_York')::date-10"
        anchor = b"IF " + date + b" IS NULL OR " + date
        anchor += b">(stamp AT TIME ZONE 'America/New_York')::date"
        changes.append((anchor, anchor + b"\n" + indent + b"OR " + cutoff))
        anchor = b"jsonb_build_object('" + family + b"','INVALID_SCHEMA');"
        # Boolean index: false/NULL -> INVALID_SCHEMA, true -> STALE_VINTAGE.
        replacement = (
            b"jsonb_build_object('"
            + family
            + b"',(ARRAY['INVALID_SCHEMA','STALE_VINTAGE'])\n"
            + indent
            + b"[1+coalesce(("
            + cutoff
            + b")::int,0)]);"
        )
        changes.append((anchor, replacement))
    for anchor, replacement in changes:
        if candidate.count(anchor) != 1:
            raise ValueError("Vintage candidate exact anchor drift")
        candidate = candidate.replace(anchor, replacement)
    expected = "e200ecb598dbf9974a99e95c6fce4b0fbd8b1713adb997d313d840d887be0499"
    if hashlib.sha256(candidate).hexdigest() != expected:
        raise ValueError("Vintage candidate digest drift")
    inverse = candidate
    for anchor, replacement in reversed(changes):
        if inverse.count(replacement) != 1:
            raise ValueError("Vintage candidate inverse drift")
        inverse = inverse.replace(replacement, anchor)
    if inverse != original:
        raise ValueError("Vintage candidate inverse mismatch")
    return candidate


def registered_vintage_candidate(ledger):
    """Require exact TEST-only v4 registration and a reversible v3 delta."""
    profile = PROFILES["bounded_etfiq_vintage_prepare_v4"]
    entries = [row for row in ledger["migrations"] if row["id"] == "BR-C-ETFIQ-PREPARE-04"]
    if len(entries) != 1:
        raise ValueError("Missing or duplicate ETFIQ vintage migration")
    entry = entries[0]
    if (
        not runtime_profile_valid(entry["contract"])
        or entry["contract"]["test_profile"] != "bounded_etfiq_vintage_prepare_v4"
        or entry["process_id"] != profile["id"]
        or entry["version"] != profile["version"]
        or entry["path"] != profile["source"]
        or entry["sha256"] != profile["sha256"]
        or entry["status"] != "TEST_ONLY"
        or entry["test"] != profile["test"]
        or entry["depends_on"]
        != [
            "BR-C-ETFIQ-PREPARE-03",
            "BR-B-ETFIQ-01",
            "BR-B-ETFIQ-02",
            "BR-S-ETFIQ-01",
            "BR-C-ETFIQ-MANIFEST-01",
        ]
        or (profile["dependency_fixture"], profile["dependency_fixture_sha256"]) != FAMILY_INPUTS[1]
        or (profile["test"], profile["test_sha256"]) != VINTAGE_INPUT
    ):
        raise ValueError("Unverified ETFIQ vintage migration contract")
    raw = verified_bytes(entry["path"], entry["sha256"])
    if raw != render_vintage_candidate(ledger):
        raise ValueError("Registered ETFIQ vintage bytes differ from reviewed candidate")
    return raw


def registered_ambiguity_candidate(ledger):
    """Require exact TEST-only v5 registration following immutable v4."""
    registered_vintage_candidate(ledger)
    profile = PROFILES["bounded_etfiq_vintage_prepare_v5"]
    entries = [row for row in ledger["migrations"] if row["id"] == "BR-C-ETFIQ-PREPARE-05"]
    if len(entries) != 1:
        raise ValueError("Missing or duplicate ETFIQ ambiguity migration")
    entry = entries[0]
    if (
        not runtime_profile_valid(entry["contract"])
        or entry["contract"]["test_profile"] != "bounded_etfiq_vintage_prepare_v5"
        or entry["process_id"] != profile["id"]
        or entry["version"] != profile["version"]
        or entry["path"] != profile["source"]
        or entry["sha256"] != profile["sha256"]
        or entry["status"] != "TEST_ONLY"
        or entry["test"] != profile["test"]
        or entry["depends_on"]
        != [
            "BR-C-ETFIQ-PREPARE-04",
            "BR-B-ETFIQ-01",
            "BR-B-ETFIQ-02",
            "BR-S-ETFIQ-01",
            "BR-C-ETFIQ-MANIFEST-01",
        ]
    ):
        raise ValueError("Unverified ETFIQ ambiguity migration contract")
    return verified_bytes(entry["path"], entry["sha256"])


def run_vintage_candidate(cmd, ledger, setup):
    """Exercise the exact drift correction alongside the registered attempt pair."""
    baseline = registered_family_candidate(ledger)
    candidate = registered_vintage_candidate(ledger)
    guard, attempt = registered_attempt_split(ledger)
    parsers = verified_bytes(*FAMILY_INPUTS[1])
    fixture = verified_bytes(*VINTAGE_INPUT)
    token = b"__P02_CASE__"
    if fixture.count(token) != 1:
        raise ValueError("Vintage fixture token mismatch")
    chunks = [*setup, remap(baseline), remap(candidate), remap(guard), remap(attempt), parsers]
    rollback = b"ROLLBACK TO SAVEPOINT etfiq_route_fixture; RELEASE SAVEPOINT etfiq_route_fixture;"
    for case in (
        b"'fresh'",
        b"'stale_flow'",
        b"'stale_price'",
        b"'invalid_price'",
        b"'edge_flow'",
        b"'edge_price'",
        b"'future_flow'",
        b"'missing_flow'",
    ):
        subprocess.run(
            cmd,
            input=b"\n".join([*chunks, fixture.replace(token, case), rollback]),
            check=True,
            timeout=30,
        )
    parser, null_fixture = (verified_bytes(path, sha) for path, sha in NULL_PERCENT_INPUTS)
    if null_fixture.count(b"__P02_FIXED__") != 1:
        raise ValueError("Vintage null-percent fixture token mismatch")
    subprocess.run(
        cmd,
        input=b"\n".join(
            [*chunks, parser, null_fixture.replace(b"__P02_FIXED__", b"true"), rollback]
        ),
        check=True,
        timeout=30,
    )
    print("PASS: ETFIQ vintage age 10/11, future/missing, family isolation and null percent")


DIAGNOSTIC_INPUTS = (
    (
        "tests/fixtures/p02_family_diagnostic_candidate.json",
        "fb0bf9a6d3c1c1004038e608bc6a42ce35a3b44b30e2c8893eec9ac9958b3047",
    ),
    (
        "tests/fixtures/p02_family_diagnostic_runtime.sql",
        "9b8a8aa69573db45c0486a135b8d14bc21ce650df6ac0ab5fa68ee21b9316f7d",
    ),
)


def render_family_diagnostics(ledger):
    """Pinned reversible deltas; no admission or deployment authority."""
    manifest = json.loads(verified_bytes(*DIAGNOSTIC_INPUTS[0]))
    expected = {
        "BR-B-ETFIQ-03": 100,
        "BR-B-ETFIQ-04": 100,
        "BR-C-ETFIQ-CAPTURE-01": 150,
        "BR-C-ETFIQ-EVENTBIND-01": 100,
    }
    changes = manifest["changes"]
    if (
        manifest["status"] != "TEST_ONLY_CANDIDATE_NOT_ADMITTED"
        or len(changes) != len(expected)
        or {item["id"]: item["loc_limit"] for item in changes} != expected
    ):
        raise ValueError("Unexpected family diagnostic scope")
    result = {}
    for item in changes:
        path, digest = item["path"], item["base_sha256"]
        raw = verified_bytes(path, digest)
        if admitted(ledger, item["id"], path, digest) != remap(raw):
            raise ValueError("Diagnostic predecessor remap mismatch")
        candidate = raw.decode()
        for change in item["replacements"]:
            anchor, replacement = change["anchor"], change["replacement"]
            if candidate.count(anchor) != 1:
                raise ValueError("Diagnostic candidate anchor mismatch")
            candidate = candidate.replace(anchor, replacement)
        if hashlib.sha256(candidate.encode()).hexdigest() != item["candidate_sha256"]:
            raise ValueError("Diagnostic candidate digest mismatch")
        inverse = candidate
        for change in reversed(item["replacements"]):
            if inverse.count(change["replacement"]) != 1:
                raise ValueError("Diagnostic inverse anchor mismatch")
            inverse = inverse.replace(change["replacement"], change["anchor"])
        if inverse.encode() != raw:
            raise ValueError("Diagnostic inverse bytes mismatch")
        result[item["id"]] = (candidate.encode(), expected[item["id"]])
    return result


def registered_family_diagnostics(ledger):
    """Require the complete append-only successor closure and qualified bytes."""
    candidates = render_family_diagnostics(ledger)
    expected = (
        (
            "BR-B-ETFIQ-03",
            "BR-B-ETFIQ-05",
            "bounded_etfiq_diagnostic_store_v2",
            ["BR-B-ETFIQ-03", "BR-B-ETFIQ-02", "BR-B-SHARED-06"],
        ),
        (
            "BR-B-ETFIQ-04",
            "BR-B-ETFIQ-06",
            "bounded_etfiq_diagnostic_read_v2",
            ["BR-B-ETFIQ-04", "BR-B-ETFIQ-02", "BR-B-SHARED-06"],
        ),
        (
            "BR-C-ETFIQ-CAPTURE-01",
            "BR-C-ETFIQ-CAPTURE-02",
            "bounded_etfiq_diagnostic_capture_v2",
            [
                "BR-C-ETFIQ-CAPTURE-01",
                "BR-C-SHARED-14",
                "BR-C-RETRIEVAL-01",
                "BR-C-ETFIQ-BATCHSCOPE-01",
                "BR-C-ETFIQ-PREPARE-04",
                "BR-B-ETFIQ-05",
                "BR-B-ETFIQ-06",
                "BR-C-ETFIQ-RESERVE-01",
            ],
        ),
        (
            "BR-C-ETFIQ-EVENTBIND-01",
            "BR-C-ETFIQ-EVENTBIND-02",
            "bounded_etfiq_diagnostic_bind_v2",
            [
                "BR-C-ETFIQ-EVENTBIND-01",
                "BR-C-SHARED-14",
                "BR-C-ETFIQ-GUARD-01",
                "BR-C-RETRIEVAL-01",
                "BR-B-SHARED-07",
                "BR-B-ETFIQ-06",
                "BR-S-ETFIQ-02",
            ],
        ),
    )
    result = {}
    for predecessor, successor, name, dependencies in expected:
        raw, limit = candidates[predecessor]
        rows = [row for row in ledger["migrations"] if row["id"] == successor]
        if len(rows) != 1:
            raise ValueError("Missing or duplicate diagnostic successor")
        row = rows[0]
        profile = PROFILES[name]
        if (
            row["path"] != profile["source"]
            or row["sha256"] != profile["sha256"]
            or row["status"] != "TEST_ONLY"
            or row["depends_on"] != dependencies
            or row["process_id"] != profile["id"]
            or row["contract"]["test_profile"] != name
            or not runtime_profile_valid(row["contract"])
        ):
            raise ValueError("Unverified diagnostic successor")
        exact = verified_bytes(row["path"], row["sha256"])
        if exact != raw:
            raise ValueError("Registered diagnostic differs from qualified bytes")
        result[predecessor] = (exact, limit)
    return result


def validate_diagnostic_candidate(ledger):
    from scripts.check_plpgsql import format_function, inspect_function

    for migration_id, (raw, limit) in registered_family_diagnostics(ledger).items():
        source = raw.decode()
        before = inspect_function(source)
        formatted = format_function(source)
        loc = sum(bool(line.strip()) for line in formatted.splitlines())
        if (
            before != inspect_function(formatted)
            or before["nesting"] > 3
            or before["dynamic_statements"]
            or loc > limit
        ):
            raise ValueError("ETFIQ diagnostic procedural budget")
        print(f"PASS: ETFIQ family diagnostic {migration_id} formatted LOC {loc}/{limit}")


def run_family_diagnostics(cmd, ledger, setup, ambiguity=False):
    """Run full route with immutable diagnostics and legacy-capture read parity."""
    baseline = registered_family_candidate(ledger)
    vintage = (
        registered_ambiguity_candidate(ledger)
        if ambiguity
        else registered_vintage_candidate(ledger)
    )
    guard, attempt = registered_attempt_split(ledger)
    parsers = verified_bytes(*FAMILY_INPUTS[1])
    if ambiguity:
        profile = PROFILES["bounded_etfiq_vintage_prepare_v5"]
        fixture = verified_bytes(profile["test"], profile["test_sha256"])
    else:
        fixture = verified_bytes(*DIAGNOSTIC_INPUTS[1])
    case_token, flag_token = b"__P02_CASE__", b"__P02_DIAGNOSTIC__"
    if fixture.count(case_token) != 1 or fixture.count(flag_token) != 1:
        raise ValueError("Diagnostic fixture token mismatch")
    candidates = registered_family_diagnostics(ledger)
    base = [*setup, remap(baseline), remap(vintage), remap(guard), remap(attempt), parsers]
    rollback = b"ROLLBACK TO SAVEPOINT etfiq_route_fixture; RELEASE SAVEPOINT etfiq_route_fixture;"
    cases = (
        (b"'fresh'", True),
        (b"'stale_flow'", True),
        (b"'stale_price'", True),
        (b"'invalid_price'", True),
        (b"'edge_flow'", True),
        (b"'edge_price'", True),
        (b"'future_flow'", True),
        (b"'missing_flow'", True),
        (b"'stale_flow'", False),
    )
    if ambiguity:
        cases += (
            (b"'repeat_stale'", True),
            (b"'repeat_fresh'", True),
            (b"'conflict_stale_first'", True),
            (b"'conflict_fresh_first'", True),
            (b"'bad_flow_date'", True),
            (b"'price_conflict'", True),
        )
    for case, enabled in cases:
        chunks = [*base]
        chunks.extend(
            remap(raw)
            for migration_id, (raw, _) in candidates.items()
            if enabled or migration_id != "BR-C-ETFIQ-CAPTURE-01"
        )
        sql = fixture.replace(case_token, case).replace(
            flag_token, b"true" if enabled else b"false"
        )
        subprocess.run(cmd, input=b"\n".join([*chunks, sql, rollback]), check=True, timeout=30)
    parser, null_fixture = (verified_bytes(*item) for item in NULL_PERCENT_INPUTS)
    chunks = [*base, *(remap(raw) for raw, _ in candidates.values())]
    subprocess.run(
        cmd,
        input=b"\n".join(
            [*chunks, parser, null_fixture.replace(b"__P02_FIXED__", b"true"), rollback]
        ),
        check=True,
        timeout=30,
    )
    print("PASS: ETFIQ immutable family reason, old captures, negative markers and replay")


def validate_family_candidate(ledger):
    """Use the same structural and formatted LOC bounds as the v2 runtime."""
    from scripts.check_plpgsql import format_function, inspect_function

    for source in (
        registered_family_candidate(ledger),
        registered_vintage_candidate(ledger),
        registered_ambiguity_candidate(ledger),
    ):
        candidate = source.decode()
        before = inspect_function(candidate)
        formatted = format_function(candidate)
        loc = sum(bool(line.strip()) for line in formatted.splitlines())
        if (
            before != inspect_function(formatted)
            or before["nesting"] > 3
            or before["dynamic_statements"]
            or loc > 150
        ):
            raise ValueError("ETFIQ family candidate procedural budget")
        print(f"PASS: ETFIQ family/vintage candidate formatted LOC {loc}/150")
    validate_diagnostic_candidate(ledger)
    return []


def run_family_candidate(cmd, ledger, setup):
    """Run the exact TEST-only registered v3 artifact in the full route."""
    candidate = registered_family_candidate(ledger)
    parsers, fixture = (verified_bytes(path, sha) for path, sha in FAMILY_INPUTS[1:])
    token = b"__P02_CASE__"
    if fixture.count(token) != 1:
        raise ValueError("ETFIQ family case token mismatch")
    for case in (b"'fresh'", b"'stale_flow'", b"'invalid_price'"):
        chunks = [
            *setup,
            remap(candidate),
            parsers,
            fixture.replace(token, case),
            b"ROLLBACK TO SAVEPOINT etfiq_route_fixture; RELEASE SAVEPOINT etfiq_route_fixture;",
        ]
        subprocess.run(cmd, input=b"\n".join(chunks), check=True, timeout=30)
    print("PASS: ETFIQ registered family v3: 61 valid, 39 valid + 22 failed, 28 valid + 33 failed")
    print("PASS: ETFIQ registered family v3 replay and rollback")


NULL_PERCENT_INPUTS = (
    (
        "tests/fixtures/p02_null_percent_parser_double.sql",
        "d6d8c4bd79177e677d85e6719319beeddc7a7c87ee115e5eb190e32495ac4330",
    ),
    (
        "tests/fixtures/p02_null_percent_runtime.sql",
        "cf1ea22e7c73841a9ad59a4eaf9364102f1c0c80d3ee265a99fa2d35958e6549",
    ),
)


def render_null_percent_candidate(ledger):
    """Reversible source delta only; not registered or authorized for deployment."""
    original = admitted(
        ledger,
        "BR-C-ETFIQ-ATTEMPT-01",
        "business-radar/control-plane/audit/record_etfiq_failure_attempt_v1.sql",
        "5e48faab57742663e19de26e1e6f90697e5fd149772db4cf157f6891a2018e4b",
    )
    # admitted() remaps namespaces: verify the unmodified bytes before rendering.
    raw = verified_bytes(
        "business-radar/control-plane/audit/record_etfiq_failure_attempt_v1.sql",
        "5e48faab57742663e19de26e1e6f90697e5fd149772db4cf157f6891a2018e4b",
    )
    if original != remap(raw):
        raise ValueError("Null-percent predecessor remap mismatch")
    changes = (
        (
            b"CREATE FUNCTION investment_os_internal.",
            b"CREATE OR REPLACE FUNCTION investment_os_internal.",
        ),
        (
            b"        OR coalesce(r.notes->>'reason','') NOT IN "
            b"('INVALID_SCHEMA','STALE_VINTAGE','SOURCE_UNAVAILABLE')",
            b"        OR coalesce(r.notes->>'reason','') NOT IN\n"
            b"            ('INVALID_SCHEMA','STALE_VINTAGE','SOURCE_UNAVAILABLE','PERCENT_NOT_PUBLISHED')",
        ),
    )
    candidate = raw
    for anchor, replacement in changes:
        if candidate.count(anchor) != 1 or replacement in candidate:
            raise ValueError("Null-percent candidate anchor mismatch")
        candidate = candidate.replace(anchor, replacement)
    expected = "138f4aa08b7de33c2461b83e08865ee9f47ee9ffb077bbc9c62b440195617371"
    if hashlib.sha256(candidate).hexdigest() != expected:
        raise ValueError("Null-percent candidate digest mismatch")
    inverse = candidate
    for anchor, replacement in reversed(changes):
        if inverse.count(replacement) != 1:
            raise ValueError("Null-percent inverse mismatch")
        inverse = inverse.replace(replacement, anchor)
    if inverse != raw:
        raise ValueError("Null-percent rollback bytes mismatch")
    return candidate


SPLIT_INPUTS = (
    (
        "tests/fixtures/p02_attempt_due_guard_candidate.sql",
        "ee9e04a0c51ef3476c424c655bc600d90ec918223f0e8efcd114f834381b494f",
    ),
    (
        "tests/fixtures/p02_attempt_split_candidate.sql",
        "40346c4e683b94ae99518ed87684ebb9abc5239ad2c0240b2465a10ec842de07",
    ),
)


def render_attempt_split(ledger):
    """Owner-approved scoped extraction; isolated TEST candidate, not admitted."""
    original = render_null_percent_candidate(ledger)
    guard, main = (verified_bytes(*item) for item in SPLIT_INPUTS)
    start = b"    IF EXISTS(SELECT 1 FROM public.decision_radar_occurrence_attempts"
    end = b"    THEN RAISE EXCEPTION 'ETFIQ_ATTEMPT_NOT_DUE'; END IF;"
    if original.count(start) != 1 or original.count(end) != 1:
        raise ValueError("Exact due predicate anchor mismatch")
    a, b = original.index(start), original.index(end)
    old = original[a:b]
    call = (
        b"    IF NOT investment_os_internal.br_etfiq_attempt_due_guard_v1"
        b"(target,r.recorded_at,stamp,slot)\n"
    )
    if original[:a] + call + original[b:] != main:
        raise ValueError("Main changed outside the single approved extraction")
    extracted = old.removeprefix(b"    IF ").rstrip()
    for source, target in (
        (b"occurrence_id=target", b"occurrence_id=p_target"),
        (b"slot_at>slot", b"slot_at>p_slot"),
        (b"slot_at>=slot", b"slot_at>=p_slot"),
        (b"(r.recorded_at)", b"(p_recorded_at)"),
        (b"(stamp)", b"(p_stamp)"),
        (b"next_check_at<=slot", b"next_check_at<=p_slot"),
    ):
        extracted = extracted.replace(source, target)
    if guard.count(extracted) != 1 or main.replace(call, old) != original:
        raise ValueError("Guard predicate or inverse mismatch")
    return guard, main


def registered_attempt_split(ledger):
    """Read the append-only TEST closure and verify the exact qualified candidate."""
    candidate_guard, candidate_main = render_attempt_split(ledger)
    expected = (
        (
            "BR-C-ETFIQ-ATTEMPT-GUARD-01",
            "bounded_etfiq_attempt_due_guard_v1",
            ["BR-C-ETFIQ-ATTEMPT-01"],
            candidate_guard.replace(b"PROPOSED unregistered TEST-only", b"Registered TEST-only", 1),
        ),
        (
            "BR-C-ETFIQ-ATTEMPT-02",
            "bounded_etfiq_failure_attempt_v2",
            [
                "BR-C-ETFIQ-ATTEMPT-01",
                "BR-C-SHARED-14",
                "BR-C-ETFIQ-PROOF-01",
                "BR-C-ETFIQ-FAILURE-01",
                "BR-C-ETFIQ-ATTEMPT-GUARD-01",
            ],
            candidate_main,
        ),
    )
    sources = []
    for migration_id, profile_name, dependencies, candidate in expected:
        rows = [row for row in ledger["migrations"] if row["id"] == migration_id]
        if len(rows) != 1:
            raise ValueError("Missing or duplicate ETFIQ registered attempt dependency")
        row = rows[0]
        profile = PROFILES[profile_name]
        if (
            row["path"] != profile["source"]
            or row["sha256"] != profile["sha256"]
            or row["status"] != "TEST_ONLY"
            or row["depends_on"] != dependencies
            or row["process_id"] != profile["id"]
            or row["contract"]["test_profile"] != profile_name
            or not runtime_profile_valid(row["contract"])
        ):
            raise ValueError("Unverified ETFIQ registered attempt dependency")
        raw = verified_bytes(row["path"], row["sha256"])
        if raw != candidate:
            raise ValueError("Registered attempt differs from the qualified candidate")
        sources.append(raw)
    return tuple(sources)


def validate_null_percent_candidate(ledger):
    """Qualify the split at the unchanged 100 LOC limit; retain historical regression."""
    from pglast.parser import parse_sql_json

    from scripts.check_plpgsql import format_function, inspect_function

    try:
        validate_parser_fixture(NULL_PERCENT_INPUTS[0], [["pg_temp", "parse_etfiq_flows_v1"]])
        sources = registered_attempt_split(ledger)
        for raw, name in zip(
            sources,
            ("br_etfiq_attempt_due_guard_v1", "br_etfiq_record_page_failure_attempt_v1"),
            strict=True,
        ):
            candidate = raw.decode()
            statements = json.loads(parse_sql_json(candidate))["stmts"]
            if len(statements) != 2:
                raise ValueError("Unexpected split statement count")
            node = statements[0]["stmt"]["CreateFunctionStmt"]
            names = [part["String"]["sval"] for part in node["funcname"]]
            if (
                names != ["investment_os_internal", name]
                or "GrantStmt" not in statements[1]["stmt"]
            ):
                raise ValueError("Unexpected split function or ACL statement")
            if node.get("replace", False) != (name == "br_etfiq_record_page_failure_attempt_v1"):
                raise ValueError("Unexpected split replacement")
            for option in node["options"]:
                item = option["DefElem"]
                if item["defname"] == "security" and item.get("arg", {}).get("Boolean", {}).get(
                    "boolval"
                ):
                    raise ValueError("Unexpected SECURITY DEFINER")
            before = inspect_function(candidate)
            formatted = format_function(candidate)
            after = inspect_function(formatted)
            if before != after or before["nesting"] > 3 or before["dynamic_statements"]:
                raise ValueError("Split procedural structural budget")
            loc = sum(bool(line.strip()) for line in formatted.splitlines())
            if loc > 100:
                return [f"Null-percent split {name} formatted LOC {loc}/100"]
            print(f"PASS: null-percent split {name} formatted LOC {loc}/100")
    except Exception:
        return ["Null-percent split exact source/parser/formatter gate"]
    return []


def run_null_percent_candidate(cmd, ledger, setup):
    """Reproduce baseline rollback and qualify candidate using separate temp transactions."""
    baseline = registered_family_candidate(ledger)
    candidate = render_null_percent_candidate(ledger)
    family_parsers = verified_bytes(*FAMILY_INPUTS[1])
    parser, fixture = (verified_bytes(path, sha) for path, sha in NULL_PERCENT_INPUTS)
    token = b"__P02_FIXED__"
    if fixture.count(token) != 1:
        raise ValueError("Null-percent fixture token mismatch")
    guard, split = registered_attempt_split(ledger)
    for variant in ("baseline", "historical", "split"):
        fixed = variant != "baseline"
        chunks = [*setup, remap(baseline), family_parsers, parser]
        if variant == "historical":
            chunks.append(remap(candidate))
        elif variant == "split":
            chunks.extend([remap(guard), remap(split)])
        chunks.extend(
            [
                fixture.replace(token, b"true" if fixed else b"false"),
                b"ROLLBACK TO SAVEPOINT etfiq_route_fixture; RELEASE SAVEPOINT etfiq_route_fixture;",
            ]
        )
        subprocess.run(cmd, input=b"\n".join(chunks), check=True, timeout=30)
    print("PASS: ETFIQ null-percent baseline rollback, historical/split 60/1 settlement, replay")


def run(cmd, ledger, profile, successor=None, *, family_only=False):
    if family_only and successor is None:
        raise ValueError("ETFIQ family qualification requires the v2 closure")
    page = PROFILES["bounded_etfiq_page_finalizer_v1"]
    attempt = PROFILES["bounded_etfiq_failure_attempt_v1"]
    slot = PROFILES["bounded_treasury_warsaw_plan_v1"]
    chunks = [
        b"SAVEPOINT etfiq_route_fixture;",
        CLONE,
        verified_bytes(page["dependency_fixture"], page["dependency_fixture_sha256"]),
        verified_bytes(profile["dependency_fixture"], profile["dependency_fixture_sha256"]),
        remap(verified_bytes(slot["dependency_fixture"], slot["dependency_fixture_sha256"])),
        remap(verified_bytes(attempt["dependency_fixture"], attempt["dependency_fixture_sha256"])),
    ]
    for migration_id, path, digest in PAGE_DEPENDENCIES:
        chunks.append(admitted(ledger, migration_id, path, digest))
    for migration_id, name in EXTRA:
        dependency = PROFILES[name]
        chunks.append(admitted(ledger, migration_id, dependency["source"], dependency["sha256"]))
    chunks.append(remap(verified_bytes(profile["source"], profile["sha256"])))
    if successor is None:
        chunks.extend(
            [
                verified_bytes(profile["test"], profile["test_sha256"]),
                (ROOT / "tests/fixtures/p02_receipt_route_namespace.sql").read_bytes(),
            ]
        )
    else:
        for migration_id, name in (
            ("BR-C-ETFIQ-MANIFEST-01", "bounded_etfiq_manifest_v1"),
            ("BR-C-ETFIQ-PREPARE-02", "bounded_etfiq_prepare_response_v2"),
            ("BR-C-ETFIQ-PAGEFINAL-02", "bounded_etfiq_page_finalizer_v2"),
            ("BR-C-ETFIQ-FAILFINAL-02", "bounded_etfiq_failure_finalizer_v2"),
            ("BR-C-ETFIQ-ROUTE-02", "bounded_etfiq_batch_route_v2"),
            ("BR-C-ETFIQ-BATCHFINAL-02", "bounded_etfiq_batch_finalizer_v2"),
        ):
            dependency = PROFILES[name]
            chunks.append(
                admitted(ledger, migration_id, dependency["source"], dependency["sha256"])
            )
        if family_only:
            run_family_candidate(cmd, ledger, chunks)
            run_null_percent_candidate(cmd, ledger, chunks)
            run_vintage_candidate(cmd, ledger, chunks)
            run_family_diagnostics(cmd, ledger, chunks)
            run_family_diagnostics(cmd, ledger, chunks, ambiguity=True)
            return
        chunks.append(verified_bytes(successor["test"], successor["test_sha256"]))
    chunks.append(
        b"ROLLBACK TO SAVEPOINT etfiq_route_fixture; RELEASE SAVEPOINT etfiq_route_fixture;"
    )
    subprocess.run(cmd, input=b"\n".join(chunks), check=True, timeout=30)
    if successor is None:
        print("PASS: ETFIQ exact route, page and batch composition, mixed failure and replay")
    else:
        print("PASS: ETFIQ 214 mixed-vintage targets, exact Silver, deferred queue and rollback")
