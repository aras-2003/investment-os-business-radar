// Offline only: the private candidate is never copied into the public repo.
import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { spawnSync } from "node:child_process";
import {
  mkdirSync, mkdtempSync, readFileSync, realpathSync, rmSync, writeFileSync,
} from "node:fs";
import { tmpdir } from "node:os";
import { dirname, isAbsolute, relative, resolve, sep } from "node:path";
import { fileURLToPath } from "node:url";

const root = realpathSync(resolve(dirname(fileURLToPath(import.meta.url)), ".."));
const manifest = JSON.parse(readFileSync(resolve(root, "architecture/P01-EODHD-CLAIM-AUTH-OVERLAY.json"), "utf8"));
const sha = value => createHash("sha256").update(value).digest("hex");
const outside = path => {
  const rel = relative(root, path);
  return isAbsolute(rel) || rel.startsWith(".." + sep);
};

export function applyOverlay(source, contract) {
  assert.equal(sha(source), contract.base_candidate_sha256, "BASE_SHA_MISMATCH");
  for (const { before, after } of contract.replacements) {
    assert.ok(before.length && source.split(before).length === 2, "ANCHOR_NOT_UNIQUE");
    source = source.replace(before, () => after);
  }
  assert.equal(sha(source), contract.candidate_sha256, "CANDIDATE_SHA_MISMATCH");
  return source;
}

function qualify(input, output) {
  const base = realpathSync(input);
  const out = resolve(realpathSync(dirname(resolve(output))), relative(dirname(resolve(output)), resolve(output)));
  assert.ok(outside(base) && outside(out), "PRIVATE_PATH_REQUIRED");
  const helper = readFileSync(resolve(base, "capture_response_v1.mjs"));
  const fixture = readFileSync(resolve(root, "tests/fixtures/p01_eodhd_caller_auth_runtime.mjs"));
  assert.equal(sha(helper), manifest.helper_sha256, "HELPER_SHA_MISMATCH");
  assert.equal(sha(fixture), manifest.fixture_sha256, "FIXTURE_SHA_MISMATCH");
  const candidate = applyOverlay(readFileSync(resolve(base, "index.ts"), "utf8"), manifest);
  const temp = mkdtempSync(resolve(tmpdir(), "p01-auth-"));
  try {
    writeFileSync(resolve(temp, "index.ts"), 'import { Deno, fetch } from "./fixture.mjs";\n' + candidate);
    writeFileSync(resolve(temp, "capture_response_v1.mjs"), helper);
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
    assert.equal(report.positives.length, 9);
    assert.equal(report.negatives.length, 14);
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
}

if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  assert.equal(process.argv.length, 4, "Usage: node script.mjs PRIVATE_CANDIDATE_DIR NEW_PRIVATE_OUTPUT");
  qualify(process.argv[2], process.argv[3]);
}
