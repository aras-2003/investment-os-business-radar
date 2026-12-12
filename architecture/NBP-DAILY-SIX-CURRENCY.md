# NBP daily six-currency continuation

Historical production deployment 49018054220 passed. Independent database
readback: 3024 verified distinct date/currency keys, 3017 new facts with both
API and CSV capture lineage, 11 historical captures, five new indicators
disabled. Seven existing USD facts preserved by protected deployment.

## Candidate boundary

One dated Table A response for the expected calendar occurrence; reuse exact
decimal and six-currency validation. Match date, table identity and all six numeric values against the independent
HTML release (convert 100 JPY to 1 JPY). Reuse the current two-request budget:
replace the USD-only API request with one dated Table A API request only after
new scope qualification; do not add a third request. This is a pure offline
candidate, not the runtime adapter. No invented intraday publication times.

## Remaining integration

- Qualify actual HTML/API transport and six-row parity, usage/retention authority and exact
  approved shared Bronze profile (v4 currently admits fixed history URLs only).
- Reuse the common scheduler and finalization contracts; coordinate with merged PR #89 (Treasury-only route today).
  No additional cron; do not change the currently working USD route prematurely.
- Implement bounded transport and atomic six-currency Silver append through
  the common control plane. Compare existing USD without changing its
  provenance; reject conflicts, partial writes and invalid/duplicate currencies.
- Add source approvals and activate five new indicators only in a protected,
  tested release. Separate historical-only, live and PIT/Gold qualification.
- TEST actual source and full lifecycle, replay, rollback, failure audit,
  permission, stale/holiday and calendar cases, USD Gold parity and capacity.
- Main-only protected CD and readback after the first real daily publication.
  No writes to production from this candidate.

The existing history release and scheduler are unchanged.

## Silver transactional candidate

The tracked SQL template and renderer are exercised on a disposable PostgreSQL
database using synthetic captures. The renderer validates both response bodies
and emits their hashes, IDs and timestamps; the SQL rechecks capture identity,
API values, approvals, exact canonical USD and prior fact conflicts. It appends
only the other five currencies and retains both Bronze references. The existing
qualified USD writer must be invoked in the same outer transaction for atomic
six-currency publication; this orchestration is not implemented here.

No new rights, real daily capture admission, live receipt, or Gold/PIT admission.
TEST v4 still rejects the new daily profiles. Runtime activation is prohibited
until the scoped source/retention, Bronze profile and scheduler/receipt gates
are passed. The isolated test is not a real TEST deployment.

## Source terms reviewed 2026-12-12

Official public API documents complete dated tables and HTTPS GET, including
same-day date ranges: https://api.nbp.pl/en.html. NBP website rules §1.6–8
permit noncommercial personal copies with attribution; §5 warns against
excessive automated load:
https://static.nbp.pl/dokumenty/regulaminy/regulamin_nbppl.pdf.
Personal-use source terms are compatible with the proposed bounded paired
request. This is not transport, retention budget, or registry activation proof.
Measure actual HTML bytes and database footprint before durable daily scope;
keep private and never publish raw captures in GitHub.

## Actual TEST rollback rehearsal — 2026-12-12 20:06:43 UTC

Exact daily scope candidate blob baac4050d7bab2fb134ddf10886f012ca21c55cc
and Silver SQL template blob 6882dec8d7de125da170378e3b1f47b810c8d623.
On the existing TEST database, transactionally extended v4, inserted two
synthetic Bronze captures for an unused fixture date, rejected a multi-day
URL, temporarily enabled five indicators and synthetic source approvals,
seeded a synthetic canonical USD row, executed the Silver template twice,
and asserted six rows, five with both capture references, original USD
unchanged, RLS and denied client access. Rolled back the entire transaction.
Readback: 3024 original NBP facts, 11 historical captures, five disabled
indicators, zero temporary source approvals. Ordinary identity sequence
allocations may leave gaps despite rollback; no financial facts or privileges
were committed. No production writes or network calls from TEST.

Separate read-only comparison: all six stored 2026-12-11 values and release
reference 241/A/NBP/2026 matched the official public HTML Table A. This is
value parity, not a byte-level capture of today's HTML transport. The daily
scope candidate is limited to 64 KiB API and 512 KiB HTML; actual payload
size and sustainable retention must be checked before activation. Runtime
routing, real transport and durable incremental DDL/CD remain unadmitted.

## Actual transport and native parser — 2026-12-12

One additional bounded diagnostic pair on TEST, with legacy and shared jobs
disabled, within the existing maximum of two pairs per Warsaw day. Both
official endpoints returned HTTP 200 without timeout. The last published day
was selected from the prior verified historical baseline, not guessed from
the wall clock. The full Table A API contained one table. Six HTML values
matched all six API and existing Silver values; no body, credential, or private
runtime identifier is committed. This proves pg_net transport in TEST, not
new production egress authority. pg_net stores decoded text, not guaranteed
wire bytes; future Bronze evidence must label the representation accurately.

