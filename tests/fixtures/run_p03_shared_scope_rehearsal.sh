#!/usr/bin/env bash
# Evidence-only: local disposable PostgreSQL container with no network.
set -euo pipefail
cd "$(git rev-parse --show-toplevel)"
name="$1"
db=p03_shared_scope_rehearsal
test "$(docker inspect -f '{{.HostConfig.NetworkMode}}' "$name")" = none
tmp="$(mktemp -d)"
created=0
cleanup() {
    if test "$created" = 1; then
        docker exec "$name" dropdb -U postgres "$db" || true
    fi
    rm -rf "$tmp"
}
trap cleanup EXIT
python3 - "$tmp/setup.sql" <<'PY'
import hashlib
import json
import pathlib
import sys

ledger = json.loads(pathlib.Path("architecture/migrations.json").read_text())["migrations"]
ids = [
    "BR-B-SHARED-01", "BR-B-SHARED-08", "BR-C-SHARED-02",
    "BR-C-SHARED-08", "BR-C-SHARED-11", "BR-C-SHARED-14", "BR-C-RETRIEVAL-01",
]
chunks = [
    "BEGIN; SET LOCAL statement_timeout='20s'; SET LOCAL timezone='UTC';",
    "CREATE SCHEMA p03_pkg_rehearsal;",
    "REVOKE ALL ON SCHEMA p03_pkg_rehearsal FROM PUBLIC, anon, authenticated, service_role;",
]
for mid in ids:
    entry, = [e for e in ledger if e["id"] == mid]
    raw = pathlib.Path(entry["path"]).read_bytes()
    assert hashlib.sha256(raw).hexdigest() == entry["sha256"], mid
    chunks.append(raw.decode().replace("investment_os_internal.", "p03_pkg_rehearsal."))
for name in (
    "p03_shared_capture_scope_rehearsal.sql",
    "p03_shared_execution_scope_rehearsal.sql",
    "p03_shared_lineage_guards_rehearsal.sql",
    "p03_shared_scope_lineage_assertions.sql",
):
    chunks.append(pathlib.Path("tests/fixtures", name).read_text())
chunks.append("ROLLBACK;")
pathlib.Path(sys.argv[1]).write_text("\n".join(chunks))
print("PASS: seven exact baseline ledger SHA256 pins")
PY
docker exec "$name" createdb -U postgres "$db"
created=1
docker exec -i "$name" psql -X -v ON_ERROR_STOP=1 -U postgres -d "$db" < "$tmp/setup.sql"
test "$(docker exec "$name" psql -X -qAt -v ON_ERROR_STOP=1 -U postgres -d "$db" \
    -c "SELECT to_regnamespace('p03_pkg_rehearsal') IS NULL")" = t
echo 'PASS_P03_SHARED_SCOPE: exact Git fixtures, 26 rejections, rollback clean'
