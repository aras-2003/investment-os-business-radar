# Treasury G2 finalizer v3 — protected inactive installation (P05)

Owner GO allows preparation independent of ETFIQ. Shared admission and deployment
serialization remain with P07; separate exact owner PROD approval required.
Install exactly BR-C-RETRIEVAL-01 and BR-C-SHARED-13, already merged TEST_ONLY.
Do not install ETFIQ execution v4, terminal guard, new source scope or new cron.
This package is intentionally **inactive**: existing tick calls v2 unchanged.

The release reuses Treasury Silver baseline checks (target catalog digests,
parser, known successful retained capture); verifies exact existing v2, tick v4,
capture adapter function bodies/ACL and target event catalog hash. Transaction
takes existing shared scheduler + Treasury locks, no pending executions.
Create-only event RLS/revoke and v3 private function; empty events at readback.
No historic receipts invented, no provider calls, no scheduler/route writes.

## Admission checklist for P07
1. Add TREASURY_FINALIZER_V3 and scope to the existing protected package allowlist,
   verifier/executor, resolver, protection checks and workflow, using the
   existing Treasury H15 path. No second workflow.
2. Run coordinated hosted TEST on actual compatible execution/capture schema
   with exact v2, tick v4, parser and capture adapter; derive expected event
   catalog from independent exact-DDL rollback rehearsal. Rendered package
   negative fingerprint, rollback, exact install, readback and replay denial.
   Existing G2 fixture remains the execution parity test. Attach source-local
   scripts.run_treasury_finalizer_v3_candidate.rehearse after the Gold release
   runner in the disposable Treasury core runner. This rehearsal upgrades only
   the synthetic execution ledger to v3 and exact tick v4 without calling it;
   derives catalog in rollback; verifies wrong hash rejection, rollback, exact
   commit/readback and replay denial, existing ledger and queue counts unchanged.
3. Separately admit exact tick successor (current v4, only replace the Treasury
   v2 call with v3). Preserve NBP/BLS branches, dispatch order, lock keys,
   scheduler job and ACL. Prove 3-route regression, natural slot and rollback
   via reviewed corrective commit. No generic caller-supplied event API.
4. Bind exact-main CI digest, private target evidence and owner authorization.
   First inactive installation then separately approved caller activation;
   no ETFIQ dependency. Do not retry unknown outcome.
5. Gold #141 remains separate; report generation must explicitly expose
   pre-v3 event absence and use recorded cutoff, not fabricated freshness.

No production execution or shared files changed in this proposal.

## Treasury-only caller successor: qualification evidence

Baseline exact main 8273b85df1bf56aac5010c360743bde58603c40d, tick v4
artifact SHA256 d3b256f41cbbec40f6ab19167a46608c24cd2bfa8a3b05eec0758a1353c50bd2.
P07 proposal: replace exactly one occurrence of
`br_control_finalize_execution_v2(pending.execution_id)` with v3, no other
changes to tick SQL. Result exact successor SHA256
`5b52577b33745e49e144c9dc1754396583988f44f649f302284d7ea37cabad8d`.
This is a proposed shared successor, not a separately installed tick.

Hosted TEST 14.12.2026 00:23 CET: source-local fixture
`tests/fixtures/treasury_finalizer_v3_tick_parity.sql` PASS on actual PostgreSQL,
using namespace-remapped Treasury parser/capture/ledger/event/v3 and derived
successor, remapped advisory lock keys to avoid shared TEST contention. NBP/BLS
finish and all dispatch functions are signature-compatible mocks, not actual
business logic. Treasury pending then success -> one event/one capture;
NBP/BLS pending selection, three dispatch priorities, IDLE PASS, zero outbound.
Independent rollback: zero residual schemas, actual event/v3 absent, pending 0.
P07 must assign successor migration/profile, run actual three-route regression,
concurrency/production-baseline guards and protected activation. No live HTTP,
shared routing change or PROD approval in this evidence.
