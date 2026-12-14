# P02 — corrected P07 audit cutoff end-to-end regression

Hosted isolated TEST PASS_P02_CUTOFF_END_TO_END.
Exact main af2a3f2666888323b52d88fe7bf7286f9f479e2f.
P02 input eebcdbff8c871e3ff3aa65ae87da71c11c70b57d, P07 exact 358dd97a4a9e4484fcfe7a9f5fc364425e256832.
P07 had identified pre-dispatch PENDING and future page terminal state
visible at an earlier explicit cutoff. Corrected audit SQL is loaded
from the exact P07 candidate, not an earlier copy. Four admitted read
validators loaded from main application paths.

| Scenario | Valid bindings | Facts | Audit boundary |
| --- | ---: | ---: | --- |
| Empty pending | 0/0 | 0 | PENDING at dispatch |
| Partial pending | 60/60 | 60 | PENDING at latest page completion |
| Full | 61/61 | 61 | Valid at batch finalization |
| FLOW gap | 61/61 | 39 | Valid at batch finalization |
| PRICE gap | 61/61 | 28 | Valid at batch finalization |
| Delayed SPY 503 | 61/61 | 60 | Valid at batch finalization |

Each case rejects dispatch minus one microsecond, NULL and infinity.
Five cases with terminal pages reject latest page finish minus one
microsecond; monitor returns EVIDENCE_GAP and empty receipt IDs.
All six accept their correct exact boundary. No historical state
reconstruction claimed: conservative rejection if future state exists.
Three terminal tick scenarios preserve DR04/05, audit and full health
including corrupt disposition rejection and rollback. Mixed case
preserves DR05 FULL, no SPY fact, PARTIAL health; mixed DR04 score
not independently asserted.

Reproduce the admitted-validator harness with exact P07 corrected
audit candidate and updated audit parity. Actual existing tick/worker
audit/full health catalog SHA and anchors verified before rebind.
Use earlier pending prefixes and pending monitor assertions; full,
FLOW and PRICE tick + updated P07 audit + prior Gold/audit/health
assertions; mixed exact direct route + admitted mixed assertions.
Append tests/fixtures/p02_g2_audit_cutoff_end_to_end.sql after each
case before rollback to its savepoint. Final outer rollback.
Actual deployed parser/queue/slot/validity/attempt/classifier/Gold
definitions read-only; synthetic HTTP, unrelated health deps empty,
mock readiness, synthetic cron/empty vault. Fail-closed network,
legacy archive and attempt stubs. No source requests or real cron/vault
access. Independent cleanup: 0 temp tables, functions, durable ETFIQ
captures. No production or shared runtime edits. No independent review.
Evidence pinned; later P07 head 74556a1 not certified by this test.

#127 remains open per P07 decision, despite prior 12/12 mapping.
Formal admission of writer/runtime, fresh exact CI, durable TEST,
actual transport, contention on admitted runtime and protected CD
remain open.
