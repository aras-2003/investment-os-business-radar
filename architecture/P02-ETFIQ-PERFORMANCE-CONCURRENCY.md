# P02 ETFIQ bounded batch performance and concurrent writer handoff

Candidate base 50fde32a4a7d65d761931cc0868b97e0896854f0.
Benchmark fixture e3ab9b83b400d10df7b6ca6a296c9c7cdeef195b.
Formatted and re-tested revision ef3ed82ff1ed5e2f521221b180174be065e402a8.
Two-session probe 2aeb70da6d1e0d8b8cd58b8b12b15c39ebe87994 (NOT_EXECUTED).

## Hosted TEST performance

Actual PostgreSQL, exact source-local candidates, deployed parser/queue/global
input definitions rebound to isolated temporary tables, actual candidate
receipt binder. Same full writer composition as increment 30, no HTTP calls.
Advisory lock names isolated from active TEST worker; per-run subtransaction
rollback. Two 61-target runs and one max 512-target run. Extra 451 targets
are earlier unique code/vintages; all remain DUE, none falsely resolved.
61 facts and 61 receipts per run. Replay and injected SPY rollback PASS.
Timing includes fixture setup, four pages and replay, SPY forced rollback,
validation; excludes network and finalizer.

| Scenario | First run ms | Re-test ms |
| --- | ---: | ---: |
| 61 targets A | 1681.900 | 1692.811 |
| 61 targets B | 1596.339 | 1634.507 |
| 512 targets | 2672.233 | 2692.190 |

First run max scope per-page publication: SECTOR 1931.693ms, VOO 183.020ms,
RSP 150.999ms, SPY 234.752ms (SPY includes forced rollback);
replay 47.126 / 6.244 / 5.307 / 4.897ms. Baseline sector publication
1250.067 / 1198.551ms. No CPU/IO, p95, real network or full-production
database claim. Performance is sufficient for tested workload; no
premature optimization. Session statement_timeout 2min; bounded rehearsal
100s and lock_timeout 3s. No new runtime SLA imposed.

Actual rollback counts: zero remaining market observations after every
rehearsal. Independent first-run cleanup readback zero test temp tables,
functions and durable ETFIQ captures. Rerun after formatting PASS.
Reproduce with increment 30 setup, exact benchmark fixture (load in same
temporary namespace); remap schema and advisory lock names to isolated
test keys; wrap in BEGIN/ROLLBACK. Never use live scheduler locks.

## Concurrency gate — NOT_TESTED

Two hosted MCP SQL calls returned separate backend IDs but **did not
overlap** (first finished before second started). Both acquired isolated
advisory locks without contention. Installed dblink/pg_background/postgres_fdw
absent; no extension installation or shared TEST fixture writes authorized.
This is not evidence of concurrent writer correctness.

Prepared source-local tests/fixtures/etfiq_concurrency_probe.sh for existing
offline PostgreSQL 17 CI container (network none, no credentials).
P07 to seed fresh disposable database p02_etfiq_concurrency separately for
each commit/rollback case with the 3-code VOO pre-write setup from
etfiq_actual_queue_receipt_parity.sql, actual writer/receipt binder,
actual queue/predicate and shared candidates, no live data. Replace
temporary tables by normal tables only inside that disposable DB;
commit the fixture before test. Store one immutable row
public.etfiq_concurrency_input(execution_id uuid, targets jsonb) containing
exact execution and authorized target snapshot. No prior facts/receipts.
Do not run fixture on shared TEST or PROD.

Run bash tests/fixtures/etfiq_concurrency_probe.sh <offline-container> commit
and after resetting isolated database, repeat with rollback. Probe observes
actual overlapping sessions and advisory wait in pg_stat_activity before
accepting PASS. A writes and holds its transaction; B calls actual writer
on same execution. Commit: B must replay with zero insertions.
Rollback: B must write 3 rows. Both finish with 3 facts / 3 receipts /
3 resolved and no duplicate canonical keys. Separate integration of
actual batch finalizer and concurrent different-execution scope still
required. Probe is prepared, not executed or wired into shared CI.

## CI hygiene

CI 49169722728 failed readability (50 SQL long lines), SQL static and
quality matrix. On branch only, removed all 58 offending SQL lines
(including 8 new benchmark lines) across 16 P02 fixtures in two commits
9f1bcd7a54b37f26aa9e26e4cd5679234bceeba0 and ef3ed82ff1ed5e2f521221b180174be065e402a8.
Formatting outside literals, NOTICE text split by SQL adjacent literal
concatenation. CI 49170251611 confirmed readability, bootstrap,
secret-history, workflow lint and postgres-integration PASS; SQL-static
and quality-matrix FAIL pending admission, summary running at observation.
Benchmark re-tested against formatted writer/fixture PASS. Other changed
fixture hashes require requalification in integrated CI. No bypass.

No shared registry, runtime, scheduler, Gold methodology, rights or PROD
changes. P07 admission, actual source/batch finalizer, full concurrent
writer and durable fresh TEST, full CI and protected CD OPEN.
Independent review NOT_PERFORMED.
