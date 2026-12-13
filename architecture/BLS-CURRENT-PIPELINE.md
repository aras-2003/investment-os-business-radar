# BLS current pipeline migration v1

The existing macro worker remains authoritative until a protected cutover.
No separate cron job; extend the shared dispatcher, claim bridge, finalizer
and tick only after a common multi-route contract is admitted. Preserve BLS
release calendar/occurrence identity, source approval, bounded quota, and
first-observed publication semantics. Never treat latest API values as PIT.

Stage 1 candidate: distinct BLS_EMP_CURRENT_V1 scope, original bytes retained
in shared Bronze; the historical BLS_EMP_HISTORY_V1 profile is frozen.
The parser preserves seven existing observations and fixes only the explicit
October 2025 CPS code-9 historical gap, without treating it as zero or
allowing a missing latest month. Require the exact requested year window,
month-end, latest flags, numeric units, and four consecutive payroll levels.
A caller supplies authorized expected release period; the capture does not
grant source rights or independently certify publication. Content replay
retains first acquisition identity and timestamp; older acquisition rejected.
No production or provider calls, no client grant. CI uses rollback-only
actual PostgreSQL with synthetic responses and verifies existing history.

Scope candidate is based on the shared v4 constraint. NBP daily PR #90 also
extends the constraint; compose reviewed union of admitted profiles before
admission, never replace a concurrent profile. These templates are not a
deployable registered migration. Next: reconcile common route interface,
bind response and expected release period, canonical Silver writer/receipt
parity and rollback, protected disabled route deployment, single-scheduler
activation and selective legacy BLS retirement after successful live capture.

## Stage 2: current Silver envelope candidate

The existing canonical macro writer and automated receipt trigger require the legacy
private dispatch log and bound HTTP response. Calling them with a newly fabricated
legacy log would weaken provenance. Instead the read-only candidate binds the
shared completed execution to the exact current Bronze capture, three registered
occurrences, their common expected period and currently approved provider, then
reuses the seven-row parser. It checks request/acquisition timing, source hash,
revision shape, units/series, complete scope, no later released occurrence and
current source permission. Output carries execution/request/capture IDs, hash,
release reference, occurrence IDs and first-observed timestamp. It explicitly
sets canonical_ingest_authorized=false and point_in_time_certified=false.

This is not yet a production publication adapter: the shared execution schema
still lacks an immutable occurrence-set binding captured at dispatch. Before
activation, add that binding and a shared receipt provenance branch, preserve
existing writer and resolution semantics, then qualify the canonical append in
a single transaction against the actual TEST catalog. A source may be reapproved
between dispatch and completion; admission must recheck the immutable dispatch
scope and current authority. No synthetic legacy log or bypass of receipt triggers.

## Stage 3: canonical append decision plan (read only)

Reuse the actual canonical observation identity (indicator, month, provider,
revision). Distinguish first insert, equal existing observation, and new revision.
Reject incompatible quality/series, missing or future publication, retrieval
outside the observed context, changed values in the same release, and revision
overflow. The plan includes prior observation ID, proposed revision, exact
capture identity and first-observed timestamp for each of the seven facts.
No receipts or canonical writes; not permission to publish. The later shared
writer must recompute under the canonical group advisory lock, use the actual
writer commit clock and current occurrence/receipt authority, and apply all
seven decisions with three receipts atomically. No substitution of read-only
plan for the immutable dispatch scope or shared worker provenance contract.

## Stage 4: atomic publication contract rehearsal

Offline fixture uses isolated copies of the canonical observation/receipt shapes.
The mixed batch inserts five first observations and one revised observation,
matches one unchanged observation, groups all seven identities in three receipts,
and retains the prior revision. Inject a failure into the third receipt after
previous writes: all six new facts and earlier receipts must roll back. Successful
replay must insert zero facts and create zero duplicate receipts. No writes to
canonical tables by the fixture writer, no fake legacy logs, no disabled triggers,
no production grant or new runtime schema. This is a contract test, not the live
writer: real receipt binding, immutable occurrence scope, current approval and
shared finalization still require the admitted common implementation.

## Parser admission boundary

The already tested parser bytes are promoted from a candidate template to the
single registered Bronze application source business-radar/bronze/bls/parse_current_v1.sql. Process B.BLS.PARSE.001,
migration BR-B-BLS-02, exact digest, zero relation reads/writes/network calls,
invoker ACL and bounded procedural structure. The existing runner now exercises
that exact application file and tracked parity fixture. This is TEST_ONLY
qualification, not a production release. The shared capture constraint and
runtime still remain candidate-only pending the common route and NBP scope.

