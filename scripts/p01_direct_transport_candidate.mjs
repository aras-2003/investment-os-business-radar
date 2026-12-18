// Offline-only overlay for the exact installed claim-only worker.
// The wake ticket is a one-use execution binding, not a privileged credential.
import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { readFileSync, writeFileSync, mkdirSync, realpathSync } from "node:fs";
import { resolve, dirname, relative, isAbsolute, sep } from "node:path";
import { fileURLToPath } from "node:url";

const root = realpathSync(resolve(dirname(fileURLToPath(import.meta.url)), ".."));
export const BASE = "a6ae95d4f081775006da3e6329feb5f3e255c1ad629df731c7e6dd305c853a6d";
export const HELPER = "9d0382c6f2354a0182401b440d6a7835f80b9ddf15c23c86e59ca2b3902e9369";
export const sha = bytes => createHash("sha256").update(bytes).digest("hex");
function once(source, old, next) {
  assert.ok(source.includes(old) && source.indexOf(old) === source.lastIndexOf(old), "MARKER_DRIFT");
  return source.replace(old, next);
}

export function overlay(source) {
  assert.equal(sha(source), BASE, "BASE_DRIFT");
  const a = source.indexOf("// Claimed capture delegates authentication");
  const b = source.indexOf("// Limit untrusted pre-authentication input");
  assert.ok(a >= 0 && b > a);
  // Remove caller credential forwarding entirely. The existing dbRpc uses only
  // worker environment credentials and never accepts a caller-selected URL.
  source = source.slice(0, a) + source.slice(b);
  source = once(source, 'body.operation==="claimed_capture"', 'body.operation==="wake_claimed_capture"');
  source = once(source,
    '  const caller=claimedCredential(req);\n  if(!caller)return rejected("SERVICE_AUTH_REQUIRED",403);\n', '');
  source = once(source,
    '  const claim=await claimAsCaller(caller,body.execution_id,body.claim_token);',
    '  const claim=await dbRpc("br_worker_claim_eodhd_v1",{p_execution_id:body.execution_id,p_token:body.claim_token});');
  source = once(source,
    '  return await probe({operation:"probe",ticker:claim.ticker},plan,claim);',
    `  // No raw provider data or receipt may leave this HTTP response.
  try {
   const result=await probe({operation:"probe",ticker:claim.ticker},plan,claim);
   if(!result.ok)return reply({status:"CAPTURE_REJECTED"},409);
   const receipt=await result.json();
   if(receipt?.contract!=="BR_EODHD_CLAIMED_RECEIPT_V1"||receipt.execution_id!==body.execution_id)
    return reply({status:"CAPTURE_REJECTED"},409);
   const saved=await dbRpc("br_worker_submit_eodhd_receipt_v1",
    {p_execution_id:body.execution_id,p_token:body.claim_token,p_receipt:receipt},20000);
   if(saved?.status!=="SUCCEEDED"||saved.execution_id!==body.execution_id)
    return reply({status:"RECEIPT_UNCONFIRMED"},503);
   return reply({status:"SUCCEEDED"});
  }catch{return reply({status:"RECEIPT_UNCONFIRMED"},503);}`);
  // The trusted environment URL must be HTTPS, without userinfo.
  source = once(source,
    '  const r=await fetch(new URL("/rest/v1/rpc/"+rpc,base),',
    '  const url=new URL("/rest/v1/rpc/"+rpc,base);\n  if(url.protocol!=="https:"||url.username||url.password)return null;\n  const r=await fetch(url,');
  assert.ok(!source.includes("claimAsCaller") && !source.includes("claimedCredential"));
  return source;
}

function outside(path) {
  const rel=relative(root,path);
  return isAbsolute(rel)||rel.startsWith(".."+sep);
}
if(process.argv[1] && resolve(process.argv[1])===fileURLToPath(import.meta.url)){
  assert.equal(process.argv.length,4,"Usage: script PRIVATE_EXACT_CANDIDATE PRIVATE_NEW_OUTPUT");
  const base=realpathSync(process.argv[2]);
  const out=resolve(realpathSync(dirname(process.argv[3])),relative(dirname(process.argv[3]),process.argv[3]));
  assert.ok(outside(base)&&outside(out),"PRIVATE_PATH_REQUIRED");
  const candidate=overlay(readFileSync(resolve(base,"index.ts"),"utf8"));
  const helper=readFileSync(resolve(base,"capture_response_v1.mjs"));
  assert.equal(sha(helper),HELPER);
  mkdirSync(out,{mode:0o700});
  writeFileSync(resolve(out,"index.ts"),candidate,{flag:"wx",mode:0o600});
  writeFileSync(resolve(out,"capture_response_v1.mjs"),helper,{flag:"wx",mode:0o600});
  console.log(JSON.stringify({candidate_sha256:sha(candidate),helper_sha256:sha(helper),deployment_allowed:false}));
}
