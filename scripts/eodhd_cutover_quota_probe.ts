// Temporary TEST-only replacement for a quiescent worker. Never fetch market data.
const nonce = "__P01_NONCE__";
const expires = "__P01_EXPIRES__";
const reply = (value: unknown, status: number) => new Response(JSON.stringify(value), {
  status, headers: {"Content-Type": "application/json", "Cache-Control": "no-store"},
});
const count = (value: unknown): number => {
  if (typeof value === "string" && /^\d+$/.test(value)) value = Number(value);
  return typeof value === "number" && Number.isSafeInteger(value) && value >= 0 ? value : NaN;
};
const validDay = (value: unknown): value is string => {
  if (typeof value !== "string" || !/^\d{4}-\d{2}-\d{2}$/.test(value)) return false;
  const day = new Date(value + "T00:00:00Z");
  return Number.isFinite(day.getTime()) && day.toISOString().slice(0, 10) === value;
};
Deno.serve(async (req: Request) => {
  const started = Date.now();
  if (req.method !== "POST" || started >= Date.parse(expires)
      || req.headers.get("x-p01-probe") !== nonce) return reply({status: "DENIED"}, 403);
  try {
    const key = Deno.env.get("EODHD_API_KEY");
    if (!key) return reply({status: "UNAVAILABLE"}, 503);
    const url = new URL("https://eodhd.com/api/user");
    url.searchParams.set("api_token", key);
    url.searchParams.set("fmt", "json");
    const result = await fetch(url, {
      method: "GET", headers: {Accept: "application/json"},
      redirect: "error", cache: "no-store", signal: AbortSignal.timeout(3000),
    });
    if (!result.ok || !result.body) {
      await result.body?.cancel();
      return reply({status: "UNAVAILABLE"}, 503);
    }
    const reader = result.body.getReader();
    const decoder = new TextDecoder("utf-8", {fatal: true});
    let size = 0, body = "";
    try {
      while (true) {
        const {done, value} = await reader.read();
        if (done) break;
        size += value.byteLength;
        if (size > 32768) {
          await reader.cancel();
          return reply({status: "UNAVAILABLE"}, 503);
        }
        body += decoder.decode(value, {stream: true});
      }
      body += decoder.decode();
    } finally { reader.releaseLock(); }
    const value = JSON.parse(body);
    const observed = new Date();
    const day = observed.toISOString().slice(0, 10);
    const used = count(value.apiRequests), limit = count(value.dailyRateLimit);
    const counterDay = value.apiRequestsDate;
    if (observed.getTime() >= Date.parse(expires) || new Date(started).toISOString().slice(0, 10) !== day
        || !validDay(counterDay) || counterDay > day || !Number.isFinite(used) || !Number.isFinite(limit)) {
      return reply({status: "UNAVAILABLE"}, 503);
    }
    return reply({
      status: "ACCOUNT_QUOTA_OBSERVED", observed_at: observed.toISOString(),
      counter_day: counterDay, used, limit,
      remaining: Math.max(0, Math.min(20, limit) - (counterDay === day ? used : 0)),
      provider_data_requests: 0,
    }, 200);
  } catch {
    return reply({status: "UNAVAILABLE"}, 503);
  }
});
