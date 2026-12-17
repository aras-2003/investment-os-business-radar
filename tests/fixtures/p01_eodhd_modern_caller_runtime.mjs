// Isolated gateway fixture. Never forwards network traffic or reads real environment secrets.
const service = "P01_SYNTHETIC_RUNTIME_ONLY";
// Deliberately unsigned synthetic strings; fixture alone models REST authentication.
const fakeJwt = role => [
  btoa(JSON.stringify({ alg: "HS256" })).replace(/=+$/, ""),
  btoa(JSON.stringify({ role })).replace(/=+$/, ""),
  btoa("synthetic").replace(/=+$/, ""),
].join(".");
const caller = fakeJwt("service_role");
const foreign = caller + "x";
const userJwt = fakeJwt("authenticated");
// Deliberately fake keys constructed at runtime; no real key or secret value.
const modernKey = ["sb", "secret", "SYNTHETIC_QUALIFICATION_ONLY"].join("_");
const invalidModern = modernKey + "X";
const publishable = ["sb", "publishable", "SYNTHETIC_QUALIFICATION_ONLY"].join("_");
const providerKey = "P01_SYNTHETIC_PROVIDER_ONLY";
const fixtureOrigin = "https://example.invalid";
const execution = "00000000-0000-4000-8000-000000000001";
const token = "1".repeat(64);
const routes = {
  IUIT: "IUIT.LSE", EMIM: "EIMI.LSE", SWDA: "IWDA.LSE", SMH: "SMH.LSE",
  WSML: "WSML.LSE", XDWT: "XDWT.LSE", CLD: "CLD.WAR", DIG: "DIG.WAR",
};
const holidays = {
  LSE: "2025-12-25 2025-12-26 2026-01-01 2026-04-03 2026-04-06 2026-05-04 2026-05-25 2026-08-31 2026-12-25 2026-12-28 2027-01-01 2027-03-26 2027-03-29 2027-05-03 2027-05-31 2027-08-30 2027-12-27 2027-12-28",
  WAR: "2025-12-24 2025-12-25 2025-12-26 2025-12-31 2026-01-01 2026-01-06 2026-04-03 2026-04-06 2026-05-01 2026-06-04 2026-11-11 2026-12-24 2026-12-25 2026-12-31 2027-01-01 2027-01-06 2027-03-26 2027-03-29 2027-05-03 2027-05-27 2027-11-01 2027-11-11 2027-12-24 2027-12-31",
};
let active;
let busy = false;

function check(condition, message) {
  if (!condition) throw new Error(message);
}

const day = (date) => date.toISOString().slice(0, 10);
const sha256 = async (data) => Array.from(
  new Uint8Array(await crypto.subtle.digest("SHA-256", data)),
  (b) => b.toString(16).padStart(2, "0"),
).join("");

function seriesFixture(ticker, now) {
  const symbol = routes[ticker];
  const [code, exchange] = symbol.split(".");
  const war = exchange === "WAR";
  const codes = war ? ["DR_SCOPE_PL_PRICE_CLOSE_RAW", "DR_SCOPE_PL_PRICE_CLOSE_ADJ"]
    : ["DR_SCOPE_ETF_DAILY_CLOSE_RAW", "DR_SCOPE_ETF_DAILY_CLOSE_ADJUSTED"];
  const end = new Date(now);
  end.setUTCDate(end.getUTCDate() - 1);
  const start = new Date(end);
  start.setUTCDate(start.getUTCDate() - 364);
  check(day(start) >= "2025-12-01" && day(end) <= "2027-12-31", "CALENDAR_WINDOW");
  const rows = [];
  const closed = new Set(holidays[exchange].split(" "));
  for (const date = new Date(start); date <= end; date.setUTCDate(date.getUTCDate() + 1)) {
    if (![0, 6].includes(date.getUTCDay()) && !closed.has(day(date))) {
      rows.push({ date: day(date), open: 10, high: 12, low: 9, close: 11,
        adjusted_close: 11, volume: 100 });
    }
  }
  check(rows.length >= 200 && rows.length <= 260, "FIXTURE_SESSIONS");
  return { symbol, code, exchange, currency: war ? "PLN" : "USD", type: war ? "Common Stock" : "ETF",
    ticker, codes, rows, body: JSON.stringify(rows, null, 2) + "\n", from: day(start), to: day(end),
    quotaDay: day(now), calls: [], unexpected: 0 };
}

