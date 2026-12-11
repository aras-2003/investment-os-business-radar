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
