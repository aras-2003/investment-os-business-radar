import test from "node:test";
import assert from "node:assert/strict";
import {p01ProviderQuota, p01QuotaAllows} from "../../scripts/eodhd_provider_quota_guard.ts";
import {buildQuotaCandidate} from "../../scripts/eodhd_provider_quota_candidate.mjs";

const day = "2026-12-20";
const clock = () => new Date(day + "T12:00:00Z");
const balance = (used, limit = 20, date = day) => ({
  apiRequests: used, dailyRateLimit: limit, apiRequestsDate: date, extraLimit: 394,
});
for (const [label, payload, needed, allowed] of [
  ["six pairs", balance("12", "20"), 2, true],
  ["eight pairs", balance(16), 2, true],
  ["last pair", balance(18), 2, true],
  ["only one remains", balance(19), 2, false],
  ["second leg", balance(19), 1, true],
  ["extras forbidden", balance(20), 1, false],
  ["lower provider ceiling", balance(9, 10), 2, false],
  ["higher provider ceiling capped", balance(19, 100000), 2, false],
  ["lazy reset", balance(20, 20, "2026-12-19"), 2, true],
  ["future date", balance(0, 20, "2026-12-21"), 2, false],
  ["invalid date", balance(0, 20, "2026-02-30"), 2, false],
  ["missing count", {dailyRateLimit:20,apiRequestsDate:day}, 2, false],
  ["negative count", balance(-1), 2, false],
  ["fractional limit", balance(0, 19.5), 2, false],
  ["unsafe counter", balance("9007199254740993"), 1, false],
  ["null account", null, 2, false],
]) {
  test(label, () => assert.equal(p01QuotaAllows(payload, day, needed), allowed));
}
test("zero-cost endpoint, no redirects, no cache, bounded request", async () => {
  let n = 0;
  const mock = async (url, opts) => {
    n++;
    assert.equal(url.origin + url.pathname, "https://eodhd.com/api/user");
    assert.equal(url.searchParams.get("api_token"), "synthetic-token");
    assert.equal(url.searchParams.get("fmt"), "json");
    assert.equal(opts.redirect, "error");
    assert.equal(opts.cache, "no-store");
    assert.ok(opts.signal instanceof AbortSignal);
    return Response.json(balance(12));
  };
  assert.equal(await p01ProviderQuota("synthetic-token", 2, day, mock, clock), true);
  assert.equal(n, 1);
});
for (const [label, mock] of [
  ["denied account", async () => new Response("", {status:401})],
  ["rate limit", async () => new Response("", {status:429})],
  ["malformed payload", async () => new Response("no JSON")],
  ["oversized payload", async () => new Response("x".repeat(32769))],
  ["network exception", async () => { throw new Error("synthetic"); }],
  ["timeout exception", async () => { throw new DOMException("synthetic","TimeoutError"); }],
]) {
  test(label, async () => assert.equal(await p01ProviderQuota("synthetic-token", 2, day, mock, clock), false));
}
test("missing secret and changed day do not send", async () => {
  let n = 0;
  const mock = async () => { n++; return Response.json(balance(0)); };
  assert.equal(await p01ProviderQuota("", 2, day, mock, clock), false);
  assert.equal(await p01ProviderQuota("synthetic-token", 2, "2026-12-19", mock, clock), false);
  assert.equal(n, 0);
});
test("midnight during read blocks", async () => {
  let n = 0;
  const moving = () => new Date(n++ ? "2026-12-21T00:00:00Z" : day + "T23:59:59Z");
  assert.equal(await p01ProviderQuota("synthetic-token", 2, day,
    async () => Response.json(balance(0)), moving), false);
});
test("unqualified worker cannot be modified", () => {
  assert.throws(() => buildQuotaCandidate("wrong index", "wrong helper"), /Unqualified/);
});
