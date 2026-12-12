# Incremental Bronze migration

## Execution contract

Migrate an existing source family in bounded, reversible units. Do not copy entire
production tables, create a second scheduler or migrate Silver/Gold scoring as a
side effect. Reuse existing storage and receipts where compatible. A pilot is not
a production release. Public code contains no deployment secrets, actual portfolio,
provider payloads or private source configuration.

Sequence: Bronze acquisition/transport/evidence; Silver parse and qualification;
Gold consolidation; orchestration evolves at each step; publication and verified
cleanup last. One source family at a time; first NBP paired transport. After the
transport atom, move bounded request dispatch and receipt handling, then prove
equivalence of the whole worker and its handoff. No new requests or quotas in CI.

## BR-B-NBP-01 — response transport classification

An atomic extraction of the existing NBP worker's two checks: pending response
within ten minutes, followed by HTTP status/timeout/error validation. Keep the
existing source approval, two-request policy, parsing, receipt, occurrence and
archive code unchanged. The source worker remains the sole production owner.

| Gate | Acceptance |
| --- | --- |
| Source contract | Registered process, one pure deterministic function, explicit inputs |
| Static CI | SQL parser, canonical style, LOC, no hidden writes, secret scan |
| Deployment rehearsal | Apply the exact artifact to an isolated PostgreSQL with restricted ACL |
| Parity | Zero mismatches against the original two predicates over a synthetic input grid |
| Staging | Apply the exact CI-reviewed artifact to existing isolated test environment; readback and same parity test |
| Production | Separate integration/cutover review, worker precondition fingerprint, existing source authorization and schedule preserved, rollback and natural-run proof |

This first atom does not migrate the entire NBP worker. No production function,
source or scheduler is changed. The only approved application artifact in the
bootstrap is this narrowly scoped pilot; general release remains blocked.

Rollback of the unconnected pilot: drop only the exact function signature after
checking dependency absence. Never drop the shared schema or cascade. Existing
production worker needs no rollback because it is not connected.

Next: finish Bronze for NBP, then other source families based on actual dependency
inventory. Do not advance to Silver until Bronze acceptance is evidenced or an
explicitly approved exception is documented.

## BR-B-NBP-02 — dispatch intent

Read-only extraction of the existing worker's dispatch decision after earlier
pending/finalization handling and advisory lock. Approval, smoke precedence,
slot deduplication, daily cap, due eligibility: same ordering as legacy. Request
outputs are intents, never claims that HTTP has been sent. Non-null valid inputs
match the existing rule; invalid input is fail-closed. No new source or calls.

Acceptance: 128 synthetic combinations against procedural oracle, six null
cases and one negative count, immutable/strict/invoker ACL test. Preserve actual
legacy selection of due occurrence, Warsaw date, lock, count and atomic log
reservation in later integration. No worker cutover or production release.

## BR-B-NBP-03A — response fingerprint

Extract the legacy MD5 of each decoded HTTP response text. Do not normalize,
trim, parse, persist or fetch content in this atom. Preserve null versus empty
and HTML/API lineage separately. MD5 is legacy equality evidence, not proof of
authenticity or collision-resistant integrity. Test twelve independently computed
UTF8 vectors (including null, whitespace, Unicode, and 64 KiB text) in 144 paired
cases, ACL, and prior atom regression. The existing worker is not connected.

## BR-B-NBP-03B — request adapter and retention boundary (not admitted)

The existing pg_net worker queues two GET requests with 15-second timeouts and
records their IDs within a transaction. The extension sends only after commit;
responses are transient. Preserve the existing authorized targets, locks,
quota, smoke ordering and transaction boundary. Do not add independent retry or
new scheduler. No new persistent payload storage until rights, size and replay
needs are assessed. The current pure profile cannot execute HTTP or writes.
A separate reviewed SDLC qualification is required for a bounded side-effect
profile: exact dependency and ACL, synthetic transport stub, duplicate prevention,
rollback before commit, failure between requests, log reservation and recovery.
No live fetch or profile expansion in 03A. Full NBP-03 remains open until 03B
is qualified and integrated. No progression to NBP-04 on a partial PASS.

## BR-B-NBP-03C — completed response evidence

Deliver typed status, distinct role-specific IDs, explicit ordered timestamps,
HTTP statuses and existing fingerprints for a completed pair. Reject pending
or malformed identity inputs by returning zero rows. Failure evidence retains
available hashes without claiming source success. No raw bodies or data writes.
Compose with the existing transport classifier in the integration fixture.
This functional slice can be promoted to TEST independently of the blocked
network admission. NBP-03B managed boundary and NBP-04 persistence remain open.

## BR-B-NBP-04 candidate — functional DUE lifecycle

Compose the four deployed atoms and existing dispatch/authority candidates.
Finish one pending DUE attempt under the existing advisory and row lock. Read
response rows, classify, build constrained evidence, call the existing NBP
parser and qualified ingest/failure interfaces, and update the existing log
within one transaction. Explicit as-of; no new HTTP, scheduler or raw retention.
Caller owns oldest-pending selection and archive priority. Existing smoke branch
remains with the legacy worker; this candidate refuses SMOKE. Unexpected ingest
or receipt errors propagate and roll back rather than becoming false success.

One fresh disposable database in the existing CI runner exercises the complete
DUE path using real candidate code, a reformatted legacy parser dependency,
and synthetic network/receipt/occurrence dependencies. Success, pending,
timeout, mismatch, stale date, revoked approval, already resolved occurrence,
replay, and failure after receipt creation are tested. Actual Silver receipt
qualification, production parser parity, smoke/archival orchestration, live
transport and security admission remain open. No application ledger entry or
release-policy change. This is a functional integration candidate, not an
admitted NBP-04 migration or production cutover.

### Receipt time boundary

The completion candidate reads the exact successful receipt's persisted timestamp
before checking occurrence resolution. It uses the later of explicit as-of and
receipt time for the post-write check and final log timestamp. The offline fixture
models receipt visibility after the initial as-of; no early resolution or orphan
receipt is accepted. Actual receipt trigger and private target parity remain
required before cutover. No deployment or release-policy change.

## BR-B-NBP-05 — worker orchestration candidate

One invoker entry point uses the existing worker lock and prioritizes archival
handoff, oldest pending response, then authorized dispatch. DUE and SMOKE
completion are separate; smoke reads a matching verified observation and never
writes canonical facts or receipts. Archive reuses the existing Gold snapshot
and retry interfaces, verifies exactly ten model results, rolls back incomplete
archive/attempt writes, and retains the existing three-attempt cap. No Gold
formula or scheduler changes. Known existing-value or metadata conflicts
produce a targeted failed receipt; other writer faults propagate and roll back.
Synthetic CI uses explicit archive/attempt interface doubles; no real Gold
calculation is certified. Private TEST integration, application ledger admission
and exact-main deployment/rollback are separate gates; no production cutover.
