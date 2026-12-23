#!/usr/bin/env bash
# Synthetic, isolated PostgreSQL smoke test: no host ports, data mounts or production access.
set -euo pipefail

name="radar-ci-postgres"
image="postgres:17.12-bookworm"

cleanup() {
    docker rm -f "$name" >/dev/null 2>&1 || true
}
trap cleanup EXIT

docker pull "$image"
docker run --detach --rm --name "$name" --network none \
    --env POSTGRES_HOST_AUTH_METHOD=trust "$image" >/dev/null

ready=0
for attempt in $(seq 1 60); do
    if docker exec "$name" pg_isready -h 127.0.0.1 -U postgres -d postgres >/dev/null 2>&1; then
        ready=1
        break
    fi
    sleep 1
done

if [ "$ready" -ne 1 ]; then
    echo "FAIL: isolated PostgreSQL did not become ready"
    exit 1
fi

{
    printf 'BEGIN;\n'
    cat tests/fixtures/atomic.sql tests/fixtures/runtime_assertions.sql
} | docker exec -i "$name" psql -X -v ON_ERROR_STOP=1 -U postgres -d postgres

echo "PASS: synthetic PostgreSQL execution and transaction rollback"

# Exact P01 psql COPY staging; disposable DB, no credential or network.
docker exec "$name" createdb -U postgres p01_copy_stage
python3 -m scripts.check_eodhd_copy_staging | \
    docker exec -i "$name" psql -X -qAt -v ON_ERROR_STOP=1 -U postgres -d p01_copy_stage
marker="$(python3 -c 'from scripts.check_eodhd_copy_staging import synthetic_input; print(synthetic_input().encode().hex())')"
stage_logs="$(docker logs "$name" 2>&1)"
if grep -Fq "$marker" <<< "$stage_logs"; then
    echo "FAIL: synthetic COPY data appeared in server logs"
    exit 1
fi
echo "PASS: P01 COPY rollback, commit, cleanup and log check"


# Exercise the read-only export and comparator on a disposable database.
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"; cleanup' EXIT
docker exec -i "$name" psql -X -q -v ON_ERROR_STOP=1 -U postgres -d postgres \
    < tests/fixtures/atomic.sql
for side in expected observed; do
    docker exec -i "$name" psql -X -qAt -v ON_ERROR_STOP=1 \
        -v 'schemas=["public"]' -U postgres -d postgres \
        < scripts/export_function_manifest.sql > "$tmp/$side.json"
done
python3 scripts/check_function_drift.py \
    --expected "$tmp/expected.json" --observed "$tmp/observed.json"
printf '%s\n' 'DROP FUNCTION public.example_ratio(numeric,numeric);' | \
    docker exec -i "$name" psql -X -q -v ON_ERROR_STOP=1 -U postgres -d postgres
docker exec -i "$name" psql -X -qAt -v ON_ERROR_STOP=1 \
    -v 'schemas=["public"]' -U postgres -d postgres \
    < scripts/export_function_manifest.sql > "$tmp/observed.json"
if python3 scripts/check_function_drift.py \
    --expected "$tmp/expected.json" --observed "$tmp/observed.json"; then
    echo "FAIL: missing deployed function was accepted"
    exit 1
fi
echo "PASS: actual manifest export, exact parity and missing-function detection"

# CD rehearsal for the one allowlisted Bronze pilot, using the exact tracked artifact.
printf '%s\n' 'CREATE ROLE anon NOLOGIN; CREATE ROLE authenticated NOLOGIN; CREATE ROLE service_role NOLOGIN;' | \
    docker exec -i "$name" psql -X -q -v ON_ERROR_STOP=1 -U postgres -d postgres
docker exec -i "$name" psql -X -v ON_ERROR_STOP=1 --single-transaction -U postgres -d postgres \
    < business-radar/bronze/nbp/transport_status_v1.sql
docker exec -i "$name" psql -X -v ON_ERROR_STOP=1 -U postgres -d postgres \
    < tests/fixtures/nbp_transport_parity.sql
echo "PASS: Bronze pilot exact artifact deployment and parity rehearsal"

# Test bounded catalog drift using actual DDL on the same disposable database.
bash scripts/run_schema_drift_smoke.sh "$name" "$tmp"

# Second narrowly admitted Bronze atom; prior migration remains unchanged.
docker exec -i "$name" psql -X -v ON_ERROR_STOP=1 --single-transaction -U postgres -d postgres \
    < business-radar/bronze/nbp/dispatch_status_v1.sql
