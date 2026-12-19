# P01 — IUIT legacy handover (qualification only)

Protected CD #79 (run 50467599640) installed inactive Edge version 2.
Separate PROD readback: exact two source files, same worker identity, JWT true,
bundle 7f3a2321ab1041a330740f9bfd80a51b1c994746025a6524a9f739f25ff4a73d.
The eight direct SQL functions, prior baseline and transport hold are unchanged.
No EODHD config/execution/result rows and no shared pending execution.

The legacy price scheduler still issued and claimed six tickets on 2026-12-19,
including IUIT, using 12 local reserved calls; no outstanding legacy ticket or
legacy refresh HOLD. The new IUIT planner would allow a redundant same-day
attempt unless the existing ticket ledger is checked. Provider-account
remaining quota was not measured in this step.

The candidate derives only two changes: exact legacy private function excludes
IUIT from due selection (all five other routes remain), and the direct plan
returns SLOT_USED on any same UTC-day IUIT ticket. The private legacy definition
is never published. Its observed definition SHA256 is pinned in the generator;
successor digest is 4a259cc1afe14e4a4b18a855304108e092a9ef42f3ea06bd42a233ad9d2db6e5.
Direct plan derivative digest is
202ca5d6d5d4ca0484dedaf946eed6d0fe32fc8616dc635c0010cc8d42134e1d.

3 focused offline tests PASS. Hosted TEST rollback-only synthetic schema:
5 assertions PASS (baseline dispatch, other ticker and prior day allowed,
same-day IUIT blocked, next day allowed, five legacy tickers preserved).
Independent cleanup readback: 0 residual schemas. No live provider request
or runtime installation. This is not a full hosted legacy invocation test.

Remaining: exact protected atomic forward/inverse with legacy and shared locks,
same scheduler command and schedule, ticket and pending-execution guards,
qualified gateway config, verified owner retention/egress and provider budget,
and explicit activation approval. The disabled SQL receipt must be re-bound
to the new exact plan after the authorized transition. Do not separately
deploy the derived legacy exclusion or change the shared tick before cutover.
No production activation or scheduler change is authorized by this PR.
