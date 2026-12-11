#!/usr/bin/env bash
# Run only inside the disposable PostgreSQL container provided by CI.
set -euo pipefail
name="$1"
tmp="$2"
psql_test() {
    docker exec -i "$name" psql -X -qAt -v ON_ERROR_STOP=1 -U postgres -d postgres "$@"
}
snapshot() {
    psql_test -v 'schemas=["example_drift"]' < scripts/export_schema_manifest.sql > "$1"
}
psql_test < tests/fixtures/schema_drift.sql
snapshot "$tmp/catalog-expected.json"
snapshot "$tmp/catalog-observed.json"
python3 scripts/check_schema_drift.py \
    --expected "$tmp/catalog-expected.json" --observed "$tmp/catalog-observed.json"

assert_change() {
    local category="$1" field="$2" ddl="$3" rc=0
    printf '%s\n' "$ddl" | psql_test
    snapshot "$tmp/catalog-observed.json"
    python3 scripts/check_schema_drift.py \
        --expected "$tmp/catalog-expected.json" --observed "$tmp/catalog-observed.json" \
        > "$tmp/catalog-report.json" || rc=$?
    test "$rc" = 1
    python3 -c 'import json,sys; r=json.load(open(sys.argv[1])); assert r["by_kind"][sys.argv[2]][sys.argv[3]] >= 1' \
        "$tmp/catalog-report.json" "$category" "$field"
    cp "$tmp/catalog-observed.json" "$tmp/catalog-expected.json"
    echo "PASS: detected $category / $field"
}

assert_change column definition_changed 'ALTER TABLE example_drift.sample ALTER COLUMN value SET DEFAULT 1;'
assert_change relation definition_changed 'ALTER TABLE example_drift.sample FORCE ROW LEVEL SECURITY;'
assert_change relation acl_changed 'GRANT SELECT ON example_drift.sample TO example_reader;'
assert_change column acl_changed 'GRANT UPDATE (value) ON example_drift.sample TO example_reader;'
assert_change schema acl_changed 'GRANT USAGE ON SCHEMA example_drift TO example_reader;'
assert_change policy definition_changed 'ALTER POLICY sample_policy ON example_drift.sample USING (id > 1);'
assert_change trigger definition_changed 'ALTER TABLE example_drift.sample DISABLE TRIGGER sample_trigger;'
assert_change index missing 'DROP INDEX example_drift.sample_value_idx;'
assert_change constraint missing 'ALTER TABLE example_drift.sample DROP CONSTRAINT nonnegative;'
assert_change routine acl_changed 'REVOKE EXECUTE ON FUNCTION example_drift.identity_value(integer) FROM PUBLIC;'
assert_change sequence definition_changed 'ALTER SEQUENCE example_drift.sample_seq INCREMENT BY 2;'
assert_change relation unexpected 'CREATE TABLE example_drift.new_table (id integer);'

# A requested schema that does not exist must never compare as clean.
psql_test -v 'schemas=["does_not_exist"]' < scripts/export_schema_manifest.sql > "$tmp/missing-schema.json"
rc=0
python3 scripts/check_schema_drift.py --expected "$tmp/missing-schema.json" \
    --observed "$tmp/missing-schema.json" || rc=$?
test "$rc" = 2
echo "PASS: missing requested schema rejected"