function fixtureClaim(f) {
  const plan = { symbol: f.symbol, status: "READY_FOR_CAPTURE", eligible_series: f.codes,
    series: f.codes.map(indicator_code => ({ indicator_code, eligible: true,
      reviewed_large_move_events: [], reviewed_adjustment_events: [] })) };
  const claim = { allowed: true, execution_id: execution, process_id: "B.EODHD." + f.ticker + ".001",
    ticker: f.ticker, symbol: f.symbol, reserved_calls: 2, quota_date: f.quotaDay, plan };
  if (f.mode === "denied" || f.mode === "modern_claim_denied") return { allowed: false };
  if (f.mode === "wrong_symbol") return { ...claim, symbol: "INVALID.LSE" };
  if (f.mode === "wrong_pair") return { ...claim, plan: { ...plan, eligible_series: [f.codes[0]] } };
  return claim;
}

function unexpected(f) {
  f.unexpected += 1;
  return Response.json({ error: "FIXTURE_NETWORK_DISABLED" }, { status: 503 });
}

export async function fetch(input, init) {
  const f = active;
  check(f, "NO_ACTIVE_FIXTURE");
  const url = new URL(input);
  const method = init?.method ?? "GET";
  if (url.origin === fixtureOrigin && url.pathname === "/auth/v1/user" && method === "GET") {
    f.calls.push("owner_auth");
    return Response.json({ email_confirmed_at: "fixture", app_metadata: { investment_os_owner: true } });
  }
  if (url.origin === fixtureOrigin && url.pathname === "/rest/v1/rpc/br_worker_claim_eodhd_v1" && method === "POST") {
    f.calls.push("claim");
    const headers = new Headers(init.headers);
    const acceptedLegacy = headers.get("authorization") === "Bearer " + caller && headers.get("apikey") === caller;
    const acceptedModern = headers.get("authorization") === null && headers.get("apikey") === modernKey;
    if (!acceptedLegacy && !acceptedModern) return Response.json({ error: "FIXTURE_AUTH_REJECTED" }, { status: 403 });
    const args = JSON.parse(init.body);
    if (args.p_execution_id !== execution || args.p_token !== token) return Response.json({ allowed: false });
    return Response.json(fixtureClaim(f));
  }
  if (url.origin !== "https://eodhd.com" || method !== "GET"
      || url.searchParams.get("api_token") !== providerKey) return unexpected(f);
  if (url.pathname.startsWith("/api/search/")) {
    f.calls.push("identity");
    if (f.mode === "identity_denied") return Response.json([]);
    return Response.json([{ Code: f.code, Exchange: f.exchange, ISIN: decodeURIComponent(url.pathname.split("/").pop()),
      Currency: f.currency, Type: f.type }]);
  }
  if (url.pathname === "/api/eod/" + f.symbol
      && url.searchParams.get("from") === f.from && url.searchParams.get("to") === f.to) {
    f.calls.push("eod");
    if (f.mode === "bad_media") return new Response(f.body, { headers: { "content-type": "text/plain" } });
    if (f.mode === "bad_calendar") return Response.json(f.rows.slice(1));
    return new Response(f.body, { headers: { "content-type": "application/json" } });
  }
  return unexpected(f);
}

function fixtureEnv(name) {
  return ({ SUPABASE_URL: fixtureOrigin, SUPABASE_SERVICE_ROLE_KEY: service,
    EODHD_API_KEY: providerKey })[name];
}

