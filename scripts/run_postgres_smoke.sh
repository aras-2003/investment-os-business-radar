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
