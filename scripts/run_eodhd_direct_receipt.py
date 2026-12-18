"""Exercise the exact admitted direct receipt closure in a disposable database."""

import subprocess

from scripts.eodhd_direct_profiles import DIRECT_PROFILES, TEST, TEST_SHA
from scripts.p01_direct_receipt_rehearsal import ROOT, build, sha


def qualified_sql(ledger, prefix):
    artifacts = []
    for key, profile in DIRECT_PROFILES.items():
        matches = [row for row in ledger["migrations"] if row["path"] == profile["source"]]
        raw = (ROOT / profile["source"]).read_text()
        if (
            len(matches) != 1
            or matches[0]["status"] != "TEST_ONLY"
            or matches[0]["sha256"] != profile["sha256"]
            or matches[0]["contract"]["test_profile"] != key
            or sha(raw) != profile["sha256"]
        ):
            raise ValueError("Unverified direct receipt artifact")
        artifacts.append(raw)
    fixture = (ROOT / TEST).read_text()
    if sha(fixture) != TEST_SHA:
        raise ValueError("Unverified direct receipt parity")
    return build(prefix, artifacts, fixture)


def run(container, ledger):
    db = "p01_eodhd_direct_receipt_admission"
    prefix = "p01d_92f54ad1"
    sql = qualified_sql(ledger, prefix)
    sql += "\nDO $$ BEGIN IF EXISTS (SELECT 1 FROM pg_namespace WHERE nspname LIKE 'p01d_92f54ad1_%') THEN RAISE EXCEPTION 'DIRECT_CLEANUP'; END IF; END $$;"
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
    print("PASS: EODHD direct receipt exact synthetic closure, ACL, replay, expiry, cleanup")
