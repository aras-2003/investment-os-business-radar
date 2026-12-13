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
