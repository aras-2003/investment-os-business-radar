# ETFIQ runtime acceptance — receipt namespace and catalog preflight

Refs #218 and #96. TEST-only supplemental acceptance, no installation.
Baseline public main a1fbda8430bdb5f4615160b45a291131e5d6b085.
All 41 source inputs admitted TEST_ONLY; exact main CI 49389720049 8/8.

## Read-only catalog check

Existing tick/audit/health baselines and all 12 patch anchors (2+7+3)
still match previous isolated hosted evidence. Replacement digests:
- tick ae466cdcd94ab411225dd988f7870bde8f5a2249dc24ded4c3d76315742e2115
- audit 9f8f4aaca4bb221421eaa9fef9fa890314192f4f6223bed7cc0ad202ae9a5e11
- health d028fe1ae3b71960aef1566f52632c7d5a29d3ca328beb97775e2b20eb2ab3c6

No private function text exported or executed. Existing generic receipt
trigger excludes NBP and BLS namespaces; candidate additionally excludes
ETFIQ page namespace, with two disjoint strict binders chosen by presence
of the transport failure marker, not receipt status. Preserve all prior
route predicates. A malformed page namespace must fail closed, not fall
back to the generic binder. No grants or permission changes.

Hosted TEST temporary trace rehearsal PASS: 7 legacy cases unchanged,
5 ETFIQ cases routed exclusively, zero duplicate routes and zero residue.
This verified predicates, not full actual legacy binder execution.

This PR adds a supplemental CI fixture to the exact admitted composed
route runner, testing actual strict binder rejection for malformed
namespace and proving non-ETFIQ rows are not touched by the ETFIQ binders.
The separate hosted trace rehearsal covers legacy predicate routing. Existing
registered migration bytes and pinned parity fixture unchanged.
New CI result required; independent review NOT_PERFORMED.

## Durable TEST dependency gap

Current TEST lacks six of eleven catalog functions (two parsers, four
score/rotation functions), attempt archive binding differs, and retrieval
relation is absent. PROD 11/11 function and 2/2 PILOT model pins match.
Do not clone an entire PROD database or overwrite unrelated TEST objects.
Build affected closure from reviewed private baseline + registered
migrations; use dedicated isolated verification and scoped protected
deployment. Exact trigger and tick/monitor changes belong to one
atomic activation; legacy pending work must be drained before cutover.
No scheduler change, Gold methodology change, live network, or PROD.

ETFIQ is currently preflight-only in protected package CD; no deploy
admission or first activation authorization. Package and rollback
qualification, full real-scope/10-minute acceptance and durable TEST
remain open in #218.