docker exec -i "$name" psql -X -v ON_ERROR_STOP=1 -U postgres -d postgres \
    < tests/fixtures/nbp_dispatch_parity.sql
echo "PASS: NBP dispatch atom migration and parity rehearsal"

# Third atom: compatible response fingerprint only; no HTTP calls.
docker exec -i "$name" psql -X -v ON_ERROR_STOP=1 --single-transaction -U postgres -d postgres \
    < business-radar/bronze/nbp/capture_hash_v1.sql
docker exec -i "$name" psql -X -v ON_ERROR_STOP=1 -U postgres -d postgres \
    < tests/fixtures/nbp_capture_hash_parity.sql
echo "PASS: NBP capture fingerprint migration and parity rehearsal"

# Qualify transactional behavior offline; no application or transport admission.
python3 scripts/run_transport_profile.py --container "$name"

# Execute exact non-deployable candidate against signature-compatible offline stub.
python3 -m scripts.run_nbp_adapter

# Test authoritative caller with exact candidate, synthetic registry and due queue.
docker exec -i "$name" psql -X -v ON_ERROR_STOP=1 -U postgres -d postgres \
    < tests/fixtures/nbp_authority_mock.sql
docker exec -i "$name" psql -X -v ON_ERROR_STOP=1 -U postgres -d postgres \
    < tests/fixtures/nbp_authority_candidate.sql
docker exec -i "$name" psql -X -v ON_ERROR_STOP=1 -U postgres -d postgres \
    < tests/fixtures/nbp_authority_tests.sql
echo "PASS: NBP authority and lifecycle candidate"

# Read-only evidence gates against synthetic ACL and constrained capture state.
python3 -m scripts.run_evidence_gates

# Candidate managed-platform boundary: read-only metadata, synthetic drift tests.
python3 -m scripts.run_managed_egress_catalog

# Fourth admitted Bronze atom: typed completed evidence and composition with earlier atoms.
docker exec -i "$name" psql -X -v ON_ERROR_STOP=1 --single-transaction -U postgres -d postgres \
    < business-radar/bronze/nbp/capture_evidence_v1.sql
docker exec -i "$name" psql -X -v ON_ERROR_STOP=1 -U postgres -d postgres \
    < tests/fixtures/nbp_capture_evidence_parity.sql
echo "PASS: NBP completed response evidence and composed capture chain"

# Whole NBP DUE lifecycle in a fresh database on the existing offline runner.
docker exec "$name" createdb -U postgres nbp_lifecycle
for file in \
    business-radar/bronze/nbp/transport_status_v1.sql \
    business-radar/bronze/nbp/dispatch_status_v1.sql \
    business-radar/bronze/nbp/capture_hash_v1.sql \
    business-radar/bronze/nbp/capture_evidence_v1.sql \
    tests/fixtures/nbp_adapter_mock.sql \
    tests/fixtures/nbp_adapter_candidate.sql \
    tests/fixtures/nbp_authority_mock.sql \
    tests/fixtures/nbp_authority_candidate.sql \
    tests/fixtures/nbp_completion_dependencies.sql \
    tests/fixtures/nbp_completion_candidate.sql \
    tests/fixtures/nbp_lifecycle_tests.sql \
    tests/fixtures/nbp_finalize_candidate.sql \
    tests/fixtures/nbp_smoke_candidate.sql \
    tests/fixtures/nbp_worker_candidate.sql \
    tests/fixtures/nbp_worker_tests.sql; do
    docker exec -i "$name" psql -X -v ON_ERROR_STOP=1 -U postgres -d nbp_lifecycle < "$file"
done
echo "PASS: NBP DUE lifecycle from dispatch through constrained capture and receipt handoff"

# Rehearse exact generated forward and rollback package on fresh isolated database.
bash scripts/run_nbp_cutover_smoke.sh "$name" "$tmp"

# BLS current-snapshot parser replay: separate disposable database, no network.
docker exec "$name" createdb -U postgres bls_employment
for file in tests/fixtures/bls_employment_candidate.sql tests/fixtures/bls_employment_tests.sql; do
    docker exec -i "$name" psql -X -v ON_ERROR_STOP=1 -U postgres -d bls_employment < "$file"
done
echo "PASS: BLS current-snapshot candidate replay (offline only)"

