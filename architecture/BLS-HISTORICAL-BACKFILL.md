# BLS historical backfill v1 — isolated research candidate

Owner-approved scope: one-time BLS API v1 historical capture, two official
seasonally adjusted series, January 2000 through November 2026. Preserve
existing current-release approval and natural scheduler unchanged. This
candidate is offline only; it is not an admitted application migration,
source registry change, production executor or authorization to write PROD.

## Source and budget

- Official endpoint: https://api.bls.gov/publicAPI/v1/timeseries/data/
- Series: CES0000000001 (thousands of persons), LNS14000000 (percent).
- API limits: https://www.bls.gov/developers/api_FAQs.htm
- Signature: https://www.bls.gov/developers/api_signature.htm
- Terms: https://www.bls.gov/developers/termsOfService.htm
- Three POST request bodies: 1999–2008, 2008–2017, 2017–2026.
  One overlapping year per adjacent window detects revision inconsistency;
  December 1999 is required to calculate January 2000 change.
- One capture per window, no retries without a separately recorded decision;
  no credentials, no live requests in CI.

## Data boundary

Bronze: retain exact actual response bytes, capture timestamps, SHA256 and
request identity in the authorized private evidence store until the shared
Bronze table is admitted on PROD. Silver: offline normalize exact monthly
coverage and reconcile overlaps; derive changes from consecutive levels.
Expected 323 months × three series = 969 observations. Mark all outputs
LATEST_VINTAGE_RESEARCH_ONLY, never original release vintages. Capture time
must be actual, not backdated. No canonical receipts or occurrences; no
Gold recalculation or point-in-time model promotion. Preserve existing
observations unchanged. Current source approval explicitly limits API to
latest snapshots and registered release windows; separate reviewed historical
scope required before live capture. User approval does not bypass runtime
source and egress gates.

## Acceptance

1. Synthetic CI: exact plan, full coverage, identical overlap, deterministic
   replay, gap/conflict/invalid value/status/duplicate/timestamp rejection.
2. Actual TEST capture: exact authorized three request bodies, response
   evidence and all 969 normalized observations; no secret or public payload.
3. Production: reuse existing shared Bronze/Silver contracts when admitted.
   No duplicate table or scheduler; isolate latest vintage from PIT, retain
   exact lineage and read-only review. Explicit exact-main protected release
   and separate data operation required. No manual PROD DDL or data load.
