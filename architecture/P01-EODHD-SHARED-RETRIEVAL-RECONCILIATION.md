# P01 shared retrieval consolidation — TEST candidate

Base shared schema main 294936267ecb72525381e5241700adaec35e1c0b, C.SHARED.RETRIEVAL.001 / BR-C-RETRIEVAL-01, SHA 2d42e626b04a5096de8106f5e9546a43ff608de193bf460aba54ad71fa9ba73d.
Shared linker candidate from P02 #133 30fe5c551a75a78ae9ed71508d4d03e61f639bf9, SHA ba0918a0098b199bf5f5db6de6ee20a09e08a62413f9631247894c70168db703; not admitted runtime. Independent review NOT_PERFORMED.

Removed the proposed P01-only retrieval metadata table from the branch. All current event paths use br_bronze_retrieval_event_v1; the source-local validator delegates to the shared candidate linker. Silver result FK points to shared execution event. Symbol/window derive from exact credential-free capture URI and actual event retrieval UTC date. Require ORIGINAL_HTTP_BYTES and matching request identity. Exact process mapping and trusted transport finalizer still belong to P07. Same bytes may be reused only for exact same source URL/window; different source/window with identical body fails closed until an independently authorized URI-per-event contract exists.

Actual hosted TEST with registered shared schema and exact P02 linker candidate:
- Existing event regression, 1 content / 2 events, same event replay zero, conflict, older timestamp, PIT, wrong hash basis, wrong request identity, revoked gate, byte tamper and ACL: PASS (four files at a18a9d0241b4eaf6ceeef5ed5b91f9f78eff50b9).
- Eight actual PROD legacy functions rebound to isolated synthetic dependencies; WRITTEN then NO_CHANGE, same event replay, original availability unchanged; shared events 2, one body, two result receipts and original paired vintages; exact-event readback 2 positive / 4 fail-closed scenarios: PASS.
- Both transactions rolled back, namespace absence verified. First two test attempts failed due to string-replacement interpretation of regex end anchor; fixed by literal callback replacement. Initial formatting check stopped before SQL execution. No failed test persisted changes.
- No actual provider requests, rights, shared files, scheduler or PROD changes.

Previous source-local schema/fixture digests are historical evidence only. Retained archive and historical lineage contracts unchanged. Runner now requires the shared schema from main and pinned reviewed shared linker file, true contention still UNVERIFIED. P07 must reconcile final shared linker/guard, process mapping, raw retention authority, full dependency closure and CI. New candidate is not registered/admitted yet.

## Updated exact digests
- `business-radar/bronze/market-data/eodhd/record_retrieval_v1.sql`: `5577af816b709343a263c7f27fff01d2f7fa3d91304d14cf9917de4c628f1b59`
- `business-radar/silver/market-data/eodhd/prepare_event_v1.sql`: `0deff8c660a567ae83a75a95a0659f58cddfe681918b3a98800b7da3770e9e6b`
- `tests/fixtures/eodhd_retrieval_event_dependencies.sql`: `ecad23ca8c1b4aca1563897fb570d89c6bb123317489468e6567ed4757a7a779`
- `tests/fixtures/eodhd_retrieval_event_parity.sql`: `f5ed5392e39efdb041ffc4aa2bfbd6030d30a39b841f9f01e36ad4463a9e98a1`
- `business-radar/silver/market-data/eodhd/current_event_result_schema_v1.sql`: `cee6229ff8fa5a7f4d83d84f4d0d0085b118a0ae84f4e73950d485bbca2254eb`
- `tests/fixtures/eodhd_publish_event_dependencies.sql`: `4a1b758adc5f9e463d651b814cd280bcbb03e5e2f458117db21090ad45726ee8`
- `tests/fixtures/eodhd_publish_event_parity.sql`: `9bc3b9080732ce4c5d2bd81466d41edf763739bcd2cd04327c959519776a620f`
- `tests/fixtures/eodhd_concurrency_seed.sql`: `b24b4e5cd8e78dbb869f5942379cba25470cfc3d4e68b87974e4af76555dffdf`
- `tests/fixtures/eodhd_event_acceptance.sql`: `d90c0e8ce61829185bd7c6673d2289c689d57ea0cf9f64b60afc6e94150d83f3`
- `tests/fixtures/eodhd_legacy_retirement_inventory.sql`: `614f854d9f6645ddf4951e230630f77d64e8fa7dbf26f8094a469b291b51099e`
- `scripts/p01_eodhd_concurrency.sh`: `40b26301ba654718dd674a00d16e7b07374894c7a6a31f5f312a309809c1cb1d`