async function invoke(handler, ticker, mode) {
  const f = seriesFixture(ticker, new Date());
  f.mode = mode;
  active = f;
  let body = { operation: "claimed_capture", execution_id: execution, claim_token: token };
  if (mode === "bad_input") body = { ...body, ticker };
  if (mode === "bad_token") body.claim_token = "2".repeat(64);
  const modernHeaders = {
    modern_valid: {apikey: modernKey},
    modern_invalid: {apikey: invalidModern},
    modern_mixed: {apikey: modernKey, authorization: "Bearer " + caller},
    modern_as_bearer: {authorization: "Bearer " + modernKey},
    modern_duplicate: {apikey: modernKey, authorization: "Bearer " + modernKey},
    publishable: {apikey: publishable},
    modern_empty_auth: {apikey: modernKey, authorization: ""},
    modern_malformed: {apikey: ["sb","secret","bad"].join("_")},
    modern_bad_token: {apikey: modernKey},
    modern_claim_denied: {apikey: modernKey},
  };
  if (mode === "modern_bad_token") body.claim_token = "2".repeat(64);
  const response = await handler(new Request(fixtureOrigin, { method: "POST",
    headers: modernHeaders[mode] ?? { ...(mode === "missing_bearer" ? {} : { authorization: "Bearer " + (mode === "owner" ? "P01_SYNTHETIC_OWNER_ONLY" : mode === "foreign" ? foreign : mode === "user_jwt" ? userJwt : mode === "runtime_key" ? service : caller) }), ...(mode === "mixed" ? { apikey: foreign } : mode === "matching" ? { apikey: caller } : {}) },
    body: JSON.stringify(body) }));
  const r = await response.json();
  check(f.unexpected === 0, "UNEXPECTED_DEPENDENCY");
  if (mode === "valid" || mode === "matching" || mode === "modern_valid") {
    check(response.status === 200 && r.status === "PASS" && r.contract === "BR_EODHD_CLAIMED_RECEIPT_V1", "VALID_RECEIPT");
    check(r.execution_id === execution && r.symbol === f.symbol && r.currency === f.currency, "RECEIPT_BINDING");
    check(r.source_url === "https://eodhd.com/api/eod/" + f.symbol + "?from=" + f.from + "&to=" + f.to + "&period=d&order=a&fmt=json", "RECEIPT_URL");
    const bytes = new TextEncoder().encode(f.body);
    check(r.body_bytes === bytes.length && r.body_sha256 === await sha256(bytes), "ORIGINAL_BYTES");
    check(atob(r.body_base64) === f.body, "CANONICAL_BASE64");
    check(r.provider_requests === 2 && Object.keys(r.selected).length === 2, "PAIR");
    for (const code of f.codes) {
      check(JSON.stringify(r.selected[code]) === JSON.stringify(f.rows.map(row => ({ date: row.date, value: 11 }))), "SELECTED_ROWS");
    }
    check(f.calls.join(",") === "claim,identity,eod", "CLAIM_CALL_ORDER");
    return { ticker, outcome: "PASS", sessions: f.rows.length, provider_fixture_calls: 2 };
  }
  const expected = {
    modern_invalid: [409, "CLAIM_REJECTED", "claim"],
    modern_mixed: [403, "SERVICE_AUTH_REQUIRED", ""],
    modern_as_bearer: [403, "SERVICE_AUTH_REQUIRED", ""],
    modern_duplicate: [403, "SERVICE_AUTH_REQUIRED", ""],
    publishable: [403, "SERVICE_AUTH_REQUIRED", ""],
    modern_empty_auth: [403, "SERVICE_AUTH_REQUIRED", ""],
    modern_malformed: [403, "SERVICE_AUTH_REQUIRED", ""],
    modern_bad_token: [409, "CLAIM_REJECTED", "claim"],
    modern_claim_denied: [409, "CLAIM_REJECTED", "claim"],
    owner: [403, "SERVICE_AUTH_REQUIRED", ""],
    missing_bearer: [403, "SERVICE_AUTH_REQUIRED", ""],
    mixed: [403, "SERVICE_AUTH_REQUIRED", ""],
    runtime_key: [403, "SERVICE_AUTH_REQUIRED", ""],
    foreign: [409, "CLAIM_REJECTED", "claim"],
    user_jwt: [409, "CLAIM_REJECTED", "claim"],
    bad_input: [400, "INVALID_CLAIM_INPUT", ""],
    bad_token: [409, "CLAIM_REJECTED", "claim"],
    denied: [409, "CLAIM_REJECTED", "claim"],
    wrong_symbol: [409, "CLAIM_REJECTED", "claim"],
    wrong_pair: [409, "PAIR_NOT_APPROVED", "claim"],
    identity_denied: [422, "IDENTITY_NOT_VERIFIED", "claim,identity"],
    bad_media: [502, "EOD_REQUEST_FAILED", "claim,identity,eod"],
    bad_calendar: [422, "CALENDAR_OR_COVERAGE_GAP", "claim,identity,eod"],
  }[mode];
  check(response.status === expected[0] && (r.reason ?? r.status) === expected[1]
    && f.calls.join(",") === expected[2] && !Object.hasOwn(r, "body_base64"), "DENIAL_" + mode);
  return { case: mode, outcome: "BLOCKED", provider_fixture_calls: f.calls.filter(v => v === "identity" || v === "eod").length };
}

