// Offline qualification of the digest-bound, claim-only P01 worker. No live I/O.
import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { spawnSync } from "node:child_process";
import { mkdirSync, mkdtempSync, readFileSync, realpathSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, isAbsolute, relative, resolve, sep } from "node:path";
import { fileURLToPath } from "node:url";

const root = realpathSync(resolve(dirname(fileURLToPath(import.meta.url)), ".."));
const sha = bytes => createHash("sha256").update(bytes).digest("hex");
const outside = path => {
  const rel = relative(root, path);
  return isAbsolute(rel) || rel.startsWith(".." + sep);
};
const unique = (source, marker) => {
  const at = source.indexOf(marker);
  assert.ok(at >= 0 && source.indexOf(marker, at + marker.length) < 0, "MARKER_DRIFT");
  return at;
};

export function restrictDispatch(source) {
  assert.equal(sha(source), "30640efa8c3481b8ce216e903a992affc7b4cbb81b7761e6480357b0a281d7da");
  const start = " if(!claimed&&!await authorized(req))return reply({error:\"AUTH_REQUIRED\"},403);";
  const claimed = "  const rejected=(reason:string,status=409)=>reply(";
  const end = '  return await probe({operation:"probe",ticker:claim.ticker},plan,claim);';
  const after = "\n});\ntype ReferenceSampleRow";
  const a = unique(source, start);
  const b = unique(source, claimed);
  const c = unique(source, end) + end.length;
  const d = unique(source, after);
  assert.ok(a < b && b < c && c < d);
  return source.slice(0, a)
    + ' if(!claimed)return reply({status:"INGESTION_BLOCKED",reason:"CLAIM_ONLY",provider_requests:0},403);\n'
    + source.slice(b, c) + source.slice(d);
}

function fixtureSource() {
  let fixture = readFileSync(resolve(root, "tests/fixtures/p01_eodhd_modern_caller_runtime.mjs"), "utf8");
  assert.equal(sha(fixture), "9a8788ecc9527ba8c6e0d7716b6b90bd2fc5f0efdaba837ba1496f1e5397c94b");
  fixture = fixture.replace('{"operation":"health"}\', 200]', '{"operation":"health"}\', 403]')
    .replace('"x".repeat(1025), 400]', '"x".repeat(1025), 403]');
  const extra = ["probe", "ingest", "scope_cycle", "scope_status", "quota_status",
    "ingestion_status", "bkng_split_control", "us_reference_probe", "batch_probe"];
  const marker = '    ["legacy_service_health",';
  const at = unique(fixture, marker);
  fixture = fixture.slice(0, at)
    + extra.map(op => '    ["isolated_' + op + '", "Bearer " + service, '
      + JSON.stringify(JSON.stringify({ operation: op, ticker: "IUIT" })) + ', 403],\n').join("")
    + fixture.slice(at);
  return fixture;
}

function qualify(base, out, deno) {
  const candidate = restrictDispatch(readFileSync(resolve(base, "index.ts"), "utf8"));
  assert.equal(sha(candidate), "a6ae95d4f081775006da3e6329feb5f3e255c1ad629df731c7e6dd305c853a6d");
  const helper = readFileSync(resolve(base, "capture_response_v1.mjs"));
  assert.equal(sha(helper), "9d0382c6f2354a0182401b440d6a7835f80b9ddf15c23c86e59ca2b3902e9369");
  const temp = mkdtempSync(resolve(tmpdir(), "p01-claim-only-"));
  try {
    writeFileSync(resolve(temp, "index.ts"), candidate);
    writeFileSync(resolve(temp, "capture_response_v1.mjs"), helper);
    const check = spawnSync(deno, ["check", "--no-config", "--no-lock", "--no-npm",
      "--no-remote", "--cached-only", "index.ts"], { cwd: temp, timeout: 60000,
      env: { ...process.env, DENO_NO_UPDATE_CHECK: "1" } });
    assert.equal(check.status, 0, "DENO_STRICT_CHECK_FAILED");
    writeFileSync(resolve(temp, "index.ts"), 'import { Deno, fetch } from "./fixture.mjs";\n' + candidate);
    writeFileSync(resolve(temp, "fixture.mjs"), fixtureSource());
    writeFileSync(resolve(temp, "run.mjs"), [
      "let entry; globalThis.Deno={serve(fn){entry=fn;}};",
      'await import("./index.ts");',
      'const response=await entry(new Request("https://example.invalid",{method:"POST",body:JSON.stringify({operation:"p01_fixture_suite"})}));',
      "const result=await response.json();",
      "console.log(JSON.stringify(result));",
      'if(response.status!==200||result.status!=="PASS")process.exitCode=1;'
    ].join("\n"));
    const result = spawnSync(process.execPath, ["--experimental-strip-types", resolve(temp, "run.mjs")],
      { encoding: "utf8", timeout: 30000, env: {} });
    assert.equal(result.status, 0, "SYNTHETIC_QUALIFICATION_FAILED");
    const report = JSON.parse(result.stdout);
    assert.equal(report.positives.length, 17);
    assert.equal(report.negatives.length, 23);
    assert.equal(report.legacy.length, 13);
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
    console.log(JSON.stringify({ candidate_sha256: sha(candidate), helper_sha256: sha(helper),
      positives: report.positives.length, negatives: report.negatives.length,
      legacy_denials: report.legacy.length, live_provider_requests: 0, live_database_requests: 0 }));
  } finally {
    rmSync(temp, { recursive: true, force: true });
  }
}

if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  assert.equal(process.argv.length, 5, "Usage: script PRIVATE_MODERN_CANDIDATE NEW_OUTPUT DENO_BINARY");
  assert.equal(process.versions.node, "24.24.0");
  const base = realpathSync(process.argv[2]);
  const out = resolve(realpathSync(dirname(process.argv[3])), relative(dirname(process.argv[3]), process.argv[3]));
  const deno = realpathSync(process.argv[4]);
  assert.ok(outside(base) && outside(out), "PRIVATE_PATH_REQUIRED");
  assert.equal(spawnSync(deno, ["--version"], { encoding: "utf8" }).stdout.split(/\s+/)[1], "2.9.9");
  qualify(base, out, deno);
}
