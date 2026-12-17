// Offline only: reconstruct exact private candidate and exercise fixture-only fetch.
import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { spawnSync } from "node:child_process";
import {
  mkdirSync, mkdtempSync, readFileSync, realpathSync, rmSync, writeFileSync,
} from "node:fs";
import { tmpdir } from "node:os";
import { dirname, isAbsolute, relative, resolve, sep } from "node:path";
import { fileURLToPath } from "node:url";
import { applyOverlay } from "./p01_qualify_claim_auth.mjs";

const root = realpathSync(resolve(dirname(fileURLToPath(import.meta.url)), ".."));
const manifest = JSON.parse(readFileSync(resolve(root, "architecture/P01-EODHD-MODERN-CALLER-OVERLAY.json"), "utf8"));
const sha = bytes => createHash("sha256").update(bytes).digest("hex");
const outside = path => {
  const rel = relative(root, path);
  return isAbsolute(rel) || rel.startsWith(".." + sep);
};
assert.equal(process.argv.length, 5, "Usage: node script.mjs PRIVATE_TYPED_CANDIDATE NEW_OUTPUT DENO_BINARY");
assert.equal(process.versions.node, manifest.node_version, "NODE_VERSION_MISMATCH");
const base = realpathSync(process.argv[2]);
const requested = resolve(process.argv[3]);
const out = resolve(realpathSync(dirname(requested)), relative(dirname(requested), requested));
const deno = realpathSync(process.argv[4]);
assert.ok(outside(base) && outside(out), "PRIVATE_PATH_REQUIRED");
const ver = spawnSync(deno, ["--version"], { encoding: "utf8" });
assert.equal(ver.status, 0, "DENO_UNAVAILABLE");
assert.equal(ver.stdout.split(/\s+/)[1], manifest.deno_version, "DENO_VERSION_MISMATCH");
const helper = readFileSync(resolve(base, "capture_response_v1.mjs"));
const fixture = readFileSync(resolve(root, "tests/fixtures/p01_eodhd_modern_caller_runtime.mjs"));
assert.equal(sha(helper), manifest.helper_sha256, "HELPER_SHA_MISMATCH");
assert.equal(sha(fixture), manifest.fixture_sha256, "FIXTURE_SHA_MISMATCH");
const candidate = applyOverlay(readFileSync(resolve(base, "index.ts"), "utf8"), manifest);
const temp = mkdtempSync(resolve(tmpdir(), "p01-modern-"));
try {
  writeFileSync(resolve(temp, "index.ts"), candidate);
  writeFileSync(resolve(temp, "capture_response_v1.mjs"), helper);
  const check = spawnSync(deno, [
    "check", "--no-config", "--no-lock", "--no-npm", "--no-remote", "--cached-only", "index.ts",
  ], { cwd: temp, env: { ...process.env, DENO_NO_UPDATE_CHECK: "1" }, timeout: 60000 });
  assert.equal(check.status, 0, "DENO_STRICT_CHECK_FAILED");
  writeFileSync(resolve(temp, "index.ts"), 'import { Deno, fetch } from "./fixture.mjs";\n' + candidate);
  writeFileSync(resolve(temp, "fixture.mjs"), fixture);
  const runner = [
    "let entry; globalThis.Deno={serve(fn){entry=fn;}};",
    'await import("./index.ts");',
    'const response=await entry(new Request("https://example.invalid",{method:"POST",body:JSON.stringify({operation:"p01_fixture_suite"})}));',
    "const result=await response.json();",
    "console.log(JSON.stringify(result));",
    'if(response.status!==200||result.status!=="PASS")process.exitCode=1;',
  ].join("\n");
  writeFileSync(resolve(temp, "run.mjs"), runner);
  const result = spawnSync(process.execPath, ["--experimental-strip-types", resolve(temp, "run.mjs")], {
    encoding: "utf8", timeout: 30000, env: {},
  });
  assert.equal(result.status, 0, "SYNTHETIC_QUALIFICATION_FAILED");
  const report = JSON.parse(result.stdout);
  assert.equal(report.positives.length, 17);
  assert.equal(report.negatives.length, 23);
  assert.equal(report.legacy.length, 4);
  assert.equal(report.live_provider_requests, 0);
  assert.equal(report.live_database_requests, 0);
  mkdirSync(out, { mode: 0o700 });
  try {
    writeFileSync(resolve(out, "index.ts"), candidate, { flag: "wx", mode: 0o600 });
    writeFileSync(resolve(out, "capture_response_v1.mjs"), helper, { flag: "wx", mode: 0o600 });
  } catch (error) {
    rmSync(out, { recursive: true, force: true });
    throw error;
  }
  console.log(JSON.stringify(report));
} finally {
  rmSync(temp, { recursive: true, force: true });
}
