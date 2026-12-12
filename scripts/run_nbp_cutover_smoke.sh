#!/usr/bin/env bash
# Exact generated cutover/rollback artifact, isolated PostgreSQL only.
set -euo pipefail

name="$1"
tmp="$2"
db=nbp_cutover
docker exec "$name" createdb -U postgres "$db"
for file in \
    tests/fixtures/nbp_adapter_mock.sql \
    tests/fixtures/nbp_authority_mock.sql \
    tests/fixtures/nbp_completion_dependencies.sql \
    tests/fixtures/nbp_cutover_fixture.sql; do
    docker exec -i "$name" psql -X -v ON_ERROR_STOP=1 -U postgres -d "$db" < "$file"
done
python3 -m scripts.build_nbp_cutover --commit "$(git rev-parse HEAD)" --output "$tmp/nbp-cutover.zip"
python3 -m zipfile -e "$tmp/nbp-cutover.zip" "$tmp/nbp-cutover"
psql_ci() {
    docker exec -i "$name" psql -X -qAt -v ON_ERROR_STOP=1 -U postgres -d "$db" "$@"
}
legacy_md5="$(psql_ci -c "select md5(pg_get_functiondef('radar_runtime.nbp_tick_v1(boolean)'::regprocedure))")"
wrong_md5=00000000000000000000000000000000
if psql_ci -v legacy_md5="$wrong_md5" < "$tmp/nbp-cutover/forward.sql"; then
    echo "FAIL: legacy drift accepted"
    exit 1
fi
test "$(psql_ci -c "select radar_runtime.nbp_tick_v1(false)->>'status'")" = LEGACY
test "$(psql_ci -c "select to_regprocedure('radar_runtime.nbp_tick_legacy_v1(boolean)') is null")" = t
psql_ci -v legacy_md5="$legacy_md5" < "$tmp/nbp-cutover/forward.sql"
test "$(psql_ci -c "select radar_runtime.nbp_tick_v1(false)->>'status'")" = NOT_DUE
test "$(psql_ci -c "select count(*) from net.mock_queue")" = 0
test "$(psql_ci -c "select count(*) from cron.job where active")" = 1
if psql_ci -v legacy_md5="$wrong_md5" < "$tmp/nbp-cutover/rollback.sql"; then
    echo "FAIL: rollback drift accepted"
    exit 1
fi
test "$(psql_ci -c "select radar_runtime.nbp_tick_v1(false)->>'status'")" = NOT_DUE
psql_ci -v legacy_md5="$legacy_md5" < "$tmp/nbp-cutover/rollback.sql"
test "$(psql_ci -c "select radar_runtime.nbp_tick_v1(false)->>'status'")" = LEGACY
test "$(psql_ci -c "select md5(pg_get_functiondef('radar_runtime.nbp_tick_v1(boolean)'::regprocedure))")" = "$legacy_md5"
test "$(psql_ci -c "select count(*) from cron.job where active")" = 1
test "$(psql_ci -c "select count(*) from net.mock_queue")" = 0
echo "PASS: exact NBP cutover, drift rejection and rollback with unchanged scheduler"
