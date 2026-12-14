# P02 ETFIQ deadline budget — hosted rollback-only qualification

Status: DRAFT_TEST_ONLY_NOT_ADMITTED. References #218, #96, #216.

The exact five source patches are pinned in `P02-ETFIQ-DEADLINE-PATCH-DRAFT.json`. All five base file SHA-256 values match the current registered migration bytes. The rendered candidates were rehearsed in an explicit rollback transaction against the actual hosted TEST queue, reservation, parser, Bronze, Silver, receipt binder, failure attempts, route and monitor. All source responses and target rows were synthetic; no provider HTTP, scheduler invocation or durable activation.

| Scenario | Synthetic dispatch age (s) | Observed finalization age (s) | Batch | Monitor |
| --- | ---: | ---: | --- | --- |
| Early pending | 60 | — | PENDING_HTTP | PENDING |
| First poll missing | 300 | 300.059 | FAILED | OBSERVED_INTERNAL_EVIDENCE |
| First poll valid | 300 | 300.075 | VERIFIED | OBSERVED_INTERNAL_EVIDENCE |
| Revoked at first poll | 300 | 300.023 | SKIPPED | OBSERVED_INTERNAL_EVIDENCE |
| Settlement reserve cutoff | 541 | 541.044 | FAILED | OBSERVED_INTERNAL_EVIDENCE |
| Slow write, controlled 2.5s delay | 538 | 540.585 | FAILED | OBSERVED_INTERNAL_EVIDENCE |
| Late invocation | 601 | 601.043 | FAILED | EVIDENCE_GAP |

Valid first poll: one capture/event/fact/success receipt. Failed/expired cases: zero captures/events/facts/success receipts, one bound failure receipt and attempt. Revoked case: zero receipts and attempts. Pending probe at the hard cutoff also produced DEADLINE_BREACH. Post-rollback verification preserved baseline counts (3028 facts, 2 receipts, 19 captures, one execution); no synthetic HTTP/dispatch/candidate/trigger residue, reservation disabled, original catalog definitions retained.

## Decision and qualification boundary

Candidate processing cutoffs: 240 seconds for missing response or no eligible target; valid responses remain eligible before 540 seconds. The final 60 seconds are reserved for settlement. These are conservative proposed internal budgets, not new vendor entitlements. An existing 300-second tick can normally settle on its first subsequent invocation; a delayed or absent invocation cannot be made to satisfy a strict wall-clock SLA by SQL alone.

The candidate never reports late successful page publication. The monitor exposes an overdue pending or late terminal batch. Actual finalization after 600 seconds is a recorded deadline breach, not a PASS of the operational SLA. The route permits at most one local re-read if a response appears between preparation and failure re-check; that race and revised resource bound remain unqualified.

Next gates:
- Isolated exact-source CI runner, boundary tests, response-arrival race, full 61-target success/missing/mixed settlement and replay, actual overlapping transactions.
- Versioned successor contracts and append-only migrations in separate reviewed PR; no changes to historical registered bytes.
- Durable TEST target, current exact-main CI, monitored live operational deadline and protected CD. First production activation requires owner authorization of exact artifact.
- Existing cross-source health/legacy dependency closure remains open.

No production, scheduler, access rights, Gold methodology, or durable schema change. Independent review NOT_PERFORMED.
