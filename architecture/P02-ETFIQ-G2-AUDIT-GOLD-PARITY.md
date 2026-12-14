# P02 G2 audit-to-Gold parity

Hosted isolated TEST PASS_P02_G2_AUDIT_GOLD_PARITY.
Exact P02 ada4c1daf6dfdfc8f64d2a99e3280ef42b3d9bb7, exact P07 #148 08645ce68b8e90d6d67bf3ff1e95c96decbbca9a.
No shared runtime or production changes.

| Scenario | Valid audit bindings | Saved facts | Failed attempts | DR04 | DR05 |
| --- | ---: | ---: | ---: | --- | --- |
| Full | 61 | 61 | 0 | FULL 83.125 | FULL 52.5 |
| Missing FLOW | 61 | 39 | 22 | FULL 83.125 | DATA_GAP |
| Missing PRICE | 61 | 28 | 33 | DATA_GAP | DATA_GAP |

Actual PostgreSQL rollback transaction, synthetic HTTP and minimal temp
relations. Loaded current deployed parser/queue/slot/global validity,
attempt archive identity and Gold functions and PILOT model specs
(DR04 v0.3, DR05 v0.2) read-only from PROD catalog; actual candidate
reservation, prepare, trusted capture, terminal guard, writer, page and
batch finalizers, failure scope/receipt/attempt and batch audit.
Use disjoint receipt triggers for ordinary page and transport failure.
This is not actual legacy trigger/routing admission.

Exact P07 audit parity checks and prior P02 Gold assertions all pass:
61 original dispositions each; valid receipt IDs equal actual receipt IDs;
every saved observation has a bound successful receipt; failure receipts
carry no observation; data_date equals latest successfully stored vintage;
failed count equals attempt count; forged audit scope and early cutoff
rejected, service_role EXECUTE denied; no archives. The audit reports
internal evidence, not market completeness: FLOW gap permits DR04 and
operational ranking but not strict DR05; PRICE gap blocks both.
PIT, lineage, score, rollback and replay assertions remain unchanged.
Independent cleanup readback: 0 temp tables, functions, durable ETFIQ captures.

Reproduce the previous P02-ETFIQ-G2-GOLD-REGRESSION.md harness at the
above pins, adding P07 batch audit candidate and parity fixture.
Use temp dependency DDL from p02_g2_concurrency_dependencies.sql,
actual queue/slot/parser/attempt/Gold definitions instead of mocks;
retain empty unrelated scoped/attempt/calendar dependencies.
Add checked_at, recorded_at to temp manual_ohlcv_failure_attempts.
Load exact P07 transport failure scope, binder and finalizer with
disjoint success/failure receipt triggers, plus audit projection.
For each of full, FLOW gap and PRICE gap, run page + batch parity,
P07 audit parity, original P02 Gold parity, then
tests/fixtures/p02_g2_audit_gold_parity.sql in isolated savepoints.
Rollback each case and final transaction; advisory namespaces isolated.

Owner's previous six-case concurrency PASS remains pinned to the older
P07 f7d6293; no automatic carryover to the newer audit/cutoff changes.
Not actual HTTP, no persistent TEST, production legacy audit/health/tick
consumer integration, admitted-runtime concurrency or full CI/CD proof.
P07 retains shared runtime/admission ownership. Independent review
NOT_PERFORMED.
