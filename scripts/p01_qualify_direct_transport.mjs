// Synthetic only. Run the exact derived private worker with a gateway/provider mock.
import assert from "node:assert/strict";
import { readFileSync, writeFileSync, mkdtempSync, rmSync, realpathSync } from "node:fs";
import { tmpdir } from "node:os";
import { resolve, dirname } from "node:path";
import { fileURLToPath } from "node:url";
import { spawnSync } from "node:child_process";
import { overlay, sha, HELPER } from "./p01_direct_transport_candidate.mjs";

const root=resolve(dirname(fileURLToPath(import.meta.url)),"..");
const fixture=readFileSync(resolve(root,"tests/fixtures/p01_eodhd_modern_caller_runtime.mjs"),"utf8");
assert.equal(sha(fixture),"9a8788ecc9527ba8c6e0d7716b6b90bd2fc5f0efdaba837ba1496f1e5397c94b");
const cases=readFileSync(resolve(root,"tests/fixtures/p01_direct_transport_cases.mjs"),"utf8");
let prefix=fixture.slice(0,fixture.indexOf("async function invoke("));
assert.ok(prefix.endsWith("\n\n"));
prefix=prefix.replace('EODHD_API_KEY: providerKey })[name]', 'EODHD_API_KEY: providerKey, SUPABASE_SECRET_KEYS: JSON.stringify({default:modernKey}) })[name]');
prefix=prefix.replace('    if (!acceptedLegacy && !acceptedModern)', '    if (!acceptedModern || acceptedLegacy)');
prefix=prefix.replace('    return Response.json(fixtureClaim(f));',
  '    if (f.mode==="claim_error") return Response.json({}, {status:503});\n    return Response.json(fixtureClaim(f));');
const marker='  if (url.origin !== "https://eodhd.com"';
assert.ok(prefix.includes(marker));
prefix=prefix.replace(marker,`  if(url.origin===fixtureOrigin && url.pathname==="/rest/v1/rpc/br_worker_submit_eodhd_receipt_v1" && method==="POST"){
    f.calls.push("submit");
    const headers=new Headers(init.headers);
    check(headers.get("apikey")===modernKey && headers.get("authorization")===null,"SUBMIT_AUTH");
    const args=JSON.parse(init.body), r=args.p_receipt;
    check(args.p_execution_id===execution && args.p_token===token && r.execution_id===execution,"SUBMIT_BINDING");
    check(r.contract==="BR_EODHD_CLAIMED_RECEIPT_V1" && r.symbol===f.symbol,"SUBMIT_CONTRACT");
    check(atob(r.body_base64)===f.body && r.body_sha256===await sha256(new TextEncoder().encode(f.body)),"SUBMIT_BYTES");
    check(r.provider_requests===2 && Object.keys(r.selected).length===2,"SUBMIT_PAIR");
    if(f.mode==="submit_error")return Response.json({body_base64:r.body_base64},{status:503});
    if(f.mode==="submit_wrong_id")return Response.json({status:"SUCCEEDED",execution_id:"WRONG"});
    if(f.mode==="submit_failed")return Response.json({status:"FAILED",reason:"PRIVATE"});
    return Response.json({status:"SUCCEEDED",execution_id:execution,result_ref:"PRIVATE",body_base64:r.body_base64});
  }
`+marker);
const base=realpathSync(process.argv[2]);
const candidate=overlay(readFileSync(resolve(base,"index.ts"),"utf8"));
const helper=readFileSync(resolve(base,"capture_response_v1.mjs"));
assert.equal(sha(helper),HELPER);
const tmp=mkdtempSync(resolve(tmpdir(),"p01-direct-"));
try {
  writeFileSync(resolve(tmp,"index.ts"),'import {Deno,fetch} from "./fixture.mjs";\n'+candidate);
  writeFileSync(resolve(tmp,"capture_response_v1.mjs"),helper);
  writeFileSync(resolve(tmp,"fixture.mjs"),prefix+cases);
  writeFileSync(resolve(tmp,"run.mjs"),'globalThis.Deno={serve(fn){globalThis.entry=fn;}}; await import("./index.ts"); await globalThis.entry();');
  const r=spawnSync(process.execPath,["--experimental-strip-types",resolve(tmp,"run.mjs")],
    {encoding:"utf8",timeout:30000,env:{}});
  if(r.status!==0) throw new Error(r.stderr.slice(-1000));
  const result=JSON.parse(r.stdout);
  assert.equal(result.status,"PASS");
  console.log(JSON.stringify({...result,candidate_sha256:sha(candidate)}));
}finally{rmSync(tmp,{recursive:true,force:true});}
