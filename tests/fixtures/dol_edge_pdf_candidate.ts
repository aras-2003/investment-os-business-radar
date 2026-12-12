// Isolated Edge-compatible candidate; no DB writes, credentials or scheduler.
import { getDocumentProxy } from "npm:unpdf@1.6.2";

const MAX_BYTES = 4 * 1024 * 1024;
const MAX_CHARS = 100_000;
const MONTHS = "January February March April May June July August September October November December".split(" ");
const NUMBER = "(?:[0-9]{1,3}(?:,[0-9]{3})+|[0-9]+)";
const TITLE = "UNEMPLOYMENT INSURANCE DATA FOR REGULAR STATE PROGRAMS";

function fail(code: string): never {
  throw new Error("DOL_" + code);
}

function day(value: string): Date {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(value)) fail("DATE");
  const parsed = new Date(value + "T00:00:00Z");
  if (!Number.isFinite(parsed.getTime()) || parsed.toISOString().slice(0, 10) !== value) {
    fail("DATE");
  }
  return parsed;
}

function label(value: Date): string {
  return MONTHS[value.getUTCMonth()] + " " + value.getUTCDate();
}

function unique(pattern: RegExp, value: string, reason: string): RegExpMatchArray {
  const matches = [...value.matchAll(pattern)];
  if (matches.length !== 1) fail(reason);
  return matches[0];
}

function integer(value: string): number {
  return Number(value.replaceAll(",", ""));
}

type Positioned = { str: string; transform: number[]; width: number };

export function lines(items: Positioned[]): string {
  // PDF coordinates preserve table rows independently of PDF content-stream order.
  const sorted = items.filter((item) => item.str.trim()).sort(
    (a, b) => b.transform[5] - a.transform[5] || a.transform[4] - b.transform[4],
  );
  const rows: { y: number; items: Positioned[] }[] = [];
  for (const item of sorted) {
    if (!item.transform.every(Number.isFinite) || !Number.isFinite(item.width)) fail("POSITION");
    let row = rows.at(-1);
    if (!row || Math.abs(row.y - item.transform[5]) > 1.5) {
      row = { y: item.transform[5], items: [] };
      rows.push(row);
    }
    row.items.push(item);
  }
  return rows.map((row) =>
    row.items.sort((a, b) => a.transform[4] - b.transform[4])
      .map((item) => item.str.trim()).join(" ")
  ).join("\n");
}

export async function extract(pdf: Uint8Array, maxPages = 4): Promise<string> {
  if (pdf.length < 5 || pdf.length > MAX_BYTES ||
      new TextDecoder().decode(pdf.subarray(0, 5)) !== "%PDF-") fail("PDF_BOUNDS");
  if (maxPages !== 4 && maxPages !== 12) fail("PAGE_BOUND");
  const doc = await getDocumentProxy(pdf, { isEvalSupported: false });
  try {
    let chars = 0;
    const pages: string[] = [];
    for (let i = 1; i <= Math.min(doc.numPages, maxPages); i++) {
      const page = await doc.getPage(i);
      try {
        const content = await page.getTextContent();
        if (content.items.length > 10_000) fail("ITEM_BOUND");
        const positioned = content.items.filter(
          (item): item is typeof item & Positioned => "str" in item,
        );
        const text = lines(positioned);
        chars += text.length;
        if (chars > MAX_CHARS) fail("TEXT_BOUND");
        pages.push(text);
      } finally {
        page.cleanup();
      }
    }
    return pages.join("\f");
  } finally {
    await doc.destroy();
  }
}

export function parse(text: string, release: string, expected: [string, string]) {
  const date = day(release);
  const prior = day(expected[0]);
  const newest = day(expected[1]);
  const ms = 86_400_000;
  const lag = (date.getTime() - newest.getTime()) / ms;
  if (text.length > MAX_CHARS || prior.getUTCDay() !== 6 || newest.getUTCDay() !== 6 ||
      newest.getTime() - prior.getTime() !== 7 * ms || lag < 1 || lag > 10) fail("PAIR_SCOPE");
  const flat = text.split("\f")[0].replace(/\s+/g, " ");
  unique(new RegExp(
    "8:30\\s*A\\.M\\.\\s*\\(Eastern\\)\\s+\\w+,\\s+" +
    label(date) + ", " + date.getUTCFullYear() + "\\b", "g",
  ), flat, "RELEASE_DATE");
  if (flat.split("UNEMPLOYMENT INSURANCE WEEKLY CLAIMS").length !== 2) fail("IDENTITY");
  const initial = flat.split("The advance seasonally adjusted insured unemployment rate");
  if (initial.length !== 2) fail("INITIAL_SECTION");
  const narrative = unique(new RegExp(
    "In the week ending " + label(newest) +
    ",\\s+the advance figure for seasonally adjusted initial claims was " + NUMBER +
    ",.*?The 4-week moving average was (" + NUMBER + "),", "g",
  ), initial[0], "NARRATIVE");
  const tables = text.split(TITLE);
  if (tables.length !== 2) fail("TABLE_IDENTITY");
  const table = tables[1];
  const headers = [...table.matchAll(/^\s*WEEK ENDING\b[^\n]*/gm)];
  if (headers.length < 2) fail("HEADERS");
  const older = new Date(prior.getTime() - 7 * ms);
  const header = "WEEK ENDING " + label(newest) + " " + label(prior) +
    " Change " + label(older) + " Prior Year";
  const actual = headers[0][0].trim().replace(/\s+/g, " ");
  if (actual !== header && actual !== header + "1" && actual !== header + " 1") fail("TABLE_DATE");
  const block = table.slice(headers[0].index! + headers[0][0].length, headers[1].index);
  if (!/^\s*Initial Claims \(SA\)\s+/m.test(block) ||
      !/^\s*Initial Claims \(NSA\)\s+/m.test(block)) fail("INITIAL_TABLE");
  const row = unique(new RegExp(
    "^\\s*4-Wk Moving Average \\(SA\\)\\s+(" + NUMBER + ")\\s+(" + NUMBER +
    ")\\s+([+-]?" + NUMBER + ")\\s+(" + NUMBER + ")\\s+(" + NUMBER + ")\\s*$", "gm",
  ), block, "ROW");
  const [current, previous, change, olderValue, yearAgo] = row.slice(1).map(integer);
  if ([current, previous, olderValue, yearAgo].some((n) => n <= 0 || n > 20_000_000) ||
      current - previous !== change || current !== integer(narrative[1])) fail("VALUE_PARITY");
  return [{ date: expected[0], value: previous }, { date: expected[1], value: current }];
}

export async function parsePdf(pdf: Uint8Array, release: string, expected: [string, string]) {
  return parse(await extract(pdf), release, expected);
}

if (import.meta.main) {
  const [path, release, prior, latest] = Deno.args;
  if (!path || !release || !prior || !latest || Deno.args.length !== 4) fail("ARGUMENTS");
  const started = performance.now();
  const result = await parsePdf(await Deno.readFile(path), release, [prior, latest]);
  console.log(JSON.stringify({ rows: result, elapsed_ms: Math.round(performance.now() - started) }));
}
