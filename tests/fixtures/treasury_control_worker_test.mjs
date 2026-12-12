import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { test } from "node:test";
import { createWorker } from "../../infrastructure/supabase/treasury_worker_v1.ts";

const origin = "https://abcdefghijklmnopqrst.supabase.co";
const server = "synthetic-server-credential";
const processId = "B.TREASURY.CAPTURE.001";
const execution = "00000000-0000-4000-8000-000000000001";
const token = "a".repeat(64);
const source = "https://home.treasury.gov/sites/default/files/interest-rates/yield.xml";
const claim = origin + "/rest/v1/rpc/br_worker_claim_treasury_v1";

function request(body = { execution_id: execution, process_id: processId }, ticket = token) {
  return new Request(origin + "/functions/v1/br-treasury-worker-v1", {
    method: "POST", headers: { "Content-Type": "application/json", "x-br-claim-token": ticket },
    body: JSON.stringify(body),
  });
}

test("fixed URLs; committed claim before source; no server credential forwarded", async () => {
  const calls = [];
  const xml = "<synthetic/>";
  const handler = createWorker(origin, server, async (url, init) => {
    calls.push(url);
    assert.equal(init.redirect, "error");
    assert.ok(init.signal instanceof AbortSignal);
    if (url === claim) {
      assert.equal(init.method, "POST");
      assert.deepEqual(JSON.parse(init.body), { p_execution_id: execution, p_token: token });
      assert.equal(init.headers.Authorization, "Bearer " + server);
      return Response.json(true);
    }
    assert.equal(url, source);
    assert.equal(init.method, "GET");
    assert.equal(init.headers.Authorization, undefined);
    assert.equal(init.headers.apikey, undefined);
    assert.equal(init.headers["x-br-claim-token"], undefined);
    return new Response(xml, { headers: { "Content-Type": "application/xml" } });
  });
  const result = await handler(request());
  assert.equal(result.status, 200);
  assert.deepEqual(calls, [claim, source]);
  const receipt = await result.json();
  assert.equal(receipt.execution_id, execution);
  assert.equal(receipt.process_id, processId);
  assert.equal(receipt.source_url, source);
  assert.equal(receipt.body_bytes, xml.length);
  assert.equal(receipt.body_sha256, createHash("sha256").update(xml).digest("hex"));
  assert.equal(Buffer.from(receipt.body_base64, "base64").toString("utf8"), xml);
  assert.equal(receipt.token, undefined);
});

test("invalid inputs do not call claim or source", async () => {
  let calls = 0;
  const handler = createWorker(origin, server, async () => { calls++; throw Error("unexpected"); });
  assert.equal((await handler(request(undefined, "invalid"))).status, 401);
  assert.equal((await handler(request({ execution_id: execution, process_id: "B.OTHER.001" }))).status, 400);
  assert.equal((await handler(request({ execution_id: execution, process_id: processId, url: source }))).status, 400);
  assert.equal((await handler(request({ execution_id: "bad", process_id: processId }))).status, 400);
  assert.equal((await handler(new Request(origin))).status, 405);
  assert.equal(calls, 0);
});

test("rejected, malformed and failed claims never call source", async () => {
  for (const response of [
    () => Response.json(false), () => Response.json({ accepted: true }),
    () => new Response("x".repeat(17), { headers: { "Content-Type": "application/json" } }),
    () => new Response(null, { status: 302, headers: { Location: source } }),
    () => new Response(null, { status: 500 }),
  ]) {
    const calls = [];
    const handler = createWorker(origin, server, async (url) => {
      calls.push(url);
      return response();
    });
    const result = await handler(request());
    assert.ok([401, 502].includes(result.status));
    assert.deepEqual(calls, [claim]);
  }
});

test("bounded response, wrong media, redirects and encoding fail closed", async () => {
  for (const response of [
    () => new Response("x".repeat(65537), { headers: { "Content-Type": "application/xml" } }),
    () => new Response("<x/>", { headers: { "Content-Type": "text/html" } }),
    () => new Response(null, { status: 302, headers: { Location: source } }),
    () => new Response("<x/>", { headers: { "Content-Type": "application/xml", "Content-Encoding": "gzip" } }),
    () => new Response("<x/>", { headers: { "Content-Type": "application/xml", "Content-Length": "3" } }),
  ]) {
    const handler = createWorker(origin, server, async (url) => url === claim ? Response.json(true) : response());
    const result = await handler(request());
    assert.equal(result.status, 502);
    assert.deepEqual(await result.json(), { status: "FAIL", reason: "WORKER_TRANSPORT" });
  }
});
