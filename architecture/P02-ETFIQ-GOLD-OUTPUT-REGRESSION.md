# P02 ETFIQ integrated Silver-to-Gold output regression — TEST only

Candidate base 30fe5c551a75a78ae9ed71508d4d03e61f639bf9.
Full output fixture commit e722c8609d036829371a6cadef1c86fb082fd15a.
FLOW-only failure composition fixture commit 686aa5391178629829ac0455021a1fcc7f9e86e3.
FLOW gap assertions fb1ce47bbce6251a6162271ec007279ce6e10058.
PRICE gap assertions 4438c44e5711c82988214caa635e7200a92e4b8a.

## Hosted TEST result

Actual hosted PostgreSQL transactions, synthetic HTTP and minimal temporary
dependency tables as documented in P02-ETFIQ-INVERSE-WRITER-REGRESSION.md.
All 16 source-local candidate functions, actual deployed parser/queue/global
input functions, existing DR04 v0.3 and DR05 v0.2 PILOT specifications,
unchanged Gold model routines rebound to pg_temp. Actual page receipt
binder and writer. No production market values in this fixture.

| Scenario | Silver | Receipts | DR04 | Strict DR05 | Operational rotation |
| --- | ---: | ---: | --- | --- | --- |
| Full | 61 | 61 | FULL 83.1250 | FULL 52.5000 | OBSERVED_ALL_SECTORS |
| Sector FLOW invalid only | 39 | 61 | FULL 83.1250 | DATA_GAP | OBSERVED_ALL_SECTORS; no flow |
| Sector PRICE invalid only | 28 | 61 | DATA_GAP | DATA_GAP | DATA_GAP |

Full fixture: independent expected four DR04 metrics (breadth 100/100,
SPY 2.5, RSP minus IVV 0) and score, 25 distinct observation IDs; all
11 DR05 sectors with relative returns 0/0/0 and flow 1.2/1.2, tied
rank 1, each score 52.5000, 88 valid lineage references, price and flow
dates independent by one day; operational coverage 11/11 for both flows.
Explicit cutoff before earliest retrieval returns no DR04 input and
DR05 DATA_GAP; deterministic DR05 replay at fixed cutoff. Full and gap
compositions independently assert Silver replay after synthetic HTTP
deletion, atomic rollback, correct facts, receipts and queue state.
The flow-only failure case has valid SPY unlike increment 27.

No PRICE case has no sector anchor for DR04; no FLOW case preserves
price-only operational ranking without imputing flows. Both strict DR05
gap scenarios have empty ranking. These are synthetic acceptance scores,
not investment signals. Equal synthetic sector values exercise ties,
not differential ranking. Actual retained legacy data parity was earlier
proven separately (245 projection rows, DR04/05 actual latest batch),
not a fresh provider call.

One initial orchestration exceeded tool call count before any writes;
split into two hosted invocations, both PASS. Separate post-rollback
readbacks: 0 test temp tables/functions, 0 durable ETFIQ captures.
No changes to Gold or any deployed runtime.

## Reproduce

Use the isolated writer setup in P02-ETFIQ-INVERSE-WRITER-REGRESSION.md.
Load additional temporary relation decision_radar_model_specs
(model_code text, version text, status text, definition jsonb) and
read-only current deployed PILOT DR04/05 specs. Load exact deployed
definitions (append SQL semicolons and remap public to pg_temp):
market_piecewise_score_v1, decision_radar_score_math_v1,
decision_radar_market_strength_metrics_v1, decision_radar_sector_rotation_v1,
decision_radar_operational_sector_rotation_v1. No modification of method.
Run each pair in isolated savepoints/transactions:
- etfiq_reserved_silver_full_parity.sql + etfiq_gold_full_output_parity.sql
- etfiq_reserved_silver_flow_gap_parity.sql + etfiq_gold_flow_gap_parity.sql
- etfiq_reserved_silver_inverse_parity.sql + etfiq_gold_price_gap_parity.sql
All under tests/fixtures/. Roll back after each pair.

DR04 is tested at its direct market-strength/score boundary; DR05 at
strict and operational model boundary. Full business-snapshot wrapper
and archive publication not exercised. P07 finalizer/attempt identity,
shared guards and route admission, fresh durable TEST, concurrency
and full CI/CD remain open. No source requests, rights, scheduler,
shared files or PROD changes. Independent review NOT_PERFORMED.
