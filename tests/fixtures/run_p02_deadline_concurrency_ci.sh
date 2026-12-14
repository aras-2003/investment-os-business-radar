#!/usr/bin/env bash
# Branch-only evidence: disposable offline PostgreSQL; never deploy or merge.
set -euo pipefail
cd "$(git rev-parse --show-toplevel)"
name="$1"
db=p02_deadline_concurrency
test "$(docker inspect -f '{{.HostConfig.NetworkMode}}' "$name")" = none
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
docker inspect -f '{{.Image}}' "$name"
python3 - "$tmp/setup.sql" <<'PY'
import hashlib
import json
import pathlib
import sys

root = pathlib.Path(".")
fixture = json.loads((root / "tests/fixtures/p02_deadline_concurrency_inputs.json").read_text())
assert fixture["candidate_ref"] == "756373b824429e9213d33fc261c820813913be5a"
assert fixture["synthetic_fixture_ref"] == "8d9c581e381941c21bf11ca7f556c3be35fb4346"
manifest = (root / "architecture/P02-ETFIQ-DEADLINE-PATCH-REV3-DRAFT.json").read_bytes()
def blob(raw):
    return hashlib.sha1(f"blob {len(raw)}\0".encode() + raw).hexdigest()

assert blob(manifest) == "170431007f1a35cbe0aa26e16e3057d3b8265ce3"
patch = json.loads(manifest)
ledger = json.loads((root / "architecture/migrations.json").read_text())["migrations"]
sources = {}
for item in fixture["sources"]:
    raw = item["sql"].encode()
    assert blob(raw) == item["blob"], item["name"]
    assert item["name"] not in sources
    sources[item["name"]] = item["sql"]
assert len(sources) == 4
canonical = {}
for entry in fixture["registered"]:
    row, = [e for e in ledger if e["id"] == entry["id"]]
    assert row["path"] == entry["path"] and row["sha256"] == entry["sha256"]
    assert row["status"] == "TEST_ONLY"
    raw = (root / entry["path"]).read_bytes()
    assert hashlib.sha256(raw).hexdigest() == entry["sha256"], entry["id"]
    assert entry["path"] not in canonical
    canonical[entry["path"]] = raw.decode()
assert len(canonical) == 41
patched = []
for artifact in patch["artifacts"]:
    text = canonical[artifact["path"]]
    assert hashlib.sha256(text.encode()).hexdigest() == artifact["base_sha256"]
    for change in artifact["replacements"]:
        assert text.count(change["anchor"]) == change["count"], artifact["process"]
        text = text.replace(change["anchor"], change["replacement"])
    text = text.replace("CREATE FUNCTION ", "CREATE OR REPLACE FUNCTION ", 1)
    assert hashlib.sha256(text.encode()).hexdigest() == artifact["candidate_sha256"]
    patched.append(text)
assert len(patched) == 5
additional = []
for artifact in patch['additional_artifacts']:
    sql = artifact['sql']
    assert hashlib.sha256(sql.encode()).hexdigest() == artifact['sha256']
    additional.append(sql)
