// Account budget is shared with legacy and TEST. Never count purchased extras.
export function p01QuotaAllows(
  value: unknown, utcDate: string, needed: 1 | 2,
): boolean {
  const validDay = (v: unknown): v is string => {
    if (typeof v !== "string" || !/^\d{4}-\d{2}-\d{2}$/.test(v)) return false;
    const d = new Date(v + "T00:00:00Z");
    return Number.isFinite(d.getTime()) && d.toISOString().slice(0, 10) === v;
  };
  const count = (v: unknown): number => {
    if (typeof v === "string" && /^\d+$/.test(v)) v = Number(v);
    return typeof v === "number" && Number.isSafeInteger(v) && v >= 0 ? v : NaN;
  };
  if (!value || typeof value !== "object" || Array.isArray(value)
      || !validDay(utcDate) || (needed !== 1 && needed !== 2)) return false;
  const {apiRequests, apiRequestsDate, dailyRateLimit} = value as Record<string, unknown>;
  if (!validDay(apiRequestsDate) || apiRequestsDate > utcDate) return false;
  const used = count(apiRequests), limit = count(dailyRateLimit);
  if (!Number.isFinite(used) || !Number.isFinite(limit)) return false;
  // Provider resets its GMT counter lazily on the first metered request after midnight.
  const todayUsed = apiRequestsDate === utcDate ? used : 0;
  return Math.min(20, limit) - todayUsed >= needed;
}

export async function p01ProviderQuota(
  key: string, needed: 1 | 2, expectedDay: string,
  request: typeof fetch = fetch, clock: () => Date = () => new Date(),
): Promise<boolean> {
  try {
    if (!key || clock().toISOString().slice(0, 10) !== expectedDay) return false;
    const url = new URL("https://eodhd.com/api/user");
    url.searchParams.set("api_token", key);
    url.searchParams.set("fmt", "json");
    const response = await request(url, {
      method: "GET", headers: {Accept: "application/json"},
      redirect: "error", cache: "no-store", signal: AbortSignal.timeout(3000),
    });
    if (!response.ok || !response.body) {
      await response.body?.cancel();
      return false;
    }
    const reader = response.body.getReader();
    const decoder = new TextDecoder("utf-8", {fatal: true});
    let size = 0, body = "";
    try {
      while (true) {
        const {done, value} = await reader.read();
        if (done) break;
        size += value.byteLength;
        if (size > 32768) {
          await reader.cancel();
          return false;
        }
        body += decoder.decode(value, {stream: true});
      }
      body += decoder.decode();
    } finally {
      reader.releaseLock();
    }
    return clock().toISOString().slice(0, 10) === expectedDay
      && p01QuotaAllows(JSON.parse(body), expectedDay, needed);
  } catch {
    // No credential, provider account payload, URL, or thrown error leaves this helper.
    return false;
  }
}