| Measurement | Actual |
| --- | ---: |
| HTML decoded UTF-8 bytes | 171736 |
| API decoded UTF-8 bytes | 1956 |
| HTML stored text bytes (pg_column_size) | 43930 |
| API stored text bytes (pg_column_size) | 958 |
| Exact parity / currencies | 6/6 |

For 504 similar publication days, decoded bodies total about 87.5 MB and
compressed text payload about 22.6 MB, excluding heap/TOAST/index overhead.
These are scenario estimates, not actual future Bronze physical storage.
No retention deletion or storage expansion is authorized here.

A native invoker SQL parser was exercised in a rolled-back TEST transaction
using both actual responses. It returned six exact typed facts, reproduced
the same output on replay and rejected a wrong date, repeated object fields,
repeated or missing currencies, a wrong HTML reference and an invalid JPY unit. Client execute
privileges were denied; the candidate function was removed by rollback.
Historical fact count remained 3024. The Silver candidate now re-derives and
compares both stored bodies in SQL, not merely trusting caller assertions.

## Shared route integration boundary

Direct pg_net is sufficient for the two NBP requests; an Edge relay is not
needed solely to work around egress. The current shared execution schema
binds exactly one request and requires an Edge claim for successful completion.
Do not invent an Edge claim or place two unrelated responses under one ID.
Use an explicitly reviewed common multi-response execution contract, or the
existing one-claim/one-receipt pattern with a paired Edge receipt if that is
chosen by the shared Control Plane owner. No provider-specific cron.
The next implementation must bind both request IDs to the expected calendar
occurrence, preserve canonical USD receipt/provenance and atomicity, and
publish only after valid source authorization and all six values agree.
This PR does not deploy or activate a new runtime profile.

## Native paired Bronze writer

The candidate re-derives six matching facts before inserting both decoded
bodies as a single atomic operation. It retains original capture identity
and first observation time on identical replay; it verifies exact URLs,
body digests and bytes. A trusted caller must bind the bodies to a locked
shared execution. The recorded time is the database observation time, not
provider publication time. No change to source approvals or Gold admission.

## Combined finalization candidate

The shared Control Plane branch is included for integrated regression. A private
success-path finalizer locks the bound pair, checks the due occurrence, captures
both bodies, appends six observations and six receipts, verifies input validity
and occurrence resolution, then marks the execution successful with the USD
receipt reference. The other five receipts retain the actual parent occurrence
without falsely declaring their own calendar registrations. USD is written last.
No existing fact is overwritten, including history. All effects roll back on a
late receipt failure. The success path uses a new private receipt-binding trigger
function; the existing shared receipt trigger has NOT been changed. Before real
activation, review and qualify a disjoint trigger routing change preserving all
legacy families, failure receipt/retry accounting and actual consumer parity.
No canonical publication or shared runtime change is authorized by this draft.

## Terminal failure candidate

The integrated positive lifecycle passed PostgreSQL CI 49023972177: six
facts and receipts, rollback on a late failure and replay. A new private
coordinator closes unsuccessful executions and uses an evidence-bound failure
receipt plus BOUND_SOURCE_FAILURE occurrence attempt for approved, still-due
transport or adapter failures. Receipt and attempt commit with terminal state,
or none commit. Revoked or no-longer-due executions close without consuming a
calendar retry. Existing source receipt trigger is unchanged; explicit disjoint
routing is still required. Tests use disposable calendar, transport and receipt
fixtures, not actual retry timing or durable source admission. No real runtime
activation or permissions change.

## Hosted TEST failure receipt and routing evidence

At 2026-12-12 20:51:24 UTC, exact candidate 03a1ead1b4b44d63e6112d306102c5b39c32bb4a
compiled against the hosted schema and closed a synthetic unauthorized
execution without a receipt, attempt or data write. Repeating the finalizer
returned the same terminal status. Client invocation was denied. Rollback
restored the baseline.

At 20:52:22 UTC the same functions and the exact disjoint trigger routing
candidate were rehearsed in a single rollback-only hosted TEST transaction.
A synthetic expired execution with a temporarily registered due occurrence
and temporary approved source metadata produced one bound failure receipt
and one BOUND_SOURCE_FAILURE attempt using the actual canonical queue and
actual attempt trigger. The real queue reported attempt_count=1 and a retry
state, and repeating finalization left the attempt count unchanged. The
receipt contained no observation IDs. The historical data counts remained
3024 facts and 11 captures. After rollback, the temporary occurrence,
configuration and both pair triggers were absent; the original unconditional
legacy receipt trigger was restored. No network calls or persistent source
approval or runtime changes. This proves actual retry integration for an
expired fixture; not a new successful live publication or all legacy-family
receipt parity. All canonical runtime admission, exact-main CD and activation
are still subject to the existing release policy.

