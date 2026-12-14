# P02 ETFIQ complete and inverse-family writer regression — TEST only

Candidate base a65247887d7c63ad34666ed7c10b233a5b5a8085.
Exact inverse fixture commit f3a1b4e53213ab714f8d13baa2bc437d26bf8fc5.
Full fixture: tests/fixtures/etfiq_reserved_silver_full_parity.sql.
Inverse fixture: tests/fixtures/etfiq_reserved_silver_inverse_parity.sql.

## Hosted TEST result

Actual PostgreSQL isolated transaction, actual current deployed parser
definitions, actual occurrence queue and global input predicate read from
PROD catalog and remapped to synthetic temporary dependencies. Candidate
missing-family binder is used for BOTH full and inverse fixtures.
Actual source-local page receipt binder and writer; synthetic HTTP.
The complete fixture runs first, rollback to savepoint, then inverse.

| Metric | Complete | Missing PRICE |
| --- | ---: | ---: |
| Original/selected targets | 61 | 61 |
| Observations saved | 61 | 28 |
| Receipts | 61 | 61 |
| Queue RESOLVED | 61 | 28 |
| FAILED / INVALID_SCHEMA | 0 | 33 |
| Page captures / retrieval events | 4 / 4 | 4 / 4 |
| Duplicate writes on replay | 0 | 0 |

All valid values and independently expected dates checked against the
unchanged actual global-input predicate. In inverse case, corrupted
sector price count invalidates the 33 sector PRICE values, but retains
22 FLOW values and all 6 other-page observations. Failure receipts have
no fact IDs. Both scenarios replay after deletion of simulated HTTP
rows and inject rollback after SPY Bronze/Silver write; assertions pass.
Execution SUCCEEDED means page transport processed, not all metrics OK.

Two earlier harness invocations failed before fixtures: missing SQL
separators between catalog definitions, and wrong synthetic fact_id
type. Corrected separators and bigint / bigint[] to match actual
catalog; third invocation PASS. No changes to application algorithm.
Independent cleanup readback: 0 temporary test tables, 0 temporary ETFIQ
functions, 0 durable ETFIQ captures.

## Reproduce

Use isolated hosted TEST transaction; no production writes. Load
synthetic temporary capture/execution/event, dispatch and HTTP relations
matching the relevant columns and unique/foreign key constraints from
the source-local candidate. Load etfiq_write_event_dependencies.sql
and remove its test-only binder trigger and queue function. Load
actual decision_radar_warsaw_slot_v1, decision_radar_global_input_valid_v1,
decision_radar_occurrence_queue_v1, parse_etfiq_returns_v1 and
parse_etfiq_flows_v1 definitions via read-only catalog query. Append
semicolon to each definition. Map schema references to pg_temp
(investment_os_internal, radar_runtime, public, net). Queue dependencies
unrelated to ETFIQ are empty synthetic relations; scoped fact ID is
bigint, scoped validity signature bigint[], timestamptz; stub scoped
validity false. No scoped instrument cases tested. Load candidate files
in this order:

- business-radar/bronze/etfiq/computed_capture_v1.sql
- business-radar/silver/etfiq/project_v1.sql
- business-radar/silver/etfiq/bind_capture_v1.sql
- business-radar/bronze/etfiq/response_evidence_v1.sql
- tests/fixtures/etfiq_prepare_response_scoped_candidate.sql
- business-radar/bronze/etfiq/store_computed_v1.sql
- business-radar/bronze/etfiq/read_computed_v1.sql
- tests/fixtures/shared_retrieval_event_scoped_link_candidate.sql
- tests/fixtures/etfiq_dispatch_reservation_candidate.sql
- tests/fixtures/etfiq_capture_reserved_candidate.sql
- tests/fixtures/etfiq_bind_event_missing_family_candidate.sql
- business-radar/silver/etfiq/fact_matches_v1.sql
- business-radar/silver/etfiq/receipt_notes_v1.sql
- business-radar/silver/etfiq/verify_receipts_v1.sql
- business-radar/silver/etfiq/write_event_v1.sql
- tests/fixtures/etfiq_bind_page_receipt_candidate.sql

Install actual candidate page receipt trigger on temporary receipt table.
Savepoint, full fixture, rollback to savepoint, inverse fixture.
Assert actual final counts; rollback entire transaction.
This regression uses minimal synthetic shared tables, not all shared
schema guards; earlier exact schema guard rehearsals remain separate.

## Remaining

No actual HTTP, no durable TEST, no shared finalizer/attempt integration,
no new Gold output calculation, no full CI claim. P07 must resolve
page-key/v2 vs batch-key/v1 binding and admit effect profiles before
real transport, concurrent finalization and DR04/05 output acceptance.
No rights, scheduler, shared files, Gold or PROD changes.
Independent review NOT_PERFORMED.
