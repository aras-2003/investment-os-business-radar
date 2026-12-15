// Offline only. Never deploy or place the private worker source in the public repo.
import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { mkdirSync, readFileSync, realpathSync, rmSync, writeFileSync } from "node:fs";
import { dirname, isAbsolute, relative, resolve, sep } from "node:path";
import { fileURLToPath } from "node:url";

const sha = (bytes) => createHash("sha256").update(bytes).digest("hex");

function applyExactPatch(source, helper, manifest) {
  assert.equal(sha(source), manifest.baseline_source_sha256, "BASELINE_SHA_MISMATCH");
  assert.equal(sha(helper), manifest.helper_sha256, "HELPER_SHA_MISMATCH");
  let candidate = source;
  for (const { before, after } of manifest.replacements) {
    assert.ok(before.length > 0 && candidate.split(before).length === 2, "ANCHOR_NOT_UNIQUE");
    candidate = candidate.replace(before, () => after);
  }
  candidate = manifest.prepend + candidate;
  assert.equal(sha(candidate), manifest.candidate_source_sha256, "CANDIDATE_SHA_MISMATCH");
  return candidate;
}

function selfTest() {
  const source = "old\n";
  const helper = "helper\n";
  const manifest = {
    baseline_source_sha256: sha(source), helper_sha256: sha(helper),
    candidate_source_sha256: sha("header\nnew\n"), prepend: "header\n",
    replacements: [{ before: "old", after: "new" }],
  };
  assert.equal(applyExactPatch(source, helper, manifest), "header\nnew\n");
  assert.throws(() => applyExactPatch("changed", helper, manifest), /BASELINE_SHA_MISMATCH/);
  assert.throws(() => applyExactPatch(source, "changed", manifest), /HELPER_SHA_MISMATCH/);
  assert.throws(() => applyExactPatch(source, helper, {
    ...manifest, replacements: [{ before: "absent", after: "new" }],
  }), /ANCHOR_NOT_UNIQUE/);
  assert.throws(() => applyExactPatch(source + source, helper, {
    ...manifest, baseline_source_sha256: sha(source + source),
  }), /ANCHOR_NOT_UNIQUE/);
  assert.throws(() => applyExactPatch(source, helper, {
    ...manifest, candidate_source_sha256: sha("wrong"),
  }), /CANDIDATE_SHA_MISMATCH/);
  console.log("PASS: 6 exact patch checks");
}

if (process.argv[2] === "--self-test") {
  selfTest();
} else {
  assert.equal(process.argv.length, 4, "Usage: node script.mjs PRIVATE_INDEX_TS NEW_OUTPUT_DIRECTORY");
  const root = realpathSync(resolve(dirname(fileURLToPath(import.meta.url)), ".."));
  const manifest = JSON.parse(readFileSync(resolve(root, "architecture/P01-EODHD-WORKER-PATCH-DRAFT.json"), "utf8"));
  const source = readFileSync(process.argv[2], "utf8");
  const helper = readFileSync(resolve(root, manifest.helper_path), "utf8");
  const candidate = applyExactPatch(source, helper, manifest);
  const requested = resolve(process.argv[3]);
  const out = resolve(realpathSync(dirname(requested)), relative(dirname(requested), requested));
  const rel = relative(root, out);
  assert.ok(isAbsolute(rel) || rel.startsWith(`..${sep}`), "OUTPUT_MUST_BE_OUTSIDE_REPO");
  mkdirSync(out, { mode: 0o700 });
  try {
    writeFileSync(resolve(out, "index.ts"), candidate, { flag: "wx", mode: 0o600 });
    writeFileSync(resolve(out, "capture_response_v1.mjs"), helper, { flag: "wx", mode: 0o600 });
  } catch (error) {
    rmSync(out, { recursive: true, force: true });
    throw error;
  }
  console.log("PASS: exact offline candidate generated; not routed or deployed");
}