assert len(additional) == 1
# The previous CI fixture supplies only synthetic application tables and test doubles.
old = sources["p02_g2_concurrency_dependencies.sql"]
start = old.index("CREATE TABLE radar_runtime.etfiq_fetch_log")
dep = "CREATE SCHEMA investment_os_internal;\nCREATE SCHEMA radar_runtime;\n" + old[start:]
app = sources["etfiq_write_event_dependencies.sql"]
app = app.replace("CREATE TEMP TABLE", "CREATE TABLE").replace("ON COMMIT DROP", "")
app = app.replace("pg_temp.br_bronze_retrieval_event_v1", "investment_os_internal.br_bronze_retrieval_event_v1")
app = app.replace("pg_temp.", "public.")
app += "\nDROP TRIGGER etfiq_test_bind_receipt ON public.decision_radar_ingestion_receipts;\n"
app += "DROP FUNCTION public.decision_radar_occurrence_queue_v1(timestamptz);\n"
chunks = [
    "SET TIME ZONE 'UTC'; SET DateStyle TO 'ISO, YMD';",
    dep,
    *canonical.values(),
    app,
    sources["p02_g2_concurrency_mocks.sql"],
    *additional,
    "DO $manifest$\nDECLARE\n    t constant timestamptz := '2026-01-15 07:00:00+00';\n    req constant jsonb := '[{\"kind\":\"VOO\",\"url\":\"https://etfiq.com/markets/\",\"request_id\":101}]';\n    ids constant bigint[] := ARRAY[1,2,3]::bigint[];\nBEGIN\n    IF investment_os_internal.br_etfiq_validate_request_manifest_v1(\n        t,t,t+interval '1 minute',req,ids,ids,101) IS DISTINCT FROM req->0\n    THEN RAISE EXCEPTION 'P02_MANIFEST_VALID'; END IF;\n    BEGIN\n        PERFORM investment_os_internal.br_etfiq_validate_request_manifest_v1(\n            t,t,t,req||req,ids,ids,101);\n        RAISE EXCEPTION 'P02_DUPLICATE_ACCEPTED';\n    EXCEPTION WHEN raise_exception THEN\n        IF SQLERRM<>'ETFIQ_TRANSPORT_REQUESTS' THEN RAISE; END IF;\n    END;\n    BEGIN\n        PERFORM investment_os_internal.br_etfiq_validate_request_manifest_v1(\n            t,t,t,jsonb_set(req,'{0,url}','\"https://example.invalid/\"'),ids,ids,101);\n        RAISE EXCEPTION 'P02_WRONG_URL_ACCEPTED';\n    EXCEPTION WHEN raise_exception THEN\n        IF SQLERRM<>'ETFIQ_TRANSPORT_REQUESTS' THEN RAISE; END IF;\n    END;\n    BEGIN\n        PERFORM investment_os_internal.br_etfiq_validate_request_manifest_v1(\n            t,t,t,req,ids,ARRAY[1,2]::bigint[],101);\n        RAISE EXCEPTION 'P02_WRONG_SCOPE_ACCEPTED';\n    EXCEPTION WHEN raise_exception THEN\n        IF SQLERRM<>'ETFIQ_TRANSPORT_DISPATCH' THEN RAISE; END IF;\n    END;\n    IF has_function_privilege('anon',\n        'investment_os_internal.br_etfiq_validate_request_manifest_v1(timestamptz,timestamptz,timestamptz,jsonb,bigint[],bigint[],bigint)','EXECUTE')\n    THEN RAISE EXCEPTION 'P02_MANIFEST_ACL'; END IF;\n    RAISE NOTICE 'PASS_P02_MANIFEST: exact request, duplicate, URL, scope, ACL';\nEND;\n$manifest$;",
    *patched,
    sources["p02_g2_concurrency_seed.sql"],
]
pathlib.Path(sys.argv[1]).write_text("\n".join(chunks))
print("P02 deadline: 41 exact ledger artifacts, 5 candidate digests, 4 synthetic fixtures verified")
PY
psql_ci() {
    docker exec -i "$name" psql -X -qAt -v ON_ERROR_STOP=1 -U postgres -d "$db" "$@"
}
wait_for() {
    local query="$1"
    for attempt in $(seq 1 50); do
        if test "$(psql_ci -c "$query")" = 1; then return 0; fi
        sleep 0.1
    done
    return 1
}
route_sql="SELECT investment_os_internal.br_control_process_etfiq_batch_v1(run_key) FROM radar_runtime.etfiq_fetch_log;"
page_sql="SELECT public.p02_g2_test_page_v1();"
held="SELECT count(*) FROM pg_stat_activity WHERE application_name='p02_deadline_a' AND wait_event='PgSleep'"
blocked="SELECT count(*) FROM pg_stat_activity WHERE application_name='p02_deadline_b' AND wait_event_type='Lock' AND wait_event='advisory' AND EXISTS (SELECT 1 FROM pg_stat_activity WHERE application_name='p02_deadline_a' AND wait_event='PgSleep')"
run_pair() {
    local phase="$1" mode="$2" query a b
    query="$route_sql"
    if test "$phase" = page; then query="$page_sql"; fi
    {
        printf '%s\n' 'BEGIN;' "SET LOCAL application_name='p02_deadline_a';" \
            "SET LOCAL lock_timeout='15s';" "SET LOCAL statement_timeout='25s';" \
            "$query" 'SELECT pg_sleep(8);' "$mode;"
    } | psql_ci >"$tmp/a.json" &
    a=$!
    wait_for "$held" || {
        wait "$a" || true
        cat "$tmp/a.json"
        echo 'FAIL: A did not hold transaction'
        return 1
    }
    if test "$phase" = page; then
        {
            printf '%s\n' 'BEGIN;' "SET LOCAL application_name='p02_deadline_b';" \
                "SET LOCAL lock_timeout='15s';" "SET LOCAL statement_timeout='25s';" \
                "$query" 'COMMIT;'
        } | psql_ci >"$tmp/b.json" &
        b=$!
        wait_for "$blocked" || {
            wait "$a" || true
            wait "$b" || true
            echo 'FAIL: no actual overlapping advisory lock wait'
            return 1
        }
        wait "$b"
    else
        {
            printf '%s\n' 'BEGIN;' "SET LOCAL application_name='p02_deadline_b';" \
                "SET LOCAL statement_timeout='4s';" "$held;" "$query" "$held;" 'COMMIT;'
        } | psql_ci >"$tmp/b.json"
    fi
    wait "$a"
    python3 - "$phase" "$mode" "$tmp/a.json" "$tmp/b.json" <<'PY'
import json
import pathlib
import sys

phase, mode, a_path, b_path = sys.argv[1:]
def result(path):
    lines = pathlib.Path(path).read_text().splitlines()
    rows = [json.loads(line) for line in lines if line.startswith("{")]
    assert len(rows) == 1, lines
    return rows[0], lines

a, _ = result(a_path)
b, lines = result(b_path)
if phase == "page":
    assert a["status"] == "FINALIZED" and a["saved"] == 3, a
    expected = "ALREADY_TERMINAL" if mode == "COMMIT" else "FINALIZED"
    assert b["status"] == expected, b
else:
    assert a["status"] == "PARTIAL" and a["receipts"] == 4 and a["failures"] == 1, a
    assert b["status"] == "BUSY", b
    assert lines.count("1") == 2, lines
print(f"PASS: {phase}/{mode} actual overlapping sessions; A={a['status']} B={b['status']}")
PY
}
for phase in route page; do
    for mode in COMMIT ROLLBACK; do
        docker exec "$name" createdb -U postgres "$db"
        psql_ci --single-transaction <"$tmp/setup.sql"
        run_pair "$phase" "$mode"
        outcome="$(psql_ci -c "$route_sql")"
        if test "$phase" = route && test "$mode" = COMMIT; then
            expected=FINALIZED
        else
            expected=PARTIAL
        fi
        python3 - "$outcome" "$expected" <<'PY'
import json
import sys
result = json.loads(sys.argv[1])
assert result["status"] == sys.argv[2], result
PY
        test "$(psql_ci -c 'SELECT public.p02_g2_test_counts_v1()')" = t
        psql_ci -c "$route_sql" | python3 -c 'import json,sys; r=json.load(sys.stdin); assert r["status"]=="FINALIZED" and r["replay"] is True'
        test "$(psql_ci -c 'SELECT public.p02_g2_test_counts_v1()')" = t
        echo "PASS: $phase/$mode 3 facts, 4 receipts, 1 attempt, 1 event, zero archives; replay"
        docker exec "$name" dropdb -U postgres "$db"
    done
done
echo 'PASS_P02_DEADLINE_CONCURRENCY: 4/4 real session overlaps, exact candidate; synthetic parser/queue'