## Shared Bronze scope v5

The single registered migration BR-B-SHARED-05 is the additive union of v4,
BLS current and both daily NBP capture predicates from PR #90. Both source
streams must consume this one artifact; never apply either older replacement
constraint over v5. The legacy BRONZE create-only package remains pinned to
v1–v4. Upgrading an existing populated relation requires separate protected CD,
exact baseline/target catalog checks, exclusive lock and unchanged evidence.
The migration is TEST_ONLY and grants no runtime or source authority.

## Stage 5: registered BLS capture and single-response execution scope

BR-C-SHARED-11 adds a BLS-only DIRECT_SINGLE transport to the existing shared execution ledger. The exact ordered three occurrence IDs, release date, period, reference, request and slot are guarded against mutation; existing NBP and Edge constraints and cross-request exclusion are preserved. BR-B-BLS-03 registers the previously tested exact current capture atom, reusing Bronze v5 and the current parser. Both are TEST_ONLY and neither enables a route. The next bounded step is the real due-scope selector, one POST dispatch, bound response finalization, canonical receipt/occurrence writer and disjoint trigger routing, then v4 tick and selective legacy BLS cutover. No parallel writer or new scheduler.

## Stage 6: current scope, dispatch and response

Registered TEST-only BR-C-BLS-01–03: select the complete approved three-occurrence release, one fixed credential-free POST and immutable execution reservation, validate only the bound response with current scope and expiry. Dispatch requires the exact separately reviewed legacy worker cutover hash and marker, shared/legacy advisory locks, no pending legacy BLS work, and two-attempt combined daily cap. No live route is enabled. Hosted TEST idle/disabled checks and rollback; isolated CI uses a mock POST and response. Next: atomic canonical publication, real receipt binding/failure handling, scheduler routing and protected cutover.

## Stage 7: atomic current canonical publication candidate

Registered TEST-only BR-S-BLS-02 / BR-C-BLS-04–05. Reuses the qualified parser/capture and immutable execution; the plan matches already valid identical facts, inserts first vintages and changes only as revisions. A dedicated receipt trigger validates each complete indicator scope from bound HTTP and Bronze, avoiding the all-due predicate after the first receipt resolves. The publication transaction must resolve all three occurrences and bind seven fact references before SUCCEEDED; any late receipt rejection rolls back capture/facts/receipts. Current observed timestamps are not original publication timestamps or PIT certification. Hosted TEST idle/unknown-execution check; isolated CI uses synthetic receipt routing/queue. Production receipt route, failure attempts, tick and activation remain separate gates.

Silver planning receives explicit validated Bronze scope from the Control Plane; it never invokes orchestration. Canonical inserts are set-based per indicator. Capture v2 records actual observation and insertion clocks without altering the shared schema. Existing procedural budgets remain unchanged.

## Stage 8: terminal lifecycle, shared tick v4 and guarded receipt routing

BR-C-BLS-06–07 and BR-C-SHARED-12 add bound failure receipts/attempts, expiry and authorization-revocation handling, and BLS DIRECT_SINGLE to the existing shared scheduler. Exact NBP and Treasury branches preserved. The private receipt-routing rehearsal template checks the actual legacy/NBP baseline and adds disjoint BLS success/failure triggers. Activation also requires reviewed private patches: legacy macro dispatch exclusion with BLS_SHARED_ROUTE_V1 marker, bound-attempt guard admitting only AUTO-BLS-SINGLE-, runtime health split, and approved route JSON. Report pending accounting already includes all shared executions. No new cron or PROD mutation in this stage. Actual canonical success/attempts still require protected release and natural publication.

## Stage 9: protected BLS current activation

The BLS_CURRENT_ACTIVATION package uses the existing exact-main workflow, immutable rollback candidate, private reviewed evidence, managed egress BLS_EMP (fixed POST only) and owner environment approval. The production transaction checks current catalog identity, six advisory locks, approved scope, existing three jobs, zero BLS/shared/HTTP backlog and capacity; installs only the thirteen pinned artifacts and exact disjoint receipt routing; applies narrow private function patches with before/after hashes; preserves existing observations, captures, executions, attempts, receipts, other routes and cron rows. No shared tick, new cron, backfill, forced source request or recalculation. BLS-specific dispatch is checked only while disabled; after enablement only the selector and monitoring run. The same transaction is rehearsed with rollback through protected CD immediately before commit. No automatic retry on uncertain commit. First natural release and canonical report acceptance are separate gates.
