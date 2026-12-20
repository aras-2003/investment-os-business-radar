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


## Account quota guard — 20 December 2026

The provider's documented usage endpoint (/api/user) costs zero quota units.
Before the metered identity search require two remaining standard calls; before
the EOD request independently recheck one remaining call. On error, timeout,
missing/malformed account fields, future or changed UTC date, or insufficient
daily allowance, block without retry. Clamp the account allowance to the local
20-call ceiling, never count extraLimit, and honor the provider's lazy GMT reset.
The status-only worker response contains no provider account details or key.
The existing one-use DB claim and non-refundable local reservation remain
mandatory. Two extra zero-cost requests fit the existing transport design;
the bounded helper adds at most six seconds of network timeout per execution.

Previous actual dashboard observation (19 December): 12/20 spent; daily plan
16/20, four standard calls of headroom. This is not a current live reading.
Runtime checks reduce but cannot eliminate a race with external consumers; no
concurrent TEST/manual/external metered requests may be run during PROD capture.
The provider does not offer an atomic cross-client reservation; local scheduler
serialization and account ownership remain necessary controls.

Local: 26/26 quota helper/overlay tests; 4/4 exact worker dispatch tests using
mock fetch (no external HTTP, no market writes, no secrets), proving invalid
claim makes no provider request, initial quota denial makes no metered request,
exhaustion between legs blocks EOD, and an admitted pair makes exactly two
metered attempts. Exact private overlay baseline and candidate:
- baseline index e4d8e8511b03b60e2bcc03c99490ae00bad0f9c6a9ed8268ddbdbc54d91f6dbf
- candidate index 80e49e1241680c56ce39fbb56f5a6e3a642da18ec94570a45bcf89b065e0b064
- capture helper unchanged.
Private evidence commit ce0a540489818e064c525337c8390332ed50768d readback identical.
This is explicitly non-deployable qualification evidence, not an admission.
Hosted TEST runtime and exact protected CD admission remain outstanding.


## Protected inactive quota Edge admission — 20 December 2026

Exact TEST deployment version 7 with JWT and exact source readback; actual
invalid-claim request returned HTTP 409, zero provider requests. Previous
source restored byte-for-byte as version 8; no route configuration or queued
request remained. Private hosted proof ca011951d465e12e9069c769851feb4aa02ef3ca.
The owner approved an inactive quota guard installation through protected CD;
the exact production environment review remains mandatory. The new package
EODHD_QUOTA_EDGE admits only the pinned version 2 predecessor and version 3
successor, checks the installed direct SQL fingerprint and inactivity before
and after deployment, and requires unsigned HTTP rejection. No scheduler
or activation mutation; no provider call. The protected release does not
replace the separate eight-route cutover and inverse qualification.


## Non-admitted atomic eight-route rehearsal candidate — 20 December 2026

Production read-only snapshot: shared requested executions 0, legacy requested
executions 0, unclaimed/unexpired transport tickets 0. Cron fingerprint
de726b6eeb355cc584a2be0ca2170da39baa73c047de0175b90d316f7c1918e5.
Exact live legacy/tick definitions matched recorded SHA pins; the legacy raw
definition remains private. The generator produces a single transaction with
shared and legacy advisory locks, bounded table locks, exact direct SQL and
predecessor fingerprints, sixteen configuration entries (eight route and
eight wake), exact production project/anon JWT shape and claim checks,
legacy exclusion, all-route tick body digest, ACL and cron preservation.
An in-transaction inverse restores both definitions and drops only the
new three generic functions and sixteen configuration rows. It refuses to
run once EODHD executions exist; post-first-capture incident recovery must
preserve receipts and prevent duplicate metered requests.

4/4 local structural tests pass. Exact actual production-source generation
without execution: forward SHA256
58639f52afafff9bbd33caccc750097c8ac45ac1e98aa12ef086dd14700ac170,
inverse fa6769818af1f7fdf31389494d6a4538f457a8f64f7b3bc193068d3e67a2483d.
No COMMIT, no live SQL execution, no provider call, no scheduler mutation.
Not a release package. Before admission require exact hosted forward/inverse
rollback rehearsal, runtime proof of genuine anon gateway and eight
retention references, fresh provider standard allowance and concurrency
ownership, per-route receipt/Silver checks, and exact owner-protected approval.
The quota worker installation is independently in protected run #80.


Retention authority reconciliation: owner explicitly approved
P01-RETENTION-2026-12-14 for exactly eight listing routes and sixteen paired
series in PR #126 comment 7683689698, manifest c4490e0f5f53de628c4beb930d9ff45b513e5ad4.
Provider official private-use storage and cloud/pipeline FAQ rechecked
20 December (https://eodhd.com/help/storage, https://eodhd.com/help/ai-tools).
PROD gate readback: 8/8 symbols each exactly two APPROVED series with
production_approved=true; no raw retention reference in the per-series gate
itself. Bind the existing retention decision per route in the private
release evidence, only for the already approved private single-user,
noncommercial scope (no public data, no redistribution). The protected
quota release #80 failed closed before mutation; complete reconciled
worker admission before any actual cutover.
