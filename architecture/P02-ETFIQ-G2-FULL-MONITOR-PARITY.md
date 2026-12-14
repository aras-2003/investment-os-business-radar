# P02 G2 full monitor-to-Gold parity

Hosted isolated TEST PASS_P02_FULL_MONITOR_GOLD.
P02 input 3853b7bb42d936a36507aed5254023c83fea2fe6, exact P07 #148 1e377fc13bc2d32291e5486b7cef23ecd38c24c9.
Actual catalog definitions of tick, worker_receipt_audit_v1 and complete
runtime_health_v1 matched all three P07 baseline hashes; 2/7/3 literal
patch anchors unique and applied before namespace rebind.

| Scenario | Valid bindings | Fetch state | Health date | Gold |
| --- | ---: | --- | --- | --- |
| Empty pending | 0/0 | REQUESTED | null | not asserted |
| Partial pending | 60/60 | REQUESTED | null | not asserted |
| Full terminal | 61/61 | VERIFIED | successful vintage | DR04/05 FULL |
| FLOW gap terminal | 61/61 | PARTIAL | successful vintage | DR04 FULL / DR05 DATA_GAP |
| PRICE gap terminal | 61/61 | PARTIAL | successful vintage | both DATA_GAP |

All three terminal cases: exact saved counts 61/39/28 and attempts
0/22/33, no archive backlog or finalization gap. Prior Gold score/PIT/
lineage/audit assertions preserved. For each terminal case corrupt one
disposition in a savepoint: 61 receipts visible, zero valid bindings,
one finalization evidence gap, fetch EVIDENCE_GAP, health DEGRADED and
null health date. All three corruption cases pass; rollback restores
original proof. Pending states show one pending run and no finalized run;
OBSERVED_INTERNAL_EVIDENCE does not mean complete market data.

Full health function executed, not just its ETFIQ UNION arm.
Actual deployed parser/queue/slot/global validity, attempt identity,
ETFIQ price/scope classifiers and Gold definitions/specs read-only
from PROD. Non-ETFIQ dependency tables empty; readiness stubs,
synthetic successful ETFIQ cron metadata, empty synthetic vault tables.
No real vault data or cron operations. No production parity claim for
other health branches, real cron freshness, or entire business report.
Synthetic HTTP and rollback-only transaction, HTTP/legacy archive/
attempt stubs fail closed. No durable writes.

Reproduce previous P02 exact-tick harness; load
p02_g2_monitor_dependencies.sql and actual classifier definitions
price before scope. Read actual worker audit/health definitions and
apply exact P07 MONITOR-PATCH-DRAFT anchors after verifying catalog
hashes. Remap all schemas including radar_census_runtime, cron, vault
to pg_temp; isolate advisory keys. Add exact P07 monitor projection.
For empty pending, take p02_g2_tick_full_gold_parity.sql prefix before
the response-insertion FOR loop (after P07_ROUTE_EMPTY_PENDING).
For partial pending take P07 batch_route_parity prefix before
DELETE FROM _http_response WHERE id IN (101,102,103); replace direct
route calls with actual patched tick. End DO blocks, then run
p02_g2_monitor_pending_parity.sql in each case.
For three terminal cases run existing P02 tick, Gold, audit-to-Gold
fixtures then p02_g2_monitor_terminal_parity.sql. Separate savepoints
and outer rollback. First setup failed on classifier dependency
order, corrected and reran PASS. Independent cleanup: 0 temp tables,
0 temp functions, 0 durable ETFIQ captures.
Formatting of the dependency fixture is whitespace-only relative to
the executed SQL.

Current main scanner repair #156 main CI 49182086382: 8/8 PASS.
P07 advanced during test; pinned evidence only. No independent review,
no admission/activation, actual live transport, full production-like
monitor parity or protected CD. No shared workflow, scheduler, rights,
Gold methodology or PROD changes.
