# P07 — canonical admitted ETFIQ read validators

TEST-only candidate consolidation. Main af2a3f2666888323b52d88fe7bf7286f9f479e2f,
prior candidate 74556a17845bb64129a3ab62f542a177827d563c. The four previously qualified read
functions have byte-identical Git blobs at the admitted application paths.
Remove duplicate fixture definitions from the current branch; do not modify
registered SQL, contracts, migrations, runtime, scheduler or grants.

| Removed draft fixture | Canonical admitted SQL | Git blob |
| --- | --- | --- |
| tests/fixtures/p07_etfiq_batch_scope_candidate.sql | business-radar/control-plane/audit/etfiq_batch_scope_v1.sql | 91e0b6e937d6adbb64390ab14312cf57705cfe8d |
| tests/fixtures/p07_etfiq_batch_receipts_candidate.sql | business-radar/control-plane/audit/etfiq_batch_receipts_v1.sql | 35f2eac9679003511092b81a086e8963d025f7c7 |
| tests/fixtures/p07_etfiq_page_transport_proof_candidate.sql | business-radar/control-plane/audit/etfiq_page_transport_proof_v1.sql | b6a0b1e11744973502842bb1d75e15ea0566d823 |
| tests/fixtures/p07_etfiq_transport_failure_scope_candidate.sql | business-radar/control-plane/audit/etfiq_failure_scope_v1.sql | 376d671defcc36d91771a87411d7ca57f1e2a1a8 |

New integrated rehearsals must load the canonical application paths once,
not the removed copies. Existing historical evidence and pinned local
concurrency runner continue to resolve their original immutable commits.
P02 admitted-validator parity is recorded in #133, with these same four
blobs (full/FLOW/PRICE/mixed scenarios). No fresh end-to-end execution
claimed for this path-only consolidation. Previous candidate history
remains intact. Remaining nine candidate PL/pgSQL functions require
explicit qualification. No production authorization. Independent review
NOT_PERFORMED.
