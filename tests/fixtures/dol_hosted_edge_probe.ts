// TEST-only expiring diagnostic. No production writes or arbitrary source URLs.
import { extract, parse, parsePdf } from "./pdf_parser.ts";
import { config } from "./probe_config.ts";

const MAX_PDF_BYTES = 4 * 1024 * 1024;
const encoder = new TextEncoder();
const reply = (body: object, status = 200) =>
  Response.json(body, { status, headers: { "Cache-Control": "no-store, private" } });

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

async function pdf(url: string): Promise<Uint8Array> {
  if (!/^https:\/\/(?:oui\.doleta\.gov\/press\/\d{4}\/\d{6}\.pdf|www\.dol\.gov\/sites\/dolgov\/files\/OPA\/newsreleases\/ui-claims\/\d{8}\.pdf)$/.test(url)) {
    throw Error("DOL_SOURCE_SCOPE");
  }
  const response = await fetch(url, {
    redirect: "error", signal: AbortSignal.timeout(15000),
    headers: { Accept: "application/pdf", "User-Agent": "BusinessRadar/1.0" },
  });
  if (!response.ok ||
      response.headers.get("content-type")?.split(";")[0].trim() !== "application/pdf" ||
      Number(response.headers.get("content-length")) > MAX_PDF_BYTES) {
    throw Error("DOL_HTTP_OR_SIZE");
  }
  const reader = response.body?.getReader();
  if (!reader) throw Error("DOL_MISSING_BODY");
  const chunks: Uint8Array[] = [];
  let size = 0;
  try {
    while (true) {
      const { done, value } = await reader.read();
      if (done) break;
      size += value.length;
      if (size > MAX_PDF_BYTES) throw Error("DOL_SIZE_LIMIT");
      chunks.push(value);
    }
  } finally {
    await reader.cancel().catch(() => {});
  }
  const bytes = new Uint8Array(size);
  let offset = 0;
  for (const chunk of chunks) {
    bytes.set(chunk, offset);
    offset += chunk.length;
  }
  return bytes;
}

Deno.serve(async (req) => {
  // JWT verification is additionally enabled by the deployment contract.
  // Expiry and project binding are injected privately; no token is ever logged.
  if (req.method !== "POST") return reply({ status: "METHOD_NOT_ALLOWED" }, 405);
  const token = req.headers.get("x-br-probe-token") ?? "";
  if (Date.now() >= config.expiresAt ||
      Deno.env.get("SUPABASE_URL") !== config.projectUrl ||
      !/^[0-9a-f]{64}$/.test(token) ||
      !equal(await digest(encoder.encode(token)), config.tokenSha256)) {
    return reply({ status: "UNAUTHORIZED" }, 401);
  }
  try {
    const started = performance.now();
    const [year, month, day] = config.releaseDate.split("-");
    const archiveUrl = "https://oui.doleta.gov/press/" + year + "/" +
      month + day + year.slice(-2) + ".pdf";
    const archive = await pdf(archiveUrl);
    const archiveSize = archive.length;
    const archiveHash = await digest(archive);
    const archiveText = await extract(archive, 12);
    const rows = parse(archiveText.split("\f").slice(0, 4).join("\f"), config.releaseDate,
      config.expectedDates);
    const numbers = [...archiveText.matchAll(/Release Number:\s*USDL\s+(\d{2})-(\d{4})-NAT\b/g)];
    if (numbers.length !== 1 || numbers[0][1] !== year.slice(-2)) throw Error("DOL_RELEASE_NUMBER");
    const numberedUrl =
      "https://www.dol.gov/sites/dolgov/files/OPA/newsreleases/ui-claims/" +
      year + numbers[0][2] + ".pdf";
    const numbered = await pdf(numberedUrl);
    const numberedSize = numbered.length;
    const numberedHash = await digest(numbered);
    const mirror = await parsePdf(numbered, config.releaseDate, config.expectedDates);
    if (JSON.stringify(rows) !== JSON.stringify(mirror) ||
        rows.some((row, i) => row.value !== config.expectedValues[i])) {
      throw Error("DOL_REFERENCE_PARITY");
    }
    // Private TEST response: metadata only, never raw PDF, values, secrets or DB data.
    return reply({
      status: "PASS", release_date: config.releaseDate, rows: rows.length,
      archive_bytes: archiveSize, numbered_bytes: numberedSize,
      archive_sha256: archiveHash, numbered_sha256: numberedHash,
      elapsed_ms: Math.round(performance.now() - started),
    });
  } catch (error) {
    const message = error instanceof Error ? error.message : "";
    const reason = /^DOL_[A-Z_]+$/.test(message) ? message : "DOL_RUNTIME_FAILURE";
    return reply({ status: "FAIL", reason }, 502);
  }
});