# Exercise the response-to-receipt lifecycle with isolated synthetic dependencies.
for file in \
    tests/fixtures/bls_completion_dependencies.sql \
    tests/fixtures/bls_completion_candidate.sql \
    tests/fixtures/bls_completion_tests.sql; do
    docker exec -i "$name" psql -X -v ON_ERROR_STOP=1 -U postgres -d bls_employment < "$file"
done
echo "PASS: BLS response-to-receipt lifecycle candidate (offline only)"

# First admitted BLS application atom: exact request-body artifact, no HTTP.
docker exec -i "$name" psql -X -v ON_ERROR_STOP=1 --single-transaction -U postgres -d postgres \
    < business-radar/bronze/bls/request_body_v1.sql
docker exec -i "$name" psql -X -v ON_ERROR_STOP=1 -U postgres -d postgres \
    < tests/fixtures/bls_request_body_parity.sql
echo "PASS: BLS request-body migration rehearsal"

# All registered pure procedural artifacts use the same isolated exact-byte rehearsal.
python3 -m scripts.run_pure_plpgsql --container "$name"

# Registered append-only publication candidates: exact ledger bytes and offline dependency fixtures.
python3 -m scripts.run_bounded_append --container "$name"

# Shared Bronze capture qualification; no network, real source or deployment admission.
docker exec "$name" createdb -U postgres bronze_evidence
for file in tests/fixtures/bronze_evidence_candidate.sql tests/fixtures/bronze_evidence_tests.sql; do
    docker exec -i "$name" psql -X -v ON_ERROR_STOP=1 -U postgres -d bronze_evidence < "$file"
done
echo "PASS: shared Bronze evidence, source scope, content digest, replay, rollback and ACL"

# Registered Bronze DDL: exact ledger bytes, isolated database and ACL tests.
python3 -m scripts.run_bronze_schema --container "$name"
python3 -m scripts.run_shared_bronze_release --container "$name"
python3 -m scripts.run_bls_history_replay --container "$name"
python3 -m scripts.run_bls_silver --container "$name"
python3 -m scripts.run_bls_gold --container "$name"
python3 -m scripts.run_bls_current_candidate --container "$name"

# Treasury durable control completion: exact merged parser and shared capture schema, no network.
docker exec "$name" createdb -U postgres treasury_control
docker exec "$name" psql -X -v ON_ERROR_STOP=1 -U postgres -d treasury_control \
    -c 'CREATE SCHEMA investment_os_internal;'
for file in \
    business-radar/bronze/treasury/parse_snapshot_v1.sql \
    business-radar/bronze/shared/capture_schema_v1.sql \
    business-radar/bronze/shared/capture_schema_v2.sql \
    tests/fixtures/treasury_control_response_mock.sql \
    tests/fixtures/bronze_control_attempt_candidate.sql \
    tests/fixtures/treasury_control_finalize_candidate.sql \
    tests/fixtures/treasury_control_finalize_tests.sql; do
    docker exec -i "$name" psql -X -v ON_ERROR_STOP=1 -U postgres -d treasury_control < "$file"
done
echo "PASS: Treasury durable response finalization, replay and bounded daily attempt"

# Scoped claim bridge: execute exact reviewed platform artifact in existing isolated database.
docker exec -i "$name" psql -X -v ON_ERROR_STOP=1 --single-transaction -U postgres -d bronze_schema_admission \
    < infrastructure/security/treasury_claim_bridge_v1.sql
docker exec -i "$name" psql -X -v ON_ERROR_STOP=1 --single-transaction -U postgres -d bronze_schema_admission \
    < tests/fixtures/treasury_claim_bridge_parity.sql
echo "PASS: scoped server role claim bridge, negative authorization, replay and ACL"

# Rehearse the exact disabled-core package, including transactional rollback.
python3 -m scripts.run_treasury_core_candidate

# Final destructive-to-fixture-only migration; real production database name guard retained.
python3 -m scripts.run_bronze_scope_v5_release --container "$name"

# NBP daily candidate: isolated Bronze/Silver and shared lifecycle rehearsals.
python3 -m scripts.run_nbp_daily_publish --container "$name"
python3 -m scripts.run_nbp_pair_lifecycle --container "$name"

# Exact ETFIQ deadline successor profile and registered closure qualification.
bash tests/fixtures/run_p02_deadline_admission.sh "$name"
