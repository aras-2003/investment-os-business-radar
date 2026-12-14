# P02 integrated G2 DR04/DR05 regression

Status: hosted isolated TEST PASS, not runtime admission or deployment.
P02 source-local base d25dc2162abfa610249792ea7be867f7b9db1843; P07 #148 exact
f7d629323d69fa69960a9770387851502c5ff968 (explicit cutoff successor).
Earlier #148 candidate also passed; only the last exact commit is qualified here.

## Results

PASS_P02_G2_EXPLICIT_CUTOFF_DR04_DR05 (actual PostgreSQL rollback transaction):

| Scenario | Silver | Receipts | Resolved | Attempts | Batch | DR04 | Strict DR05 | Operational |
| --- | ---: | ---: | ---: | ---: | --- | --- | --- | --- |
| Full | 61 | 61 | 61 | 0 | VERIFIED | FULL 83.125 | FULL 52.5 | OBSERVED_ALL_SECTORS |
| Sector FLOW invalid only | 39 | 61 | 39 | 22 | PARTIAL | FULL 83.125 | DATA_GAP | OBSERVED_ALL_SECTORS |
| Sector PRICE invalid only | 28 | 61 | 28 | 33 | PARTIAL | DATA_GAP | DATA_GAP | DATA_GAP |

All four pages each scenario, 61 original dispositions, zero global archive rows.
Existing exact Gold assertions: DR04 four metrics/25 distinct IDs; DR05 11
sectors/88 valid lineage references, ties, different price and flow vintage,
fixed-cutoff replay, pre-retrieval PIT. Missing flows do not create strict
ranking; price-only operational ranking retains zero flow coverage.
Missing price makes both models DATA_GAP. No Gold method changes.
Synthetic model values are acceptance data, not investment signals.

Full and gap fixtures verify exact value/date, page finalizer rollback,
terminal replay after synthetic HTTP removal, actual receipt attempt
foreign key, batch finalizer rollback/replay, and no fabricated facts.
Existing deployed functions read from production catalog, not copied into
public repo. Temporary dependency model; scoped input paths stubbed and
unrelated tables empty. Not complete shared schema constraints, actual
legacy generic receipt trigger/routing, live HTTP, full business snapshot
or shared concurrency. Independent cleanup: zero temporary tables,
temporary functions and durable ETFIQ captures.

## Reproduction

Use temporary transaction harness from P02-ETFIQ-GOLD-OUTPUT-REGRESSION.md,
with the P07 #148 exact trusted capture, batch scope, page finalizer,
batch receipts, transport proof, page failure attempt and batch finalizer.
Load P02 scoped prepare, dispatch reservation, missing-family event
binding, fact/receipt verification and writer; install candidate page
receipt trigger and P07 execution scope/terminal guard.
Event recorded_at defaults to clock_timestamp(); model attempt PK
(occurrence_id,slot_at), receipt FK (receipt_id,run_key); append log
finished_at, receipt_finalized_at, page_results, detail columns.
Use exact deployed parser, queue, slot, global validity and
bind_attempt_archive_identity_v1 definitions with the actual attempt
trigger. Load unchanged DR04 v0.3 and DR05 v0.2 PILOT model definitions
and Gold functions as in prior regression.
Remap public, radar_runtime, investment_os_internal, net to pg_temp;
isolate advisory lock namespaces. All scenarios in separate savepoints:

- P07 p07_etfiq_finalize_full_parity.sql + p07_etfiq_finalize_batch_parity.sql
  + P02 etfiq_gold_full_output_parity.sql.
- P02 p02_g2_finalize_flow_gap_parity.sql + same P07 batch fixture
  + P02 etfiq_gold_flow_gap_parity.sql.
- P02 p02_g2_finalize_price_gap_parity.sql + same P07 batch fixture
  + P02 etfiq_gold_price_gap_parity.sql.

Gap fixtures derived from exact P07 partial fixture; keep SPY valid,
change only invalid family and expected counts. Fixture names are under
tests/fixtures. Roll back each savepoint and final transaction.
No new provider request, durable TEST/PROD, rights, scheduler, Gold,
shared registry or runtime edits. Shared admission and exact-main CI,
fresh actual transport, integrated concurrency and protected CD remain
open. Prior owner local concurrency evidence remains separate.
Independent review NOT_PERFORMED.
