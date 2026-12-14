# P02 canonical batch and DR04/05 regression — 2026-12-14

TEST only; generated evidence branch, DO NOT MERGE bundled source copies.
Main 3381cc1ec49d9b9869eaba8ba2333c14fa483d9f, exact-main CI 49348667206 8/8 PASS.
P02 #133 dbde7c838108fe1bf78983f0be6481f27904f115.
P07 #148 4947610b5cf56af4f68a56fecd1a1753f8797088.
34 canonical artifacts: prior 28 plus transport proof, receipt set,
failure scope/binder, audit and monitor. All source digests compared with
main ledger before bundling. Page/batch finalizer, reservation and attempt
writer are exact P07/P02 draft candidates, not admitted or deployed.
Actual queue/validity/parser/slot/attempt trigger catalog definitions,
temporary application relations, modeled actual attempt PK/FK/binding check,
empty unrelated scoped branch, synthetic HTTP, no provider calls.

PASS_P02_CANONICAL_FIVE_BATCH_OUTCOMES:

| Scenario | Batch | Silver | Receipts | Attempts | Events |
| --- | --- | ---: | ---: | ---: | ---: |
| Full | VERIFIED | 61 | 61 | 0 | 4 |
| FLOW invalid + stale SPY | PARTIAL | 38 | 61 | 23 | 4 |
| HTTP 503 SPY | PARTIAL | 60 | 61 | 1 | 3 |
| Expired missing responses | FAILED | 0 | 61 | 61 | 0 |
| All revoked/disabled | SKIPPED | 0 | 0 | 0 | 0 |

PASS_P02_CANONICAL_DR04_DR05_FULL_FLOW_PRICE_GAP:

| Scenario | Silver | Receipts | Attempts | DR04 | Strict DR05 | Operational |
| --- | ---: | ---: | ---: | --- | --- | --- |
| Full | 61 | 61 | 0 | FULL 83.125 | FULL 52.5 | OBSERVED_ALL_SECTORS |
| FLOW invalid only | 39 | 61 | 22 | FULL 83.125 | DATA_GAP | OBSERVED_ALL_SECTORS |
| PRICE invalid only | 28 | 61 | 33 | DATA_GAP | DATA_GAP | DATA_GAP |

Actual unchanged model functions and PILOT model specs; synthetic acceptance
values, not investment signals. Full test 25 distinct DR04 observation IDs,
88 valid DR05 lineage references, 11 tied sectors, independent price/flow
vintage, fixed-cutoff replay, pre-retrieval PIT. Full and gap tests verify
actual queue RESOLVED, page rollback/replay, batch rollback/replay and no
archive records. No full business snapshot, actual generic receipt trigger
routing, live acquisition, durable TEST or concurrent sessions exercised.

Private function pins (first five also in prior evidence):
- parse_etfiq_returns_v1 b68b86ab0f5a7f82d50b43edfacb5d6f3101fb266d8dcce62e7a23171104ba05
- parse_etfiq_flows_v1 c83e9b4bad1a2fabf6524563125e309600397f83a74dd09c59adf6aa0179808e
- decision_radar_warsaw_slot_v1 1476bee741c24d7314b3af983507b2b03a10f1167c29472299d80ca03e8caf52
- decision_radar_global_input_valid_v1 b31cdbc9971504447e9bde317f904122e52cfa8e92f51a5b99a0753e7cccb0d6
- decision_radar_occurrence_queue_v1 11d5d763a5cf035341c9702cda1e23f95f90aa9fd7c27e2d232b734351503e25
- bind_attempt_archive_identity_v1 d51d114d050877e562e60cbe142a6bffe7d28faaa5ed65a8e434617d9946b7bb
- market_piecewise_score_v1 46b451ef0dc502ab03d66d370887e0ea3fd134b53ae4628284eb8836d59276e2
- decision_radar_score_math_v1 5e0af5d8767b38e737156d5f8482e51bfacdcfd6d26527c44f13bb19dbbe724d
- decision_radar_market_strength_metrics_v1 9f0b32376e19f505828dcc49292cd8cefb69b182a949d4ed0915eafc2fd2bfaf
- decision_radar_sector_rotation_v1 de976771a9caa5c10471072f2c2d99c3b5d01be1ea42f328a180a787ced3c1fd
- decision_radar_operational_sector_rotation_v1 30aa9b03ceaba22ebf66b7c0c3dffa67c10bf4b95eca25ee40552f951d190708
- DR04 0.3 PILOT definition ecb19f6eba6b6c419d2dab687f46cd6cfe0eeb48459eccea98eda1d06f46ac9b
- DR05 0.2 PILOT definition 789b17a90e3d089986e21586294aac18291bacf6b29b8a6b25116ca036795215

Reproduce: BEGIN; UTC, ISO YMD, 60s statement timeout; batch dependency
fixture; for Gold only add Gold dependency fixture and exact catalog PILOT
specs. Load schema, runtime and batch audit bundles in order with namespaces
rebound to pg_temp; load verified catalog function definitions in listed
order (last five for Gold only); append original #133 reservation and #148
capture_reserved_trusted, finalize_page, finalize_transport_failure,
page_failure_attempt, finalize_batch candidate SQL rebound to pg_temp.
Attach exact test trigger setup. Run saved batch or Gold scenarios with
separate savepoints; ROLLBACK. Private catalog SQL/specs not committed.

Artifacts:
- tests/fixtures/p02_integration_batch_audit_bundle.json: 10aa630f4f57c93b4c10ce30c5bf02e1262e185e
- tests/fixtures/p02_integration_batch_dependencies.sql: 2e955259caa6e375726b8408a167a5763d3a099f
- tests/fixtures/p02_integration_batch_trigger_setup.sql: 0c81044c899c9bcd9fd7c03efa06dd7176c91eaf
- tests/fixtures/p02_integration_batch_scenarios.sql: c23757964f2ac8ed64a154bba62be18318b777f1
- tests/fixtures/p02_integration_gold_scenarios.sql: bf990e407b661bae8ed25b5e6859a0d3574b152a
- tests/fixtures/p02_integration_gold_dependencies.sql: 4d70c92bfa7046ea7c53509514d10f4d8774ecbe
Cleanup: temporary relations=0, temporary functions=0, durable retrieval
table absent, durable ETFIQ captures=0. No durable TEST or PROD changes.
Remaining: admit P07 candidates, exact receipt trigger/routing, actual
concurrent sessions, live/durable TEST, protected CD. No Gold method,
rights, schedule or production edits. Independent review NOT_PERFORMED.
