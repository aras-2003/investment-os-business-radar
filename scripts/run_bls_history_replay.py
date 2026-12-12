"""Exercise historical capture replay on the existing offline PostgreSQL runner."""

import argparse
import subprocess

from scripts.bls_history_replay import TABLE
from scripts.bls_history_replay_sql import READBACK, replay_sql
from scripts.shared_bronze_release import CATALOG
from tests.test_bls_history_candidate import captures


def run(container):
    cmd = ["docker", "exec", "-i", container, "psql", "-X", "-qAt", "-v", "ON_ERROR_STOP=1"]
    cmd += ["-U", "postgres", "-d", "postgres"]

    def sql(body):
        return subprocess.run(
            cmd, input=body, text=True, capture_output=True, check=True, timeout=30
        ).stdout.strip()

    fingerprint = sql("SET search_path=pg_catalog;\n" + CATALOG + ";")
    forward = replay_sql(captures(), fingerprint)
    sql(forward)
    first = sql(READBACK)
    identity = f"SELECT jsonb_agg(to_jsonb(c) - 'body' ORDER BY capture_id) FROM {TABLE} c;"
    baseline = sql(identity)
    sql(forward)
    if sql(READBACK) != first or sql(identity) != baseline:
        raise ValueError("Replay changed stored identity or timestamps")
    failure = subprocess.run(
        cmd,
        input=replay_sql(captures(), "0" * 64),
        text=True,
        capture_output=True,
        check=False,
        timeout=30,
    )
    if failure.returncode == 0 or "BLS_HISTORY_TARGET_DRIFT" not in failure.stderr:
        raise ValueError("Catalog drift not rejected")
    if sql(identity) != baseline:
        raise ValueError("Failed replay changed stored captures")
    print("PASS: BLS history insert, replay identity, catalog drift rollback")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--container", required=True)
    run(parser.parse_args().container)
