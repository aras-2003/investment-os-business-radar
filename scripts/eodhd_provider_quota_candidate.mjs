import {createHash} from "node:crypto";
import {readFileSync, writeFileSync} from "node:fs";
import {pathToFileURL} from "node:url";

const sha = (s) => createHash("sha256").update(s).digest("hex");
export const baselineSha = "e4d8e8511b03b60e2bcc03c99490ae00bad0f9c6a9ed8268ddbdbc54d91f6dbf";
export const helperSha = "9d0382c6f2354a0182401b440d6a7835f80b9ddf15c23c86e59ca2b3902e9369";
const guard = readFileSync(new URL("./eodhd_provider_quota_guard.ts", import.meta.url), "utf8");
const once = (source, anchor, replacement) => {
  if (source.split(anchor).length !== 2) throw new Error("Non-unique quota overlay anchor");
  return source.replace(anchor, replacement);
};
export function buildQuotaCandidate(index, helper) {
  if (sha(index) !== baselineSha || sha(helper) !== helperSha) {
    throw new Error("Unqualified direct worker baseline");
  }
  let out = once(index, "type P01Claim = Record<string, unknown>;",
    guard.replace(/^export /gm, "") + "\ntype P01Claim = Record<string, unknown>;");
  const first = ' const id=await provider("/api/search/"+item.isin,{limit:"100",exchange,type:isIndex?"index":war?"stock":"etf"},key);';
  out = once(out, first,
    ' const quotaDay=day(new Date());\n' +
    ' if(claim!==undefined&&(!await p01ProviderQuota(key,2,quotaDay)||!validateEodhdClaim(claim,body.ticker,symbol,day(new Date()))))\n' +
    '  return reply({status:"PROVIDER_QUOTA_BLOCKED",provider_requests:0},409);\n' + first);
  const second = ' const eod=await provider("/api/eod/"+symbol,{from,to,period:"d",order:"a"},key,20000,claim !== undefined);';
  out = once(out, second,
    ' if(claim!==undefined&&(!await p01ProviderQuota(key,1,quotaDay)||!validateEodhdClaim(claim,body.ticker,symbol,day(new Date()))))\n' +
    '  return reply({status:"PROVIDER_QUOTA_BLOCKED",provider_requests:1},409);\n' + second);
  // Only the status-only authorized dispatch response may distinguish quota rejection.
  const rejected = '   if(!result.ok)return reply({status:"CAPTURE_REJECTED"},409);';
  out = once(out, rejected,
    '   if(!result.ok){\n' +
    '    const failure=await result.json();\n' +
    '    return reply({status:failure?.status==="PROVIDER_QUOTA_BLOCKED"?"PROVIDER_QUOTA_BLOCKED":"CAPTURE_REJECTED"},409);\n' +
    '   }');
  return out;
}
if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  const [index, helper, output] = process.argv.slice(2);
  if (!index || !helper || !output) throw new Error("Expected index, capture helper, output");
  const candidate = buildQuotaCandidate(readFileSync(index, "utf8"), readFileSync(helper, "utf8"));
  writeFileSync(output, candidate, {mode:0o600, flag:"wx"});
  console.log(sha(candidate));
}
