# P02 canonical integrated rehearsal — 2026-12-14

TEST only; generated evidence branch, DO NOT MERGE bundled source copies.
Main: 3381cc1ec49d9b9869eaba8ba2333c14fa483d9f; exact-main CI 49348667206 8/8 PASS.
P02 #133 candidate dbde7c838108fe1bf78983f0be6481f27904f115.
P07 #148 candidate 4947610b5cf56af4f68a56fecd1a1753f8797088.
28 canonical migration artifacts individually SHA256-checked against main ledger before bundling.
Schema v1..v8 Bronze, v1..v4 execution, retrieval and terminal guard.
Draft reservation blob 5b7078652d57b806065c57ba6c04c4b32f708876,
trusted capture dbaec7cc920e22ecffb9185735df0c5353042219,
page finalizer cccd8c80feaa7c47544a8fcb4503ac163217e0f6.
Original full fixture fed681e4b4a0ccc1e0dd2319471914218f0c89c2.
First full composition PASS with synthetic queue/validity.
Second PASS_P02_CANONICAL_FOUR_PAGE_ACTUAL_QUEUE_AND_VALIDITY with exact catalog functions:
- returns parser b68b86ab0f5a7f82d50b43edfacb5d6f3101fb266d8dcce62e7a23171104ba05
- flows parser c83e9b4bad1a2fabf6524563125e309600397f83a74dd09c59adf6aa0179808e
- queue 11d5d763a5cf035341c9702cda1e23f95f90aa9fd7c27e2d232b734351503e25
- global validity b31cdbc9971504447e9bde317f904122e52cfa8e92f51a5b99a0753e7cccb0d6
- Warsaw slot 1476bee741c24d7314b3af983507b2b03a10f1167c29472299d80ca03e8caf52

61/61 observations and receipts; 61/61 actual queue RESOLVED and actual global validity predicate;
4/4 terminal success, 4 captures and 4 retrieval events, exact values/dates and response digest,
terminal replay after synthetic HTTP removal, forced page rollback, no extra facts.
Fixture application-side tables synthetic; empty unrelated scoped branch fail-closed stub.
Actual private functions loaded from catalog only, not committed. No real network calls.
Reproduction: BEGIN, UTC and ISO YMD, 60s timeout, dependency fixture, schema bundle,
runtime bundle, verified catalog functions in dependency order (returns, flows, slot, validity, queue),
reservation, capture, finalizer, attach canonical page receipt binder to temporary receipt table,
full parity fixture, ROLLBACK. Remap public., radar_runtime., net., investment_os_internal. to pg_temp.
Artifacts:
- tests/fixtures/p02_integration_schema_bundle.json: 8f76c834b8d000b074f45e6b123e0a72a4b3b4cd
- tests/fixtures/p02_integration_runtime_bundle.json: acca761acd233ca8ca3f978694757a5026a803a9
- tests/fixtures/p02_integration_actual_queue_dependencies.sql: 068a14601eb6a1fd428286c7275fbdf75d38241f
- tests/fixtures/p02_integration_actual_queue_full_parity.sql: 471bb9116c1004d53a081e0bee986e677b8fc49b
Cleanup: temp relations=0, temp functions=0, durable retrieval table absent, durable ETFIQ captures=0.
No durable TEST/PROD or Gold changes. Current hosted durable base still v5/v2.
Open: mixed/expired/partial batch and attempts with canonical artifacts, full DR04/05 model outputs,
actual legacy trigger routing, concurrency, protected CD. Independent review NOT_PERFORMED.
