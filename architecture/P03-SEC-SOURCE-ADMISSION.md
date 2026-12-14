# P03 SEC daily index — source admission candidate
Status: OPEN / transport HOLD. Evidence only; no runtime rights or activation.

## Official source and permitted use
- SEC Accessing EDGAR Data (reviewed 2026-11-20):
  https://www.sec.gov/search-filings/edgar-search-assistance/accessing-edgar-data
- SEC Webmaster FAQ:
  https://www.sec.gov/about/webmaster-frequently-asked-questions
- API alternative:
  https://www.sec.gov/search-filings/edgar-application-programming-interfaces
- Daily master index: https://www.sec.gov/Archives/edgar/daily-index/
- Cost: zero. Official public filing metadata; declared User-Agent and contact,
  efficient scoped requests, aggregate SEC Fair Access maximum 10 requests/second.
- Preserve stricter existing runtime cap 2/day (New York), 3/date, 12h cooldown,
  04:00 ET start and 10-minute settlement expiry. Respect 403/429; no IP/proxy rotation
  or retry intended to circumvent denial. Source approval is not transport clearance.

## Current evidence
PROD read-only preflight 2026-12-14 23:54 UTC: scheduler job 3 active,
288/288 scheduler invocations successful in 24h; runtime config disabled,
contact configured; six HTTP 403, one verified HTTP 200, no pending request.
Latest verified automated index 2026-11-30; latest legacy index check 2026-12-04.
49 qualified CIKs; no exact Daily Index candidate found in market_source_candidates.
Exact CI 1226 8/8; offline composed concurrency 5/5; hosted actual-writer
sequential rollback PASS. Provider reachability from approved runtime UNVERIFIED.

## Minimal release decision
1. Keep disabled. Obtain existing denial message and accurate outbound IP from
   authorized platform metadata; contact webmaster@sec.gov per official FAQ.
   No unsolicited provider request; no contacting SEC without owner authorization.
2. Complete exact source registration and explicit retention allocation.
   Other approved SEC profiles do not imply authority for this profile.
3. Reuse existing scheduler and qualified three atoms; bind current dispatch
   identity, response proof, scope snapshot, legacy writer and atomic settlement.
   Preserve failure/hold semantics and historical checks. No content scraping.
4. Only after transport clearance and owner approval, bounded live validation
   through the existing authorized channel. Stop on denial; record outcome.
5. Full Index and Submissions API are official but different contracts, not
   bypass routes. No implementation unless primary route is infeasible and
   separately qualified. Daily filing date is not exact publication timestamp;
   first observed availability must retain retrieval provenance. Later SEC
   corrections may not be reflected in historical daily indexes; disclose
   limitation rather than silently claim current completeness.

No PROD writes, source calls, new scheduler, or paid provider.
