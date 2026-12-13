// Read only the decoded HTTP entity, preserving original bytes before JSON parsing.
// This helper performs no network, storage, qualification, or authorization.
export const EODHD_BODY_LIMIT = 1024 * 1024;

export async function readEodhdCaptureResponse(response) {
  const mediaType = (response.headers.get("content-type") ?? "")
    .split(";", 1)[0].trim().toLowerCase();
  if (response.status !== 200 || mediaType !== "application/json" || !response.body) {
    await response.body?.cancel().catch(() => {});
    throw new Error("EODHD_RESPONSE_CONTRACT");
  }
  const reader = response.body.getReader();
  const buffer = new Uint8Array(EODHD_BODY_LIMIT);
  let size = 0;
  let complete = false;
  try {
    for (;;) {
      const { done, value } = await reader.read();
      if (done) break;
      if (!(value instanceof Uint8Array) || size + value.byteLength > EODHD_BODY_LIMIT) {
        throw new Error("EODHD_RESPONSE_LIMIT");
      }
      if (value.byteLength === 0) continue;
      buffer.set(value, size);
      size += value.byteLength;
    }
    complete = true;
  } finally {
    if (!complete) await reader.cancel().catch(() => {});
    reader.releaseLock();
  }
  const retrievedAt = new Date().toISOString();
  if (size === 0) throw new Error("EODHD_RESPONSE_EMPTY");
  const body = buffer.slice(0, size);
  let data;
  try {
    data = JSON.parse(new TextDecoder("utf-8", { fatal: true }).decode(body));
  } catch {
    throw new Error("EODHD_RESPONSE_JSON");
  }
  if (!Array.isArray(data) || data.length === 0 || data.length > 270) {
    throw new Error("EODHD_RESPONSE_SHAPE");
  }
  const digest = new Uint8Array(await crypto.subtle.digest("SHA-256", body));
  const sha256 = Array.from(digest, (byte) => byte.toString(16).padStart(2, "0")).join("");
  return {
    data,
    evidence: {
      body,
      body_bytes: size,
      body_sha256: sha256,
      media_type: mediaType,
      retrieved_at: retrievedAt,
      http_status: response.status,
    },
  };
}

// Private receipt codec, not a transport authorization grant.
export function validateEodhdClaim(claim, ticker, symbol, utcDay) {
  // Shape checks only: trusted caller must have obtained the one-use claim from the database.
  const routes = {
    IUIT: "IUIT.LSE", EMIM: "EIMI.LSE", SWDA: "IWDA.LSE", SMH: "SMH.LSE",
    WSML: "WSML.LSE", XDWT: "XDWT.LSE", CLD: "CLD.WAR", DIG: "DIG.WAR",
  };
  return Boolean(claim && typeof claim === "object" && !Array.isArray(claim)
    && typeof ticker === "string" && Object.hasOwn(routes, ticker) && routes[ticker] === symbol
    && claim.allowed === true && claim.ticker === ticker && claim.symbol === symbol
    && claim.process_id === `B.EODHD.${ticker}.001`
    && typeof claim.execution_id === "string"
    && /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/.test(claim.execution_id)
    && claim.reserved_calls === 2 && claim.quota_date === utcDay);
}

export function buildEodhdClaimedReceipt(claim, ticker, symbol, currency, from, to, evidence, selected) {
  if (!evidence || typeof evidence.retrieved_at !== "string"
      || !/^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}\.[0-9]{3}Z$/.test(evidence.retrieved_at)) {
    throw new Error("EODHD_RECEIPT_TIME");
  }
  const time = new Date(evidence.retrieved_at);
  if (!Number.isFinite(time.getTime()) || time.toISOString() !== evidence.retrieved_at
      || !validateEodhdClaim(claim, ticker, symbol, time.toISOString().slice(0, 10))) {
    throw new Error("EODHD_RECEIPT_CLAIM");
  }
  const target = new Date(time);
  target.setUTCDate(target.getUTCDate() - 1);
  const start = new Date(target);
  start.setUTCDate(start.getUTCDate() - 364);
  if (to !== target.toISOString().slice(0, 10) || from !== start.toISOString().slice(0, 10)) {
    throw new Error("EODHD_RECEIPT_WINDOW");
  }
  const war = symbol.endsWith(".WAR");
  const codes = war
    ? ["DR_SCOPE_PL_PRICE_CLOSE_RAW", "DR_SCOPE_PL_PRICE_CLOSE_ADJ"]
    : ["DR_SCOPE_ETF_DAILY_CLOSE_RAW", "DR_SCOPE_ETF_DAILY_CLOSE_ADJUSTED"];
  if (currency !== (war ? "PLN" : "USD") || !selected || typeof selected !== "object"
      || Object.keys(selected).length !== 2 || !codes.every(code => Object.hasOwn(selected, code))) {
    throw new Error("EODHD_RECEIPT_PAIR");
  }
  const a = selected[codes[0]], b = selected[codes[1]];
  if (!Array.isArray(a) || !Array.isArray(b) || a.length < 200 || a.length > 260 || a.length !== b.length
      || !a.every((row, i) => row && b[i] && Object.keys(row).length === 2 && Object.keys(b[i]).length === 2
        && typeof row.date === "string" && /^\d{4}-\d{2}-\d{2}$/.test(row.date) && row.date === b[i].date
        && row.date >= from && row.date <= to && (i === 0 || a[i-1].date < row.date)
        && Number.isFinite(row.value) && row.value > 0 && Number.isFinite(b[i].value) && b[i].value > 0)) {
    throw new Error("EODHD_RECEIPT_ROWS");
  }
  const bytes = evidence.body;
  if (!(bytes instanceof Uint8Array) || bytes.length < 1 || bytes.length > 1048576
      || evidence.body_bytes !== bytes.length || evidence.media_type !== "application/json"
      || evidence.http_status !== 200 || typeof evidence.body_sha256 !== "string"
      || !/^[0-9a-f]{64}$/.test(evidence.body_sha256)) throw new Error("EODHD_RECEIPT_BODY");
  const alphabet = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
  const chunks = [];
  let chunk = "";
  for (let i = 0; i < bytes.length; i += 3) {
    const n = (bytes[i] << 16) | ((bytes[i+1] ?? 0) << 8) | (bytes[i+2] ?? 0);
    chunk += alphabet[(n >>> 18) & 63] + alphabet[(n >>> 12) & 63]
      + (i+1 < bytes.length ? alphabet[(n >>> 6) & 63] : "=")
      + (i+2 < bytes.length ? alphabet[n & 63] : "=");
    if (chunk.length >= 8192) { chunks.push(chunk); chunk = ""; }
  }
  chunks.push(chunk);
  const result = {
    contract: "BR_EODHD_CLAIMED_RECEIPT_V1", status: "PASS",
    execution_id: claim.execution_id, process_id: claim.process_id, ticker, symbol, currency,
    source_url: `https://eodhd.com/api/eod/${symbol}?from=${from}&to=${to}&period=d&order=a&fmt=json`,
    media_type: "application/json", http_status: 200, provider_requests: 2, identity_verified: true,
    qualification: "APPROVED_SERIES_ONLY", body_sha256: evidence.body_sha256,
    body_base64: chunks.join(""), body_bytes: bytes.length, retrieved_at: evidence.retrieved_at,
    selected,
  };
  // All fields are bounded ASCII after validation. Enforce the SQL receipt envelope.
  if (JSON.stringify(result).length > 1600000) throw new Error("EODHD_RECEIPT_LIMIT");
  return result;
}
