# BLS Employment Situation migration

Status: source authorization reconciled; offline parser candidate, not an
application migration or live data pipeline.

## Scope

One official BLS API v1 JSON response contains the two public series
CES0000000001 and LNS14000000. Preserve the existing legacy source label and
private authorization mapping; the API is already separately qualified for the
bounded current-snapshot use case. No new endpoint, series, requests, source
rights or schedules are authorized by this change.

The candidate preserves the existing parser checks and seven-output shape:
three payroll levels, three same-response month-on-month changes and latest
unemployment rate. Public fixtures use synthetic dates, values and output
labels. The production mapping and original deployed fingerprint remain private.
Treat snapshots as first-observed, not certified original-release vintage.

## Delivery sequence

1. Reconcile source rights, existing worker, parser, schedule and receipt boundary.
2. Execute the current-snapshot parser offline and test positive and negative cases.
3. Qualify request capture and persistence against existing shared runtime contracts.
4. Compose the full source flow in TEST, including replay, no duplicate writes,
   same-release conflicts, bounded retries, release identity and rollback.
5. Establish release evidence and scope-specific deployment readiness.
6. Merge exact candidate to main and obtain production authorization under
   RELEASE-POLICY.md; deploy the reviewed artifact, verify natural execution,
   and retire only superseded BLS logic.

## Acceptance and non-goals

The first candidate exercises actual PostgreSQL parsing, not an HTTP or
canonical writer. CI must show seven exact synthetic observations, deterministic
replay, twelve rejected malformed responses and denied API role execution.
The candidate is intentionally excluded from the deployable migration ledger.
No new scheduler, shared worker rewrite, production DDL, or live requests.
Do not advance to source cutover without qualified transport, persistence,
actual TEST parity, main CI, rollback and explicit production approval.

## BR-BLS-04/05 candidate: completion lifecycle

Compose the existing parser with one completed request and three due series.
The offline fixture binds the request ID, response timestamp and content hash;
rejects unavailable responses, incomplete or revoked scope and expired
release windows; and writes seven facts plus three receipts in a transaction.
It exercises pending response, duplicate replay, same-release conflict,
first-observed lineage, failure after fact insertion and new-release revisions.
The candidate deliberately models the existing writer/occurrence interfaces
with synthetic tables; it is not the canonical writer or production code.
The dispatch/transport boundary, actual TEST schema parity, archival handoff
and exact-main production promotion remain unqualified. No live request,
new production table, scheduler, or release-policy change.
