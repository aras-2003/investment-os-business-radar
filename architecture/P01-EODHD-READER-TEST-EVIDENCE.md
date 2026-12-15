# P01 — hosted retained-reader integration evidence

Date: 2026-12-13. Actual application SQL from commit
2e134f5287e2830ca0446e2144bdfcb95611c618, with only schema qualifiers mapped into
two transaction-local isolated test schemas. No live source requests.

| Control | Result |
| --- | --- |
| Real retained source bodies / matching vintage receipts | 5 / 10 |
| Actual verified facts compared | 2518 |
| Exact paired session rows (both-way EXCEPT ALL including lineage) | 1259 / 1259 |
| Duplicate rows after temporary unique-key replay | 0 |
| Replay, receipt cutoff, future cutoff, unknown symbol, null scope, client ACL | PASS |
| Revoked series and tampered original body (other windows preserved) | PASS |
| Rollback, both isolated schemas absent | PASS |

Existing production MED04 vintage reader, MED05 retained-window reader and
session calendar were reproduced in the hosted test transaction alongside the
three candidate functions. The five historical approved source windows and
their corresponding facts were scoped to the rehearsal. Production rows and
private legacy function bodies are not included in this repository.

The separate synthetic dependency and parity fixtures ran in disposable schemas
on hosted TEST (PASS, rollback clean). They cover positive value parity,
PIT, unknown symbol, ACL, revoked series/candidate, mismatched currency and
ambiguous receipts. These dependencies are test doubles, not deployable objects.

Reader artifact SHA-256:
4521217fcb8903059d63b147f7edda4ddd51e626c0ed72dcaf0ed5c9e3e2aa72

Synthetic dependency SHA-256:
c722d0e42b14b50bffde0614351cc3407ae4ac045944d315af4359316fb07c31

Synthetic test SHA-256:
5233cef21c9b93750e0b587320952796a9f53562d4797ce0663f22826be512c0

Prior exact-head CI 49144376814: readability PASS; SQL-static and
quality-matrix FAIL (admission outstanding), aggregate FAIL. A passing
existing PostgreSQL integration job does not mean these unregistered fixtures
were executed by CI.

## Remaining gates

P07 assigns registry IDs and admits execution profiles without changing source
rights or bypassing common quality gates. The actual target TEST lacks legacy
EODHD tables and reader dependencies and the shared Bronze capture scope does
not admit EODHD. Install the approved dependency closure and integrate shared
capture plus canonical Silver persistence before production qualification.
The temporary unique-key test is not a test of the final durable writer.
Three other approved listings lack an exact original retained window in this
MED05 scope; do not infer original body lineage. US and OHLV remain outside
approved publication scope. No scheduler or production changes.
