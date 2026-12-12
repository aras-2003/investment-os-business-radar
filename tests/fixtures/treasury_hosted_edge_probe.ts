// TEST-only expiring transport diagnostic; never a production worker.
import { config } from "./probe_config.ts";

const URL = "https://home.treasury.gov/sites/default/files/interest-rates/yield.xml";
const MAX = 65536;
const enc = new TextEncoder();
const reply = (data: object, status = 200) =>
  Response.json(data, { status, headers: { "Cache-Control": "no-store, private" } });

async function digest(bytes: Uint8Array): Promise<string> {
  const hash = new Uint8Array(await crypto.subtle.digest("SHA-256", bytes));
  return Array.from(hash, (n) => n.toString(16).padStart(2, "0")).join("");
}

function equal(a: string, b: string): boolean {
  if (a.length !== b.length) return false;
  let different = 0;
  for (let i = 0; i < a.length; i++) different |= a.charCodeAt(i) ^ b.charCodeAt(i);
  return different === 0;
}

async function capture() {
  const signal = AbortSignal.timeout(15000);
  const response = await fetch(URL, {
    redirect: "error", signal,
    headers: { Accept: "application/xml, text/xml", "Accept-Encoding": "identity" },
  });
  const media = (response.headers.get("content-type") ?? "").split(";")[0].trim().toLowerCase();
  const length = response.headers.get("content-length");
  if (response.status !== 200 || response.headers.has("location") ||
      !["application/xml", "text/xml"].includes(media) ||
      (response.headers.get("content-encoding") ?? "identity").toLowerCase() !== "identity" ||
      (length !== null && (!/^\d+$/.test(length) || Number(length) > MAX))) {
    throw Error("SOURCE_RESPONSE");
  }
  const reader = response.body?.getReader();
  if (!reader) throw Error("SOURCE_BODY");
  const buffer = new Uint8Array(MAX);
  let size = 0;
  try {
    while (true) {
      const { done, value } = await reader.read();
      if (done) break;
      if (size + value.length > MAX) throw Error("SOURCE_SIZE");
      buffer.set(value, size);
      size += value.length;
    }
  } finally {
    await reader.cancel().catch(() => {});
  }
  if (!size || (length !== null && Number(length) !== size)) throw Error("SOURCE_LENGTH");
  const body = buffer.subarray(0, size);
  new TextDecoder("utf-8", { fatal: true }).decode(body);
  const acquired = new Date().toISOString();
  let binary = "";
  for (let i = 0; i < body.length; i++) binary += String.fromCharCode(body[i]);
  return {
    status: "PASS", source_url: URL, retrieved_at: acquired, media_type: media,
    body_bytes: size, body_sha256: await digest(body), body_base64: btoa(binary),
  };
}

let used = false;
Deno.serve(async (req) => {
  // Gateway JWT verification is mandatory; additional expiring TEST token.
  if (req.method !== "POST") return reply({ status: "METHOD_NOT_ALLOWED" }, 405);
  const token = req.headers.get("x-br-probe-token") ?? "";
  if (Date.now() >= config.expiresAt ||
      Deno.env.get("SUPABASE_URL") !== config.projectUrl ||
      !/^[0-9a-f]{64}$/.test(token) ||
      !equal(await digest(enc.encode(token)), config.tokenSha256) || used) {
    return reply({ status: "UNAUTHORIZED" }, 401);
  }
  // Per-isolate replay guard; not a durable attempt claim. Operator invokes once.
  used = true;
  try {
    return reply(await capture());
  } catch {
    return reply({ status: "FAIL", reason: "SOURCE_TRANSPORT" }, 502);
  }
});
