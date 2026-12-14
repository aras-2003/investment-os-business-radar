# P02 standalone local concurrency qualification

Owner partial GO: source-local tests and DR04/05, no common runtime change.
Candidate f9faecaf4dd9f5e3b60e74f49a274c6d2c3474c4; baseline 03ab7a2039c201f2a375654932e1a5508e610882.

## Independent runner

Existing probe previously required a pre-seeded database and P07 coordination.
Now the source-local fixture and runner create disposable PostgreSQL 17
databases, use the existing probe and exact candidate writer and receipt
binder, and execute commit and rollback scenarios on fresh databases.
The container has network none, no host ports, no data mounts or credentials.
Uses an already installed postgres:17.12-bookworm image; never pulls
or runs against the project's databases. No common CI workflow change.

From checkout of the exact candidate:

```bash
bash tests/fixtures/run_etfiq_concurrency_local.sh
```

The existing probe requires actual overlapping sessions and advisory wait.
It verifies three canonical observations, three receipts, three resolved
synthetic queue entries and no duplicate canonical keys.
A commit must result in B replaying with zero insertions.
A rollback must result in B writing all three rows.

## Actual verification

Exact seed, candidate functions and shared minimal fixture definitions
were exercised in hosted TEST within a single temporary-only transaction,
namespace rebound to pg_temp and advisory key isolated from runtime.
Synthetic queue and validity predicate deliberately model the required
minimal contracts; they are not the deployed queue or Gold predicate.
One savepoint forced rollback after writing three observations and receipts.
The subsequent call returned RECORDED, inserted=3, saved=3, receipts=3;
replay returned ALREADY_RECORDED, inserted=0, receipts=3.
Final counts 3 observations / 3 receipts / 3 synthetic resolved.
Independent cleanup readback: 0 temporary tables, 0 temporary functions,
0 durable ETFIQ captures. No persistent TEST or PROD writes.

Sequential fixture qualification PASS. Two-session Docker execution
NOT_TESTED: current local environment lacks PostgreSQL and Docker, and
package index fetch failed DNS resolution. No test claim for real
contention, shared guard or finalizer. Runner uses synthetic transport
digest and mock dependency contracts; no source request or Gold changes.
Actual integrated concurrency against the admitted P07 contract remains
a distinct mandatory gate.

CI for candidate f9faecaf4dd9f5e3b60e74f49a274c6d2c3474c4: 49176772697 in progress at readback;
no full CI PASS asserted. Existing source-local DR04/05 regression
and 512-target benchmark evidence retained without repetition.
No shared files, scheduler, rights, shared DDL, production or release
authorization changes. Independent review NOT_PERFORMED.

## Subsequent owner workstation execution

Status supersedes NOT_TESTED for the standalone source-local probe only.
Owner ran the requested branch checkout and Docker commands and supplied
terminal output confirming PostgreSQL image digest
`sha256:1eff563f6c868b9b433566e9f3cf6e5c79fbd3b95bf70ec7277d376cdbfc50d7`.

```text
PASS: observed overlapping sessions, serialized writer, commit recovery, exact counts
PASS: observed overlapping sessions, serialized writer, rollback recovery, exact counts
PASS: standalone source-local concurrency test (synthetic dependency contracts)
```

Local two-session contention PASS (owner-supplied terminal evidence).
The probe checks observed advisory lock wait, commit replay zero inserts,
rollback recovery three inserts, and exactly three observations, receipts
and resolved synthetic queue entries without duplicate canonical keys.
Workstation git SHA and raw session logs were not separately captured;
no claim of independently witnessed execution or full shared runtime parity.
No shared runtime or production changes.

P07 coordination subsequently granted integrated DR04/05 TEST parity GO
against PR #148 (issue #96 comment 7682415014). The shared-contract
concurrency, admission, actual transport, durable TEST and release gates
remain distinct. Do not equate this local result with those gates.
