# P02 integrated actual tick/audit/full health consumer — TEST only

Main 3381cc1ec49d9b9869eaba8ba2333c14fa483d9f; #148 exact draft
4947610b5cf56af4f68a56fecd1a1753f8797088 and #133 draft
dbde7c838108fe1bf78983f0be6481f27904f115.
PASS_P02_CANONICAL_TICK_AUDIT_FULL_HEALTH.
34 ledger-pinned canonical artifacts, exact reservation/finalizers/route,
15 pinned catalog functions, three exact P07 anchored catalog patches.
Actual generic receipt binder with proposed exclusive route predicates,
actual parser, occurrence queue, validity, monitor proof (not a mock).
Synthetic application relations/HTTP, unrelated dispatch branches empty;
cron/vault inputs synthetic, network and legacy global archive write
stubs explicitly fail closed. No actual vault reads or provider calls.

Tick: empty pending, three ready pages, atomic rollback, pending replay,
delayed fourth page HTTP 503, terminal PARTIAL 60 facts/61 receipts/
one failed attempt/three retrieval events, zero global archive rows.
Legacy SKIPPED fixture still uses unchanged legacy archive branch,
event-bound terminal batch excluded.
Full audit: 61/61 valid bindings, one failure, zero source finalization gaps.
Full nine-source health consumer: ETFIQ PARTIAL/ATTENTION with date
from bound proof, corrupted disposition EVIDENCE_GAP/DEGRADED and null
date; audit retains 61 receipts with zero valid bindings and one gap.
Corruption probe rolled back. Legacy FAILED without receipts also
correctly remains EVIDENCE_GAP, without invalidating 61 new bindings.
First integrated invocation intentionally exposed this old fixture
inconsistency; corrected synthetic seed to SKIPPED and separately
asserted the missing-legacy-receipt gap. No application changes.
Final rollback and separate cleanup readback: 0 temp relations/functions,
durable retrieval absent, durable ETFIQ captures 0.

Baseline and patched definition pins checked before rebinding:
- tick 08348cf868d5cc65cd8eac65fb7e4a6632e85ee0c2965604bc5d40f0b92d7174
  -> ae466cdcd94ab411225dd988f7870bde8f5a2249dc24ded4c3d76315742e2115
- audit e9e39a2a8aceb0a28767224cb0b86f7a40d4f2cb78156c0e2ccd799010bdd687
  -> 9f8f4aaca4bb221421eaa9fef9fa890314192f4f6223bed7cc0ad202ae9a5e11
- health bcc86b3f4f182e2ef03b29f3952a67699e2908b1c01735d85ee7c85fcb34aee0
  -> d028fe1ae3b71960aef1566f52632c7d5a29d3ca328beb97775e2b20eb2ab3c6
Use 12 catalog pins in prior batch/legacy-route evidence; append these
three definitions with literal unique-anchor patches from exact #148.
Reproduce: prior actual legacy-route setup with additional dependencies
before canonical bundles; seed legacy row before reservation trigger;
load exact #148 batch_route_candidate in addition to five finalizer
candidates. Load patched full definitions, map cron.job / job_run_details
and vault.secrets / decrypted_secrets to synthetic health tables, remap
public, radar_runtime, radar_census_runtime, investment_os_internal, net
to pg_temp. BEGIN, UTC, ISO YMD, statement timeout 60s, execute parity,
ROLLBACK. Private catalog SQL not committed.

- tests/fixtures/p02_integration_tick_health_dependencies.sql: e05556dfc60d02d4f33029cba2702c4368c5fb66
- tests/fixtures/p02_integration_tick_health_seed.sql: f888b2a18c80aef2322ef7e5df6c1ef2f28bcbfe
- tests/fixtures/p02_integration_tick_health_parity.sql: fe52702e467a4e02f09c7e69dc208a801e1c9f89

Still TEST-only draft: no actual scheduler/network/other source ingestion,
durable installation or protected production activation. P07 admission
must bind these exact candidates. Evidence branch DO NOT MERGE.
Independent review NOT_PERFORMED.
