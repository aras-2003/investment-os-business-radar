# P02 G2 — regression with four admitted read validators

Hosted isolated TEST PASS_P02_ADMITTED_VALIDATORS_END_TO_END.
Exact main af2a3f2666888323b52d88fe7bf7286f9f479e2f (CI 49184252540 8/8 PASS).
Exact P02 89c11c4afcf963332a6ea0a14191564ec3a6c490, P07 #148 50b138bd292d3c0b605dbe1e79fa27684feaea7a.
#150–153 MERGED, TEST_ONLY; no installation or route authorization.
P02 restack performed by P07, independently read back before testing.

Loaded four admitted application files directly from main rather than
their prior copies under tests/fixtures. All four have identical Git
blob IDs to the earlier tested candidates at 1e377fc1:

| File under business-radar/control-plane/audit | Git blob |
| --- | --- |
| etfiq_batch_scope_v1.sql | 91e0b6e937d6adbb64390ab14312cf57705cfe8d |
| etfiq_page_transport_proof_v1.sql | b6a0b1e11744973502842bb1d75e15ea0566d823 |
| etfiq_failure_scope_v1.sql | 376d671defcc36d91771a87411d7ca57f1e2a1a8 |
| etfiq_batch_receipts_v1.sql | 35f2eac9679003511092b81a086e8963d025f7c7 |

| Scenario | Silver facts | Valid audit bindings | Failed attempts |
| --- | ---: | ---: | ---: |
| Full | 61 | 61/61 | 0 |
| FLOW gap | 39 | 61/61 | 22 |
| PRICE gap | 28 | 61/61 | 33 |
| Mixed delayed SPY HTTP 503 | 60 | 61/61 | 1 |

Actual PostgreSQL isolated rollback; existing exact tick and full worker
audit/health patches verified against catalog baselines and unique
anchors. Full/FLOW/PRICE through patched tick, prior Gold/audit/health
assertions and three corruption rollbacks PASS. Mixed case through exact
P07 direct batch route: empty/partial pending, delayed 503, injected
rollback, terminal replay after synthetic HTTP removal, forged replay
rejected, no SPY fact, DR05 FULL, 60 valid saved observations, 61
receipt bindings, one attempt, health PARTIAL and bound date.
No new defect. Mixed DR04 score was not independently asserted.

Reproduce P02-ETFIQ-G2-FULL-MONITOR-PARITY.md at above pins; use
the four admitted main validators instead of the corresponding P07
fixture definitions (never load duplicates). Use actual deployed
parser/queue/slot/validity/attempt/classifiers/Gold definitions read-only
from PROD; current monitor patch, existing temporary dependency fixture,
synthetic HTTP, empty unrelated dependencies and mock readiness.
Network/legacy archive/attempt stubs fail closed. Three existing P02
tick + Gold + audit + terminal monitor scenarios in separate savepoints.
Fourth: exact p07_etfiq_batch_route_parity.sql then
p02_g2_admitted_mixed_parity.sql. Final rollback.
Independent cleanup readback: 0 temp tables, functions, durable ETFIQ
captures. Actual DB installation of these validators not claimed.

P02 restacked CI 49184463460: 5/8 PASS (secret-history, workflow-lint,
bootstrap-policy, readability, postgres-integration); sql-static,
quality-matrix and quality-summary FAIL. Remaining shared qualification
not bypassed. P07 owns serial admission and shared routing. No actual
source requests, durable TEST, new rights, scheduler, Gold methodology,
production changes or deployment approval. Prior concurrency PASS
pinned to earlier candidate. Independent review NOT_PERFORMED.
