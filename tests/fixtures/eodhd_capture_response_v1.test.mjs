import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { test } from "node:test";
import { EODHD_BODY_LIMIT, readEodhdCaptureResponse } from "../../business-radar/bronze/market-data/eodhd/capture_response_v1.mjs";

const headers = { "content-type": "application/json; charset=utf-8" };
const encode = (text) => new TextEncoder().encode(text);
const digest = (body) => createHash("sha256").update(body).digest("hex");
const response = (body, options = {}) => new Response(body, { headers, ...options });

test("original bytes, exact digest, retrieval time and unchanged parsed data", async () => {
  const bytes = encode('[\n {"date":"2025-01-02", "close":1.00,"adjusted_close":1}\n]\n');
  const before = Date.now();
  const result = await readEodhdCaptureResponse(response(bytes));
  assert.deepEqual(result.evidence.body, bytes);
  assert.equal(result.evidence.body_sha256, digest(bytes));
  assert.equal(result.evidence.body_bytes, bytes.length);
  assert.equal(result.data[0].close, 1);
  assert.ok(Date.parse(result.evidence.retrieved_at) >= before);
  assert.ok(Date.parse(result.evidence.retrieved_at) <= Date.now());
});

test("exact same bytes same digest, formatting change different digest", async () => {
  const a = await readEodhdCaptureResponse(response('[{"close":1}]'));
  const b = await readEodhdCaptureResponse(response('[{"close":1}]'));
  const c = await readEodhdCaptureResponse(response('[ {"close":1.0} ]'));
  assert.equal(a.evidence.body_sha256, b.evidence.body_sha256);
  assert.notEqual(a.evidence.body_sha256, c.evidence.body_sha256);
  assert.deepEqual(a.data, c.data);
});

test("bounded streaming, cancels oversized body", async () => {
  let cancelled = false;
  const stream = new ReadableStream({
    start(controller) { controller.enqueue(new Uint8Array(EODHD_BODY_LIMIT + 1)); },
    cancel() { cancelled = true; },
  });
  await assert.rejects(readEodhdCaptureResponse(response(stream)), /EODHD_RESPONSE_LIMIT/);
  assert.equal(cancelled, true);
});

test("exact limit accepted, one byte over rejected", async () => {
  const body = '["' + 'x'.repeat(EODHD_BODY_LIMIT - 4) + '"]';
  assert.equal((await readEodhdCaptureResponse(response(body))).evidence.body_bytes, EODHD_BODY_LIMIT);
  await assert.rejects(readEodhdCaptureResponse(response(body + " ")), /EODHD_RESPONSE_LIMIT/);
});

test("HTTP/media type/no body rejected", async () => {
  for (const r of [response("[]", { status: 201 }), response("[]", { status: 429 }),
    response("[]", { headers: { "content-type": "text/html" } }), response(null)]) {
    await assert.rejects(readEodhdCaptureResponse(r), /EODHD_RESPONSE_CONTRACT/);
  }
});

test("malformed JSON, invalid UTF-8, invalid shape rejected", async () => {
  for (const body of ["[", new Uint8Array([0x5b, 0xff, 0x5d])]) {
    await assert.rejects(readEodhdCaptureResponse(response(body)), /EODHD_RESPONSE_JSON/);
  }
  for (const body of ["{}", "[]", JSON.stringify(Array(271).fill(1))]) {
    await assert.rejects(readEodhdCaptureResponse(response(body)), /EODHD_RESPONSE_SHAPE/);
  }
});

test("interrupted transport cannot produce evidence", async () => {
  const stream = new ReadableStream({ start(c) { c.error(new Error("synthetic interruption")); } });
  await assert.rejects(readEodhdCaptureResponse(response(stream)));
});

test("chunk boundaries do not change bytes or digest", async () => {
  const bytes = encode('["café"]');
  const stream = new ReadableStream({
    start(controller) {
      for (const byte of bytes) controller.enqueue(Uint8Array.of(byte));
      controller.close();
    },
  });
  const result = await readEodhdCaptureResponse(response(stream));
  assert.deepEqual(result.evidence.body, bytes);
  assert.equal(result.evidence.body_sha256, digest(bytes));
  assert.deepEqual(result.data, ["café"]);
});
