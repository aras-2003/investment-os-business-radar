# P02 actual legacy receipt binder coexistence — TEST only

Main 3381cc1ec49d9b9869eaba8ba2333c14fa483d9f; exact #148 draft
4947610b5cf56af4f68a56fecd1a1753f8797088 and #133 draft
dbde7c838108fe1bf78983f0be6481f27904f115.
PASS_P02_ACTUAL_LEGACY_BINDER_AND_FIVE_CANONICAL_BATCHES.
34 ledger-pinned canonical artifacts, exact reservation/finalizer candidates,
actual legacy generic binder and actual dispatch/context/payload helpers,
12 catalog function pins in total. Isolated PostgreSQL transaction,
synthetic application tables/HTTP, unrelated dispatch branches empty.
Generic trigger retains NBP-PAIR and BLS-SINGLE exclusions, adds ETFIQ-PAGE
exclusion. Exact page and failure binder triggers are mutually exclusive.

- All five previously qualified new ETFIQ batch outcomes pass with the actual generic binder present.
- Legacy ETFIQ DUE failure with observed synthetic HTTP 503 still binds
  worker_receipt_provenance_v1, correct worker, run key and HTTP evidence.
- Manual receipt notes remain unchanged.
- Malformed ETFIQ-PAGE receipt rejected by canonical binder.
- Legacy fixture deliberately seeds an old unreserved dispatch with the
  reservation trigger disabled only in its temporary savepoint; no
  execution/event generated. Entire savepoint rolled back.
- No changes to private function bodies, no provider calls.
- Cleanup verified temp relations=0, temp functions=0, durable retrieval
  table absent, durable ETFIQ captures=0.

Reproduce with prior P02-CANONICAL-BATCH-GOLD-REHEARSAL-EVIDENCE.md
batch dependency and three canonical bundles; add new legacy dependency
fixture before loading functions. Load existing six pinned catalog functions,
then additional exact functions in dependency order:
- etfiq_price_kind_v1 7055833bf30293bd286f625d324ad7636d792b3ccde1183e4af7e02e33637e9a
- etfiq_scope_kind_v1 7f96a01b53df708afb7fcc8e26a6494a5ee6762999eebe43b897f7ab11e4490e
- worker_dispatch_v1 2c40d5452839390ff24a3112c4af123399df6ea345fc07b14545ee2f62be0d1e
- worker_receipt_context_v1 360982a15f930fce24791c8b965a2db38cb8b44d149254efa1552a511d1315bd
- require_worker_parsed_receipt_v1 43b57d476e8b42304eb2b75f0574f89d026a66d3e43bc6db2d51884b65fb7200
- bind_worker_receipt_v1 a4295f823f5e97de294a279440146151d8260e8bbc7348f498f48e4baa83895e
Rebind investment_os_internal, radar_runtime, radar_census_runtime, public,
net to pg_temp. Load same draft candidates, use new route setup instead of
previous fixture trigger setup, run existing five batch scenarios and new
legacy route parity fixture, rollback. Actual private definitions not committed.

- tests/fixtures/p02_integration_actual_legacy_route_dependencies.sql: e6f7e57c4c47a8c949965ce7b34ff29357535a9e
- tests/fixtures/p02_integration_actual_legacy_route_setup.sql: 344983c4dba7b0e1d120b73beca5761da3287e2b
- tests/fixtures/p02_integration_actual_legacy_route_parity.sql: f296d64e6ee098738905ee36b6edcada99132f12

Scope limitations: legacy failure branch and manual pass-through tested,
not every legacy source's successful path or actual NBP/BLS trigger bodies;
full tick/health/audit activation and durable TEST still open. P07 admission
must incorporate this evidence and exact generic trigger condition;
protected ETFIQ remains preflight only. Evidence branch DO NOT MERGE.
No production authorization, writes or routing changes. Independent review NOT_PERFORMED.
