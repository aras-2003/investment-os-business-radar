# P07 G2 — batch settlement across transport outcomes

Status: TEST-only draft, not admitted or deployed.
Base main 8273b85df1bf56aac5010c360743bde58603c40d (8/8 CI).
Exact tested candidate 4d0336115a83d6ebfc2fed56a594fb833f03b593;
source-local #133 head 01b14ae83b2f0787b771baddf52e2d9b78ce2034
at evidence readback. Hosted TEST rollback transaction used actual
deployed parser, queue, slot, global validity and attempt archive trigger
definitions rebound to temporary dependencies; actual attempt FK/checks
and batch finalization check modeled. All HTTP responses synthetic.

PASS_P07_BATCH_ALL_OUTCOMES:

| Scenario | Batch | Scope | Receipts | Resolved | Attempts | Events | Archives |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Complete | VERIFIED | 61 | 61 | 61 | 0 | 4 | 0 |
| Missing FLOW and stale SPY | PARTIAL | 61 | 61 | 38 | 23 | 4 | 0 |
| All four requests expire | FAILED | 61 | 61 | 0 | 61 | 0 | 0 |
| SPY HTTP 503 | PARTIAL | 61 | 61 | 60 | 1 | 3 | 0 |
| All targets disabled after dispatch and deadline expires | SKIPPED | 61 | 0 | 0 | 0 | 0 | 0 |

Original dispatch/request union validated exactly, every original target
has a disposition, actual page receipt identity in existing attempts.
No fake response/capture evidence for failed transport. Pending request
before deadline leaves batch REQUESTED. Full/partial batch replay and
forced rollback, mixed transport failure rollback, expired page replay.
Use existing receipt_finalized_at; no new archive, table, queue or schedule.

Fixed remapped PL/pgSQL terminal reason variable and trigger ordering
(failure marker remains explicit after binding). Earlier failures rolled
back. Final readability correction strips two trailing spaces only;
no change to tested SQL semantics. SQL-static remains blocked on exact
procedural/clock qualifications; no waiver.

Open: actual runtime admission (including scoped receipt trigger exclusion
from legacy generic binder), explicit time semantics, legacy tick caller
and archive branch, audit/health page-to-batch mapping, exact DR04/05
regression, fresh transport, concurrent sessions and protected CD.
NO_ELIGIBLE_TARGETS before deadline stays pending; deadline test covers
all-ineligible settlement. Adapter-rejected mixed case, deferred multiple
vintages and real due slot boundaries require separate parity.
P02 may run integrated DR04/05 local TEST against this candidate;
P01 can prepare and test its own trusted finalizer independently. P07
retains sole shared runtime/registry/cutover ownership. No durable TEST
or PROD changes, rights expansion, or scheduler change.
Independent review NOT_PERFORMED.
