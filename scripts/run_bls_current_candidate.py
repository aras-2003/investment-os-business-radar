"""Offline BLS current Bronze qualification; never deploy or fetch a provider."""

import argparse
import subprocess
from pathlib import Path


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--container", required=True)
    args = parser.parse_args()
    cmd = ["docker", "exec", "-i", args.container, "psql", "-X", "-v", "ON_ERROR_STOP=1"]
    cmd += ["-U", "postgres", "-d", "postgres"]
    paths = (
        "scripts/templates/bls_current_scope_candidate.sql.in",
        "scripts/templates/bls_current_parser_candidate.sql.in",
        "scripts/templates/bls_current_capture_candidate.sql.in",
        "scripts/templates/bls_current_parity.sql.in",
        "scripts/templates/bls_current_capture_parity.sql.in",
    )
    source = "\n".join(Path(p).read_text() for p in paths)
    subprocess.run(
        cmd,
        input="BEGIN; SET LOCAL statement_timeout='60s';\n" + source + "\nROLLBACK;",
        text=True,
        check=True,
        timeout=90,
    )
    print("PASS: BLS current Bronze candidate (rollback-only, no provider request)")


if __name__ == "__main__":
    main()
