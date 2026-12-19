"""Exact isolated IUIT wake/terminal-reconciliation test; network and Silver writer mocked."""

import subprocess

from scripts.eodhd_direct_profiles import DIRECT_PROFILES, TEST_SHA
from scripts.eodhd_direct_profiles import TEST as DIRECT_TEST
from scripts.eodhd_dispatch_profiles import DISPATCH_PROFILES, FIXTURE, FIXTURE_SHA, TEST
from scripts.eodhd_dispatch_profiles import TEST_SHA as DISPATCH_TEST_SHA
from scripts.p01_direct_receipt_rehearsal import ROOT, build, sha


def pinned(path, digest):
    raw = (ROOT / path).read_text()
    if sha(raw) != digest:
        raise ValueError("Unverified IUIT fixture or source")
    return raw


def registered(ledger, key, profile):
    matches = [row for row in ledger["migrations"] if row["path"] == profile["source"]]
    if (
        len(matches) != 1
        or matches[0]["status"] != "TEST_ONLY"
        or matches[0]["sha256"] != profile["sha256"]
        or matches[0]["contract"]["test_profile"] != key
    ):
        raise ValueError("Unverified IUIT migration")
    return pinned(profile["source"], profile["sha256"])


def qualified_sql(ledger, prefix):
    artifacts = [registered(ledger, key, p) for key, p in DIRECT_PROFILES.items()]
    artifacts.append(pinned(FIXTURE, FIXTURE_SHA))
    artifacts.extend(registered(ledger, key, p) for key, p in DISPATCH_PROFILES.items())
    fixture = pinned(TEST, DISPATCH_TEST_SHA)
    marker = "-- DIRECT_RECEIPT_SEED"
    if fixture.count(marker) != 1:
        raise ValueError("Unverified IUIT receipt seed location")
    fixture = fixture.replace(marker, pinned(DIRECT_TEST, TEST_SHA))
    return build(prefix, artifacts, fixture).replace(
        "PASS_DIRECT_RECEIPT_ROLLBACK", "PASS_IUIT_DISPATCH_ROLLBACK"
    )


def run(container, ledger):
    db = "p01_eodhd_dispatch_admission"
    prefix = "p01d_4d13b789"
    sql = qualified_sql(ledger, prefix)
    sql += (
        "\nDO $$ BEGIN IF EXISTS (SELECT 1 FROM pg_namespace "
        "WHERE nspname LIKE 'p01d_4d13b789_%') THEN RAISE EXCEPTION 'IUIT_CLEANUP'; "
        "END IF; END $$;"
    )
    subprocess.run(["docker", "exec", container, "createdb", "-U", "postgres", db], check=True)
    subprocess.run(
        [
            "docker",
            "exec",
            "-i",
            container,
            "psql",
            "-X",
            "-v",
            "ON_ERROR_STOP=1",
            "-U",
            "postgres",
            "-d",
            db,
        ],
        input=sql.encode(),
        check=True,
        timeout=30,
    )
    print("PASS: IUIT one-shot wake, direct terminal reconciliation, shared priority, rollback")
