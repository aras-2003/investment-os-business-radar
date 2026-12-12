"""Exercise the exact guarded in-place upgrade in a disposable PostgreSQL database."""

import argparse
import subprocess

from scripts.bronze_scope_v5_release import BASELINE, ROWS, TARGET, make_forward
from scripts.shared_bronze_release import CATALOG


def run(container):
    commit = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
    # Run last on the disposable postgres database, after historical replay tests.
    db = "postgres"
    cmd = ["docker", "exec", "-i", container, "psql", "-X", "-qAt", "-v", "ON_ERROR_STOP=1"]
    cmd += ["-U", "postgres", "-d", db]

    def sql(body):
        result = subprocess.run(
            cmd, input=body, text=True, capture_output=True, check=False, timeout=60
        )
        if result.returncode:
            # Offline synthetic database only; print a bounded diagnostic.
            raise ValueError("Bronze v5 offline SQL failure: " + result.stderr[-400:])
        return result.stdout.strip()

    def reject(body, marker):
        result = subprocess.run(
            cmd, input=body, text=True, capture_output=True, check=False, timeout=60
        )
        if result.returncode == 0 or marker not in result.stderr:
            raise ValueError("Bronze v5 expected refusal")

    catalog = "SET search_path=pg_catalog;\n" + CATALOG + ";"
    rows = "SET search_path=pg_catalog;\n" + ROWS + ";"
    if int(sql("SELECT count(*) FROM investment_os_internal.br_bronze_capture_v1;")) < 1:
        raise ValueError("Bronze v5 requires populated offline history fixtures")
    if sql(catalog) != BASELINE:
        raise ValueError("Bronze v5 reference baseline mismatch")
    initial = sql(rows)
    forward = make_forward(commit)
    sql(forward.removesuffix("COMMIT;\n") + "ROLLBACK;\n")
    if sql(catalog) != BASELINE or sql(rows) != initial:
        raise ValueError("Bronze v5 rollback changed baseline")
    reject(forward.replace(TARGET, "0" * 64), "BRONZE_V5_PRESERVATION")
    if sql(catalog) != BASELINE or sql(rows) != initial:
        raise ValueError("Bronze v5 failed postcondition did not rollback")
    sql(forward)
    if sql(catalog) != TARGET or sql(rows) != initial:
        raise ValueError("Bronze v5 successful upgrade changed rows")
    reject(forward, "BRONZE_V5_BASELINE_DRIFT")
    if sql(catalog) != TARGET or sql(rows) != initial:
        raise ValueError("Bronze v5 repeat changed catalog or rows")
    print("PASS: Bronze v5 guarded in-place upgrade, rollback, preservation, repeat refusal")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--container", required=True)
    run(parser.parse_args().container)
