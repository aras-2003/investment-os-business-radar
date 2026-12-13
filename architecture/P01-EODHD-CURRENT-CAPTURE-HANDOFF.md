# P01 — current capture integration handoff

Observed deployed preflight v20 and capture transport v17, 2026-12-13.
Existing worker consumes its one-use ticket, reserves two calls in the single
20-call UTC ledger, checks listing identity, fetches an exact daily EOD window,
applies calendar, reviewed moves and adjustment policies, then calls existing
atomic ingestion RPC. The EOD HTTP response currently passes through r.json();
the original bytes are not retained by this normal route.

## Required narrow route change (P07 admission)

1. Retain the successful EOD response's exact decoded HTTP entity bytes before
   JSON parsing, calculate SHA-256, record retrieval immediately after receipt.
   No second fetch. Keep all existing error/timeout, identity, quota, reviewed
   move and adjustment gates. Preserve the existing transport access controls.
2. Bind one trusted existing execution/ticket and its reservation to the exact
   listing, HTTP status, window, retrieval time and shared capture identity.
   Proposed EODHD_CURRENT_EOD_V1 is not yet admitted. Canonical URL strips only
   the api_token, includes from/to/period/order/fmt; do not log secret URL.
   Verify retention authority before persisting full bodies.
3. Run br_silver_eodhd_prepare_current_v1 against the actual admitted capture
   and existing captureSeries selection. Both exact close series are mandatory.
   A rejected or partial selection must not publish the new pair.
4. Call existing atomic ingestion qualification only from the trusted route,
   with exact validated series and retrieval timestamp. Preserve all independent
   price anchor, adjustment and quality checks. Verify receipt hashes, exact
   instrument, dates, currency, revision and canonical facts after commit.
5. For WRITTEN, append source-bound receipt links. For NO_CHANGE, the old receipt
   revision and original availability remain immutable: record the new request
   separately as replay evidence, not as a new price vintage and not as a
   fabricated new receipt retrieval. Historical one-request/one-revision binder
   is not a suitable fresh replay ledger.
6. Coordinate shared registry, capture scope, dependency installation, route and
   protected package through P07. Test fresh worker execution on TEST using
   approved quota only after admission. No parallel scheduler, retries or new
   provider entitlement. No production writes outside protected exact-main CD.

## Rehearsal

Decoder and preparation gate passed hosted TEST with five original retained
EOD bodies, production calendar and ingestion-plan functions and independently
reconstructed canonical selection. 1259 paired sessions / 2518 values, all 10
digests equal. Simulated capture identities, URL and recorded_at are not original
transport evidence. Synthetic tests reject partial, extra, altered and revoked
selection, PIT cutoff, wrong symbol and tampered byte payload; ACL and rollback
PASS. Current live publication and fresh durable receipt are not accepted.

## Capacity

Read-only 2026-12-13 measurement: existing database 122,033,843 bytes; retained
legacy successful payloads 81 bodies, 2,318,783 logical bytes, max 31,290 bytes.
Eight daily rolling full bodies at observed max would add approximately
250 KB/day before compression/indexes, or 91 MB/year if never deduplicated.
Do not enable unlimited retention; use existing approved policy and capacity
guard. Identical bytes deduplicated by shared profile/hash do not erase request
identity. No new retention period approved by this proposal.

## Observed operating status

6/6 ETF current, 12 verified historical ETF refresh logs, GPW CLD/DIG due and
read-only GPW plan CANDIDATE_PLAN_READY, dispatch_enabled false.
Local quota 0/20 reserved at read; provider account quota not independently
verified. No requests or quota reservations made in this work.
