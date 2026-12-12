// Transport only: the database owns execution claims, parsing and persistence.
const PROCESS = "B.TREASURY.CAPTURE.001";
const SOURCE = "https://home.treasury.gov/sites/default/files/interest-rates/yield.xml";
const MAX = 65536;
const UTF8 = new TextDecoder("utf-8", { fatal: true });
const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/;
const reply = (value: object, status = 200) =>
  Response.json(value, { status, headers: { "Cache-Control": "no-store, private" } });

async function readBounded(
  message: Request | Response, maximum: number, signal: AbortSignal,
): Promise<Uint8Array> {
  const sizeHeader = message.headers.get("content-length");
  if (sizeHeader !== null && (!/^\d+$/.test(sizeHeader) || Number(sizeHeader) > maximum)) {
    throw Error("SIZE");
  }
  const reader = message.body?.getReader();
  if (!reader) throw Error("BODY");
  const buffer = new Uint8Array(maximum);
  const cancel = () => { void reader.cancel().catch(() => {}); };
  signal.addEventListener("abort", cancel, { once: true });
  let size = 0;
  try {
    signal.throwIfAborted();
    while (true) {
      const { done, value } = await reader.read();
      signal.throwIfAborted();
      if (done) break;
      if (size + value.length > maximum) throw Error("SIZE");
      buffer.set(value, size);
      size += value.length;
    }
  } finally {
    signal.removeEventListener("abort", cancel);
    cancel();
  }
  if (!size || (sizeHeader !== null && Number(sizeHeader) !== size)) throw Error("LENGTH");
  return buffer.subarray(0, size);
}

function media(message: Request | Response): string {
  return (message.headers.get("content-type") ?? "").split(";")[0].trim().toLowerCase();
}

export function createWorker(projectUrl: string, serverKey: string, request = fetch) {
  if (!/^https:\/\/[a-z0-9]{20}\.supabase\.co$/.test(projectUrl) ||
      !serverKey || serverKey.length > 4096) throw Error("CONFIGURATION");
  const claimUrl = projectUrl + "/rest/v1/rpc/br_worker_claim_treasury_v1";
  return async (req: Request): Promise<Response> => {
    if (req.method !== "POST") return reply({ status: "METHOD_NOT_ALLOWED" }, 405);
    const token = req.headers.get("x-br-claim-token") ?? "";
    if (!/^[0-9a-f]{64}$/.test(token) || media(req) !== "application/json") {
      return reply({ status: "UNAUTHORIZED" }, 401);
    }
    const deadline = AbortSignal.timeout(18000);
    let execution: string;
    try {
      const body = JSON.parse(UTF8.decode(await readBounded(req, 512, deadline)));
      if (!body || typeof body !== "object" || Array.isArray(body) ||
          Object.keys(body).length !== 2 || body.process_id !== PROCESS ||
          typeof body.execution_id !== "string" || !UUID.test(body.execution_id)) {
        return reply({ status: "INVALID_REQUEST" }, 400);
      }
      execution = body.execution_id;
    } catch {
      return reply({ status: "INVALID_REQUEST" }, 400);
    }
    try {
      const claimSignal = AbortSignal.any([deadline, AbortSignal.timeout(3000)]);
      const claim = await request(claimUrl, {
        method: "POST", redirect: "error", signal: claimSignal,
        headers: {
          "Content-Type": "application/json", "Accept": "application/json",
          "apikey": serverKey, "Authorization": "Bearer " + serverKey,
        },
        body: JSON.stringify({ p_execution_id: execution, p_token: token }),
      });
      if (claim.status !== 200 || claim.headers.has("location") ||
          media(claim) !== "application/json") throw Error("CLAIM_TRANSPORT");
      const accepted = JSON.parse(UTF8.decode(await readBounded(claim, 16, claimSignal)));
      if (accepted !== true) return reply({ status: "UNAUTHORIZED" }, 401);
      // A successful HTTP RPC response means the database transaction has committed.
      const sourceSignal = AbortSignal.any([deadline, AbortSignal.timeout(15000)]);
      const source = await request(SOURCE, {
        method: "GET", redirect: "error", signal: sourceSignal,
        headers: { Accept: "application/xml, text/xml", "Accept-Encoding": "identity" },
      });
      const type = media(source);
      if (source.status !== 200 || source.headers.has("location") ||
          !["application/xml", "text/xml"].includes(type) ||
          (source.headers.get("content-encoding") ?? "identity").toLowerCase() !== "identity") {
        throw Error("SOURCE_RESPONSE");
      }
      const bytes = await readBounded(source, MAX, sourceSignal);
      UTF8.decode(bytes);
      const retrieved = new Date().toISOString();
      const hash = new Uint8Array(await crypto.subtle.digest("SHA-256", bytes));
      deadline.throwIfAborted();
      let binary = "";
      for (const byte of bytes) binary += String.fromCharCode(byte);
      return reply({
        status: "PASS", execution_id: execution, process_id: PROCESS, source_url: SOURCE,
        retrieved_at: retrieved, media_type: type, body_bytes: bytes.length,
        body_sha256: Array.from(hash, (n) => n.toString(16).padStart(2, "0")).join(""),
        body_base64: btoa(binary),
      });
    } catch {
      // Do not log request headers, tokens, credentials, response body or raw errors.
      return reply({ status: "FAIL", reason: "WORKER_TRANSPORT" }, 502);
    }
  };
}