## Canonical Bronze admission candidate

The three reviewed Bronze artifacts are now registered as TEST-only migration
entries: shared capture schema v5, daily pair parser, and paired capture writer.
Earlier ledger entries are unchanged. The lifecycle runners reference the same
canonical SQL files; the three former templates are removed to prevent drift.
Exact schema comparison, exact digest runtime profiles, resource limits,
client ACL and dedicated positive/negative fixture tests remain mandatory.
No runtime rights, scheduling, canonical Silver or production deployment are
authorized by registering this non-activating layer.

## Reconciled shared schema and execution admission

The main branch now owns the cumulative Bronze scope v5 for both BLS current
and NBP daily. The NBP branch reuses that migration unchanged and its shared
scope tests, rather than registering a competing v5. The three Control Plane
artifacts are registered as BR-C-SHARED-08, BR-C-NBP-01 and BR-C-NBP-02.
Hosted TEST rollback at 2026-12-12 21:50:33 UTC compiled the exact execution
schema, dispatcher and response reader. The prior execution row was preserved
field for field, a missing configuration blocked dispatch, an unknown identity
was rejected, and the schema and functions were rolled back. No HTTP call,
runtime activation or permanent change. Full CI remains required.

## Registered terminal lifecycle and receipt routing

Five exact TEST-only control artifacts (BR-C-NBP-03 through BR-C-NBP-07)
now cover successful receipt binding, failure receipt binding, finalization,
terminal retry accounting and disjoint trigger routing. The fixture executes
the actual registered trigger DDL, checks legacy routing with a disposable
legacy function double, then rehearses six fact/receipt publication, late
rollback, replay, expiry and authorization revocation. No scheduler or source
activation. PostgreSQL CI 49031794457 passed the lifecycle. At 2026-12-12
22:02:31 UTC the exact registered functions and routing were also rehearsed
on hosted TEST with a synthetic expired due occurrence and actual canonical
receipt/attempt/queue logic. One bound failure and one retry attempt, replay
without duplication, original 3024 observations and 11 captures preserved.
Rollback restored the original unconditional legacy trigger and removed all
temporary configuration and occurrences. Successful new live publication
and full actual legacy-family parity remain unverified. The TEST evidence
bundle now admits exact schema v2; CI 49031604352 passed all eight jobs.
The SQL metrics extractor measures trigger DDL separately from functions.

## Shared scheduler routing v2

Registered BR-C-SHARED-09 replaces the existing private tick function in place;
its cron command and cadence remain unchanged. Two explicit routes share one
scheduler lock, preserve per-source dispatch locks, and prioritize the oldest
pending execution before any new request. Treasury is tried first; the NBP
pair is dispatched only if Treasury performed no enqueue. Unknown routes,
transport mismatches and duplicate pending rows fail closed. No activation,
new cron, source permissions or production write is included. The isolated
lifecycle runner uses actual Treasury and NBP functions over synthetic
transport and calendar dependencies.

## Disabled-core package candidate

The incremental candidate pins the 11 registered NBP daily migrations
and exact dependency identities. Cumulative Bronze v5 and the existing shared
execution/tick are prerequisites, not replayed. A guarded transaction requires
an exact privately reviewed catalog baseline, the one existing inactive shared
cron, no pending work, no NBP route configuration and no enabled Treasury
route. It checks preserved prior executions, data, source registry, Bronze
bodies and cron definitions plus unchanged legacy functions, private ACL and
an idle tick. This is a package generator, not an admitted production executor.
Source approvals, active scheduling, actual successful hosted publication and
protected deployment qualification remain separate gates.

## Protected disabled-core CD candidate

The scheduler and exact incremental package passed eight of eight public CI
jobs in runs 49032634692 and 49032900308. Hosted TEST rollback at 22:13:43 UTC
executed the 11 exact migrations and their baseline/preservation guards after
rehearsing the already separate cumulative v5 prerequisite. The idle tick
sent zero HTTP requests; rollback restored v1 and preserved all 3024 facts
and 11 captures. Read-only PROD preflight confirmed v5 and the inactive shared
job. TEST and PROD legacy receipt bodies differ only in DOL prefix handling;
three helper functions have additional service-role execute rights on PROD.
The disabled-core package must preserve each target's existing function body
and ACL, not synchronize them. Protected NBP_DAILY_CORE CD candidate pins
both the exact private baseline and the reviewed new target catalog, requires
exact-main CI and actual owner environment approval, rehearses the transaction
with rollback before writing, and independently verifies the installed catalog.
No activation, evidence record, or production run is implied by workflow wiring.
