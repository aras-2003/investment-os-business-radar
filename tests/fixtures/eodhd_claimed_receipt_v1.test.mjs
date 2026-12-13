import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { test } from "node:test";
import {
  EODHD_BODY_LIMIT, readEodhdCaptureResponse, validateEodhdClaim, buildEodhdClaimedReceipt,
} from "../../business-radar/bronze/market-data/eodhd/capture_response_v1.mjs";

const routes = Object.entries({ IUIT: "IUIT.LSE", EMIM: "EIMI.LSE", SWDA: "IWDA.LSE", SMH: "SMH.LSE",
  WSML: "WSML.LSE", XDWT: "XDWT.LSE", CLD: "CLD.WAR", DIG: "DIG.WAR" });
const isoDay = (d) => d.toISOString().slice(0, 10);
const digest = (bytes) => createHash("sha256").update(bytes).digest("hex");
const response = (bytes) => new Response(new ReadableStream({
  start(controller) {
    for (let i = 0; i < bytes.length; i += 1023) controller.enqueue(bytes.slice(i, i + 1023));
    controller.close();
  },
}), { headers: { "content-type": "application/json; charset=utf-8" } });

async function fixture(ticker, symbol, pad = false) {
  const target = new Date();
  const quota_date = isoDay(target);
  target.setUTCDate(target.getUTCDate() - 1);
  const start = new Date(target);
  start.setUTCDate(start.getUTCDate() - 364);
  const from = isoDay(start), to = isoDay(target);
  const rows = [];
  for (const d = new Date(start); d <= target; d.setUTCDate(d.getUTCDate() + 1)) {
    if (![0, 6].includes(d.getUTCDay()) && rows.length < 252) {
      rows.push({ date: isoDay(d), open: 10, high: 12, low: 9, close: 11, adjusted_close: 11, volume: 100 });
    }
  }
  let raw = JSON.stringify(rows, null, 2) + "\n";
  if (pad) raw += " ".repeat(EODHD_BODY_LIMIT - raw.length);
  const bytes = new TextEncoder().encode(raw);
  const { data, evidence } = await readEodhdCaptureResponse(response(bytes));
  const war = symbol.endsWith(".WAR");
  const codes = war ? ["DR_SCOPE_PL_PRICE_CLOSE_RAW", "DR_SCOPE_PL_PRICE_CLOSE_ADJ"]
    : ["DR_SCOPE_ETF_DAILY_CLOSE_RAW", "DR_SCOPE_ETF_DAILY_CLOSE_ADJUSTED"];
  const selected = Object.fromEntries(codes.map((code, i) => [code,
    data.map(row => ({ date: row.date, value: row[i === 0 ? "close" : "adjusted_close"] }))]));
  const claim = { allowed: true, execution_id: "00000000-0000-0000-0000-000000000001",
    process_id: `B.EODHD.${ticker}.001`, ticker, symbol, reserved_calls: 2, quota_date };
  const currency = war ? "PLN" : "USD";
  return { bytes, evidence, selected, claim, ticker, symbol, currency, from, to,
    build: (c = claim, e = evidence, s = selected) =>
      buildEodhdClaimedReceipt(c, ticker, symbol, currency, from, to, e, s) };
}

for (const [ticker, symbol] of routes) {
  test(`${ticker}: original response to exact private receipt`, async () => {
    const f = await fixture(ticker, symbol);
    const r = f.build();
    assert.equal(r.contract, "BR_EODHD_CLAIMED_RECEIPT_V1");
    assert.equal(r.execution_id, f.claim.execution_id);
    assert.equal(r.process_id, f.claim.process_id);
    assert.equal(r.symbol, symbol);
    assert.equal(r.currency, f.currency);
    assert.equal(r.provider_requests, 2);
    assert.equal(r.source_url, `https://eodhd.com/api/eod/${symbol}?from=${f.from}&to=${f.to}&period=d&order=a&fmt=json`);
    assert.equal(r.body_base64, Buffer.from(f.bytes).toString("base64"));
    assert.equal(r.body_sha256, digest(f.bytes));
    assert.equal(r.body_bytes, f.bytes.length);
    assert.deepEqual(r.selected, f.selected);
    assert.ok(!Object.hasOwn(r, "token") && !Object.hasOwn(r, "body"));
  });
}

test("1 MiB original response survives streaming and canonical base64", async () => {
  const f = await fixture("IUIT", "IUIT.LSE", true);
  const r = f.build();
  assert.equal(r.body_bytes, EODHD_BODY_LIMIT);
  assert.equal(r.body_base64, Buffer.from(f.bytes).toString("base64"));
  assert.equal(r.body_sha256, digest(f.bytes));
  assert.ok(JSON.stringify(r).length <= 1600000);
});

test("mismatched claim, unsupported scope and UTC rollover fail closed", async () => {
  const f = await fixture("EMIM", "EIMI.LSE");
  assert.equal(validateEodhdClaim({ ...f.claim, ticker: "AAPL", symbol: "AAPL.US" },
    "AAPL", "AAPL.US", f.claim.quota_date), false);
  for (const mutation of [{ process_id: "B.EODHD.IUIT.001" }, { symbol: "EMIM.LSE" },
    { reserved_calls: 4 }, { allowed: false }, { quota_date: "2000-01-01" }, { execution_id: "bad" }]) {
    assert.throws(() => f.build({ ...f.claim, ...mutation }), /EODHD_RECEIPT_CLAIM/);
  }
  const next = new Date(f.evidence.retrieved_at);
  next.setUTCDate(next.getUTCDate() + 1);
  assert.throws(() => f.build(f.claim, { ...f.evidence, retrieved_at: next.toISOString() }), /EODHD_RECEIPT_CLAIM/);
});

test("partial price pair and corrupted evidence rejected by codec shape checks", async () => {
  const f = await fixture("DIG", "DIG.WAR");
  assert.throws(() => f.build(f.claim, f.evidence, {}), /EODHD_RECEIPT_PAIR/);
  assert.throws(() => f.build(f.claim, { ...f.evidence, body_bytes: 0 }), /EODHD_RECEIPT_BODY/);
  assert.throws(() => f.build(f.claim, { ...f.evidence, body_sha256: "bad" }), /EODHD_RECEIPT_BODY/);
  const s = structuredClone(f.selected);
  s.DR_SCOPE_PL_PRICE_CLOSE_ADJ[0].value = NaN;
  assert.throws(() => f.build(f.claim, f.evidence, s), /EODHD_RECEIPT_ROWS/);
});
