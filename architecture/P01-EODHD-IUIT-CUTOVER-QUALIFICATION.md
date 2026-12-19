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

## Owner expanded scope — 19 December 2026

Supersedes the IUIT-only prospective activation: all eight approved routes
(IUIT, XDWT, SWDA, SMH, EMIM, WSML, CLD, DIG), conditional on provider limit.
The two Warsaw instruments are explicitly included; VUSD/XPL remain blocked.
Read-only PROD: 8/8 plans READY_FOR_CAPTURE with two eligible series each;
CLD/DIG have a third ineligible plan entry, excluded by the existing claim-plan
projection. The daily cycle rises from 12 to at most 16 calls; existing atomic
20-call local reservation ceiling remains unchanged. Actual account remaining
budget and shared TEST/PROD consumption are not inferred from that ceiling.

The expanded candidate reuses exact installed worker and direct receipt logic,
generates three generic bounded functions (plan, dispatch, reconcile), and a
shared tick successor admitting exactly eight EODHD routes and retaining
Treasury/NBP/BLS priority and cron command. A same-day ticket or failed execution
prevents a repeated attempt for that specific ticker. Reconciliation addresses
an existing succeeded execution even after midnight; failure does not retry the
provider or prevent other routes from being considered. Idle tick reports
individual route status. Legacy exclusion uses the digest-pinned private
definition, changing only the selector; successor digest:
a8517fe63c3e1ebc70aad51611f77166f8beaf8b307eca48e18b57f4940b8823.

Expanded hosted TEST: PASS_EIGHT_ROUTE_PLANNER_DISPATCH_RECONCILE_TICK.
All eight exact generated routes executed against isolated synthetic dependency
schemas, mock HTTP queue (8 wakes), mock Silver publisher (8 results), each
route's failure/replay, next-day and legacy-ticket guards, USD/PLN code mapping,
unknown route and daily-cap rejection, tick status/known pending/unknown pending.
Cleanup readback: 0 residual schemas. Local focused unit tests: 9/9 PASS.
This is not live EODHD or full hosted production dependency/activation parity.
No operational scheduler or configuration change, no live request.

Remaining exact atomic transaction includes legacy and shared locks, eight
route/wake configs and provider-account budget verification, full forward/inverse
qualification and protected CD with explicit exact owner release authorization.
