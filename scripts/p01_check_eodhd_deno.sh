#!/usr/bin/env bash
# Private offline Deno check. No worker execution, source calls or deployment.
set -euo pipefail
umask 077
[[ $# == 1 ]] || { echo 'Usage: bash scripts/p01_check_eodhd_deno.sh PRIVATE_BUNDLE_DIRECTORY' >&2; exit 2; }
command -v deno >/dev/null || { echo 'BLOCKED: Deno unavailable' >&2; exit 2; }
command -v node >/dev/null
: "${BR_EODHD_DENO_VERSION:?reviewed exact Deno version required}"
: "${BR_EODHD_CONFIG_SHA256:?reviewed private deno.json SHA-256 required}"
: "${BR_EODHD_LOCK_SHA256:?reviewed private deno.lock SHA-256 required}"
root=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd -P)
bundle=$(cd "$1" && pwd -P)
[[ "$bundle" != "$root" && "$bundle" != "$root/"* && "$root" != "$bundle/"* ]]
[[ -f "$bundle/index.ts" && -f "$bundle/deno.json" && -f "$bundle/deno.lock" ]]
[[ -z $(find "$bundle" -type l -print -quit) ]]
[[ ! -e "$bundle/.git" && ! -e "$bundle/node_modules" ]]
version=$(deno --version | awk 'NR==1 {print $2}')
[[ "$version" == "$BR_EODHD_DENO_VERSION" ]]
sha() {
  node -e 'const fs=require("node:fs"),c=require("node:crypto");
    console.log(c.createHash("sha256").update(fs.readFileSync(process.argv[1])).digest("hex"))' "$1"
}
[[ $(sha "$bundle/deno.json") == "$BR_EODHD_CONFIG_SHA256" ]]
[[ $(sha "$bundle/deno.lock") == "$BR_EODHD_LOCK_SHA256" ]]
git -C "$root" diff --quiet HEAD -- scripts/p01_check_eodhd_deno.sh \
  scripts/p01_apply_eodhd_worker_patch.mjs architecture/P01-EODHD-WORKER-PATCH-DRAFT.json \
  business-radar/bronze/market-data/eodhd/capture_response_v1.mjs
tmp=$(mktemp -d)
tmp=$(cd "$tmp" && pwd -P)
trap 'rm -rf "$tmp"' EXIT
[[ "$tmp" != "$root" && "$tmp" != "$root/"* && "$tmp" != "$bundle" && "$tmp" != "$bundle/"* ]]
mkdir "$tmp/baseline" "$tmp/candidate"
cp -R "$bundle/." "$tmp/baseline/"
cp -R "$bundle/." "$tmp/candidate/"
# The patch applicator verifies the source, helper and candidate hashes.
node "$root/scripts/p01_apply_eodhd_worker_patch.mjs" "$tmp/baseline/index.ts" "$tmp/patch"
cp "$tmp/patch/index.ts" "$tmp/candidate/index.ts"
cp "$tmp/patch/capture_response_v1.mjs" "$tmp/candidate/capture_response_v1.mjs"
export DENO_NO_UPDATE_CHECK=1
check() {
  local dir=$1
  (cd "$dir" && deno check --cached-only --frozen-lockfile --config deno.json --lock deno.lock index.ts)
}
check "$tmp/baseline"
echo 'PASS: baseline Deno type check'
check "$tmp/candidate"
echo 'PASS: candidate Deno type check'
[[ $(sha "$tmp/baseline/deno.lock") == "$BR_EODHD_LOCK_SHA256" ]]
[[ $(sha "$tmp/candidate/deno.lock") == "$BR_EODHD_LOCK_SHA256" ]]
printf 'PASS: offline worker type check; deno=%s git=%s candidate_sha256=%s\n' \
  "$version" "$(git -C "$root" rev-parse HEAD)" "$(sha "$tmp/candidate/index.ts")"