export async function runSuite(handler) {
  const positives = [];
  const negatives = [];
  for (const ticker of Object.keys(routes)) positives.push(await invoke(handler, ticker, "valid"));
  positives.push(await invoke(handler, "IUIT", "matching"));
  for (const ticker of Object.keys(routes)) positives.push(await invoke(handler, ticker, "modern_valid"));
  for (const mode of ["owner", "missing_bearer", "mixed", "runtime_key", "foreign", "user_jwt", "bad_input", "bad_token", "denied", "wrong_symbol", "wrong_pair",
    "identity_denied", "bad_media", "bad_calendar", "modern_invalid", "modern_mixed", "modern_as_bearer",
    "modern_duplicate", "publishable", "modern_empty_auth", "modern_malformed", "modern_bad_token", "modern_claim_denied"]) negatives.push(await invoke(handler, "IUIT", mode));
  const legacy = [];
  for (const [mode, authorization, body, expected] of [
    ["legacy_service_health", "Bearer " + service, '{"operation":"health"}', 200],
    ["legacy_missing_auth", "", '{"operation":"health"}', 403],
    ["legacy_oversized", "Bearer " + service, "x".repeat(1025), 400],
    ["legacy_oversized_unauthenticated", "", "x".repeat(1025), 403],
  ]) {
    active = seriesFixture("IUIT", new Date());
    const response = await handler(new Request(fixtureOrigin, { method: "POST",
      headers: { authorization }, body }));
    check(response.status === expected && active.calls.length === 0, mode);
    legacy.push({ case: mode, status: response.status, provider_fixture_calls: 0 });
  }
  active = undefined;
  return { status: "PASS", scope: "P01_SYNTHETIC_GATEWAY", positives, negatives, legacy,
    live_provider_requests: 0, live_database_requests: 0 };
}

async function boundedBody(request) {
  if (!request.body) return "";
  const reader = request.body.getReader();
  const bytes = new Uint8Array(128);
  let length = 0;
  let complete = false;
  try {
    for (;;) {
      const { done, value } = await reader.read();
      if (done) break;
      if (!(value instanceof Uint8Array) || length + value.length > bytes.length) return null;
      bytes.set(value, length);
      length += value.length;
    }
    complete = true;
    return new TextDecoder("utf-8", { fatal: true }).decode(bytes.subarray(0, length));
  } finally {
    if (!complete) await reader.cancel().catch(() => {});
    reader.releaseLock();
  }
}

export const Deno = {
  env: { get: fixtureEnv },
  serve(handler) {
    // Capture the exact candidate's handler. Real gateway only runs this fixed synthetic suite.
    return globalThis.Deno.serve(async request => {
      if (request.method !== "POST") return Response.json({ status: "METHOD_NOT_ALLOWED" }, { status: 405 });
      if (busy) return Response.json({ status: "BUSY" }, { status: 409 });
      busy = true;
      try {
        const input = await boundedBody(request);
        let fixtureInput;
        try { fixtureInput = JSON.parse(input ?? "null"); } catch { fixtureInput = null; }
        if (!fixtureInput || typeof fixtureInput !== "object" || Array.isArray(fixtureInput)
            || Object.keys(fixtureInput).length !== 1 || fixtureInput.operation !== "p01_fixture_suite") {
          return Response.json({ status: "FIXED_FIXTURE_ONLY" }, { status: 400 });
        }
        return Response.json(await runSuite(handler));
      } catch {
        return Response.json({ status: "FAIL", scope: "P01_SYNTHETIC_GATEWAY" }, { status: 500 });
      } finally {
        active = undefined;
        busy = false;
      }
    });
  },
};
