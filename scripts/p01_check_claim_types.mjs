// Offline type-only qualification. Never deploy or export the private source.
import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { spawnSync } from "node:child_process";
import {
  mkdirSync, mkdtempSync, readFileSync, realpathSync, rmSync, writeFileSync,
} from "node:fs";
import { stripTypeScriptTypes } from "node:module";
import { tmpdir } from "node:os";
import { dirname, isAbsolute, relative, resolve, sep } from "node:path";
import { fileURLToPath } from "node:url";
import { applyOverlay } from "./p01_qualify_claim_auth.mjs";

const root = realpathSync(resolve(dirname(fileURLToPath(import.meta.url)), ".."));
const manifest = JSON.parse(readFileSync(resolve(root, "architecture/P01-EODHD-TYPING-OVERLAY.json"), "utf8"));
const sha = bytes => createHash("sha256").update(bytes).digest("hex");
const outside = path => {
  const rel = relative(root, path);
  return isAbsolute(rel) || rel.startsWith(".." + sep);
};

assert.equal(process.argv.length, 5, "Usage: node script.mjs PRIVATE_AUTH_CANDIDATE NEW_OUTPUT DENO_BINARY");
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
assert.equal(sha(helper), manifest.helper_sha256, "HELPER_SHA_MISMATCH");
const source = readFileSync(resolve(base, "index.ts"), "utf8");
const typed = applyOverlay(source, manifest);
const erase = code => stripTypeScriptTypes(code, { mode: "transform" });
assert.equal(sha(erase(typed)), sha(erase(source)), "RUNTIME_JAVASCRIPT_CHANGED");
const temp = mkdtempSync(resolve(tmpdir(), "p01-types-"));
try {
  writeFileSync(resolve(temp, "index.ts"), typed);
  writeFileSync(resolve(temp, "capture_response_v1.mjs"), helper);
  const check = spawnSync(deno, [
    "check", "--no-config", "--no-lock", "--no-npm", "--no-remote", "--cached-only", "index.ts",
  ], { cwd: temp, env: { ...process.env, DENO_NO_UPDATE_CHECK: "1" }, timeout: 60000 });
  assert.equal(check.status, 0, "DENO_STRICT_CHECK_FAILED");
  mkdirSync(out, { mode: 0o700 });
  try {
    writeFileSync(resolve(out, "index.ts"), typed, { flag: "wx", mode: 0o600 });
    writeFileSync(resolve(out, "capture_response_v1.mjs"), helper, { flag: "wx", mode: 0o600 });
  } catch (error) {
    rmSync(out, { recursive: true, force: true });
    throw error;
  }
  console.log("PASS: strict local Deno, identical transformed JavaScript, verified private output");
} finally {
  rmSync(temp, { recursive: true, force: true });
}
