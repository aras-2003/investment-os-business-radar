#!/usr/bin/env bash
# Exact deployed v20 single-file baseline; no worker execution or deployment.
set -euo pipefail
umask 077
[[ $# == 1 ]] || { echo 'Usage: bash scripts/p01_check_eodhd_deno.sh PRIVATE_BUNDLE_DIRECTORY' >&2; exit 2; }
command -v deno >/dev/null || { echo 'BLOCKED: Deno unavailable' >&2; exit 2; }
command -v node >/dev/null
: "${BR_EODHD_DENO_VERSION:?reviewed exact Deno version required}"
root=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd -P)
bundle=$(cd "$1" && pwd -P)
[[ "$bundle" != "$root" && "$bundle" != "$root/"* && "$root" != "$bundle/"* ]]
[[ -f "$bundle/index.ts" && ! -L "$bundle/index.ts" ]]
[[ -z $(find "$bundle" -mindepth 1 -maxdepth 1 ! -name index.ts -print -quit) ]]
version=$(deno --version | awk 'NR==1 {print $2}')
[[ "$version" == "$BR_EODHD_DENO_VERSION" ]]
git -C "$root" diff --quiet HEAD -- scripts/p01_check_eodhd_deno.sh \
  scripts/p01_apply_eodhd_worker_patch.mjs architecture/P01-EODHD-WORKER-PATCH-DRAFT.json \
  business-radar/bronze/market-data/eodhd/capture_response_v1.mjs
tmp=$(mktemp -d)
tmp=$(cd "$tmp" && pwd -P)
trap 'rm -rf "$tmp"' EXIT
[[ "$tmp" != "$root" && "$tmp" != "$root/"* && "$tmp" != "$bundle" && "$tmp" != "$bundle/"* ]]
mkdir "$tmp/baseline"
cp "$bundle/index.ts" "$tmp/baseline/index.ts"
# Digest-bound patch applicator verifies the exact input, helper and output bytes.
node "$root/scripts/p01_apply_eodhd_worker_patch.mjs" "$tmp/baseline/index.ts" "$tmp/candidate"
# The observed v20 baseline has no imports; the candidate imports only the
# digest-bound local helper. Do not invent a lockfile or permit remote resolution.
export DENO_NO_UPDATE_CHECK=1
check() {
  local dir=$1
  (cd "$dir" && deno check --all --no-config --no-lock --no-npm --no-remote --cached-only index.ts)
}
check "$tmp/baseline"
echo 'PASS: baseline Deno type check'
check "$tmp/candidate"
echo 'PASS: candidate Deno type check'
sha() {
  node -e 'const fs=require("node:fs"),c=require("node:crypto");
    console.log(c.createHash("sha256").update(fs.readFileSync(process.argv[1])).digest("hex"))' "$1"
}
printf 'PASS: offline worker type check; deno=%s git=%s candidate_sha256=%s\n' \
  "$version" "$(git -C "$root" rev-parse HEAD)" "$(sha "$tmp/candidate/index.ts")"
