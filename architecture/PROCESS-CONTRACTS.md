# Process contracts and migration ledger v1

The public process registry is a normative interface, not proof of correct financial
calculations. Every admitted source has one process identity, explicit purpose and
algorithm version, layer, implementation identity, inputs/outputs, dependencies,
scope, trigger, lineage, idempotency, transaction boundary, effects, budget and
tracked synthetic test. CI rejects missing, duplicate and unregistered artifacts.

The first qualified profile is pure_sql_atom_v1 (read/write/network budget zero,
atomic, SQL, pilot only). Existing parser and pilot-specific restrictions remain
mandatory. Admission of a new source or profile requires documented review under the release policy and
extension of executable SQL and runtime gates. Registry entries alone cannot
authorize additional application SQL. Domain/orchestration and PL/pgSQL profiles
are not yet qualified. The textual input/output declarations are not yet a full
machine-typed signature or semantic proof.

The migration ledger records ordered dependencies, process version, source SHA256,
test and rollback strategy. Entries are TEST_ONLY and append-only against the
reviewed baseline. A changed artifact needs a new reviewed migration, not an
edited historical entry. A ledger entry is not a deployed migration receipt.
Existing production versions and applied history require a private reconciliation;
no production identifiers or data are added to the public ledger.

CI validates the ledger and contracts in the existing quality-matrix job. A
synthetic green result never overrides the blocked production release gate.

Each ledger entry preserves the contract snapshot. The current registry must equal
the latest snapshot for its process. New versions use distinct artifact paths,
increasing versions and a dependency on their predecessor. Historical SQL remains
tracked and hash-checked. This does not extend the qualified runtime profile.

BR-B-NBP-02 admits one more exact source under the same pure SQL profile, with
separate contract, append-only digest, parser scope checks and actual PostgreSQL
parity/ACL tests. The eight mandatory gates and production block are unchanged.

BR-B-NBP-03A admits one pure fingerprint atom. The only additional function call
allowed is explicitly qualified pg_catalog.md5 in that exact source and identity.
No network or write profile is admitted; mandatory gates and release block remain.

The owner approved TEST qualification of bounded_transport_v1. See
[TRANSPORT-PROFILE.md](TRANSPORT-PROFILE.md). The offline qualification does not
admit an application profile or weaken the pure SQL contract gate.

BR-B-NBP-03C admits typed completed capture evidence in the existing pure SQL
profile, with one exact registered dependency on B.NBP.CAPTURE.003. No new
transport or write profile, no gate waiver, no production release.

## Reusable pure procedural profile (v2)

`pure_plpgsql_v1` is a source-independent TEST admission profile for bounded
immutable, invoker, no-I/O atomic/domain functions. It requires a tracked process
contract and append-only migration digest, an empty search path, no dynamic SQL,
no arbitrary callable/relation access, formatted LOC and nesting checks, exact
artifact installation in disposable PostgreSQL, actual ACL checks, and tracked
functional tests. Dependencies, writes and network effects remain excluded.
Existing pure SQL atoms retain their stronger exact-source legacy checks.
Register subsequent pure procedural functions through the same contract/ledger;
do not add another per-provider path exception. The procedural gate is deliberately
conservative and requires review of types and expressions; static checks are not
a general SQL sandbox. Transport, persistence and orchestration are distinct
profiles; admit their actual bounded effects before use. Python and Edge runtime
profiles are supported design directions but not yet executable admission gates.

## Bounded canonical append profile v1

`bounded_canonical_append_v1` admits only reviewed Silver domain functions
with a registered append-only ledger, zero network calls, a declared maximum
of three inserted rows, and at most 30 relation reads per invocation.
The static checker allows only the canonical observation and receipt inserts
(one VALUES row per statement, no conflict action), scoped registry/queue reads,
explicitly allowlisted trusted dependencies, create-only invoker DDL and
exact ACL revocation from PUBLIC, anon, authenticated and service_role.
Dynamic SQL, updates/deletes and unbounded procedural loop constructs are
rejected; bounded query loops require exact cardinality tests and review.
The static checker is not a general SQL sandbox and does not prove runtime
cardinality or the behavior of triggers and dependencies. Test these separately.

Every registered function is installed by exact ledger digest in offline
PostgreSQL with a digest-bound synthetic dependency fixture, tested for
functional and transaction/rollback behavior, and independently checked for
effective ACL. The fixtures are not deployable dependencies. For production
require actual private dispatch/capture binding, dependency and privilege
parity, measured row/latency budgets, TEST queue resolution, rollback and
protected exact-main CD. No synthetic evidence or caller-supplied provenance
can authorize a production release. The existing pure profiles are unchanged.

## Non-activating Bronze schema profile (proposal v1)

`bronze_capture_schema_v1` admits only the exact reviewed create-only DDL for
`investment_os_internal.br_bronze_capture_v1`: one new bounded private table,
RLS enabled, explicit revocation of all API client-role access. No new role,
GRANT, existing table modification, function, source registration, data write,
network operation, or runtime activation. A parser-based exact-shape gate
rejects DDL drift; an append-only ledger binds the reviewed bytes and test.
The existing isolated PostgreSQL job installs the tracked artifact and executes
its contract test. New source scope or shape requires separate reviewed profile
changes, not a bypass. No production authorization or grant to a runtime worker
is conferred. First cutover, actual schema/ACL parity, dispatch binding and
protected CD remain separate requirements.

## Cross-cutting control-plane contracts

The three data layers remain Bronze, Silver and Gold. In the existing registry
field `layer`, `control-plane` is a component scope, not a fourth data layer.
Control-plane process identities use `C.*`, and their source belongs under
`business-radar/control-plane/`. Data-processing functions never depend on
orchestrators; the control plane coordinates registered processing units.
Graph cycle and unknown dependency rejection remain mandatory.

This increment admits only atomic, pure, immutable PL/pgSQL PLAN contracts
with no dependencies or effects, using the existing pure profile, exact
migration ledger, formatter, and isolated PostgreSQL gate. It permits no
scheduler changes, dispatch, network calls, persistence, new credentials,
permissions or production activation. Stateful control-plane profiles require
separate bounded qualification and review. Do not fork the process registry or
create a fourth data layer.

The deterministic TEST bundle admits this same C.* pure planning scope only;
no effectful control-plane artifact or production release permission is added.

## Non-activating shared execution schema

`control_execution_schema_v1` admits only the exact create-only DDL for
`investment_os_internal.br_control_execution_v1` under Control Plane audit.
Reuse the existing exact schema AST, migration digest and offline PostgreSQL
runner; no duplicate schema gate. Store generic process/slot, unique request
identity, unique claim digest, bounded expiry and terminal state. No source
bytes, business metrics, token plaintext, provider routing or grants. A row is
not authority to dispatch; a separately admitted coordinator must enforce
actual process registration, source authorization, slot budget and atomic enqueue.
The schema itself cannot enforce one-use claims or transitions; those require
reviewed effectful functions before any runtime grant or activation.

## Atomic internal execution claim v1

The exact registered `control_claim_v1` consumes one pre-reserved claim under a
row lock, checks the database clock after locking, and performs at most one
update. No new privileges, source rights, public RPC, scheduler or network.
The existing schema runner tests rollback/replay, invalid inputs, expiry and
ACL, followed by concurrent calls from two separate database sessions. Claim
consumption does not itself authorize a provider or prove caller identity.
A reviewed adapter must enforce current source authority and commit the claim
before external effects; no plaintext token is stored in this relation.

## First bounded shared dispatch and Bronze capture

The exact registered Bronze capture atom is independent of Control Plane; the
caller must bind trusted bytes to an execution. The dispatcher admits one
registered Treasury route, uses an owner-provisioned private Vault document,
requires source approval and enabled state, uses the shared planner, and
serializes the UTC slot. Queue enqueue and execution reservation share a
transaction. The gateway credential must be the project's public legacy anon
JWT (payload shape is checked, signature/project identity requires private
provisioning verification); never a privileged key. The only other queued
credential is a bounded one-use token. No source body or token plaintext in
Control Plane. Exact bytes and scope, isolated mock queue, rollback, replay,
claim handoff and ACL are tested. The mock is not a deployable dependency.

Private config is absent by default; no live dispatch is authorized by this
migration. Actual managed-egress boundary, durable Edge claim adapter,
response finalization and scheduler activation remain separate. No H.15 or
legacy scheduler changes. No production authorization.

## Shared response finalization

The shared finalizer reads the exact response ID of a locked execution and
requires a committed claim, current private approval, matching execution and
process identity, response timing, bounded body and digest. It delegates
source parsing and content persistence to Bronze; both capture and terminal
result are committed together. Revoked authority, missing/expired response,
invalid receipt and adapter rejection fail closed. Disabling new dispatches
alone does not revoke already approved completion. No source-specific attempt
table, new scheduler, grants or canonical publication. The existing CI runtime
runner executes the integrated lifecycle against isolated synthetic transport.
The deployed Edge worker and its narrowly scoped claim bridge are still required.

## Shared Bronze capture scope v3

The existing exact-shape gate and append-only migration ledger admit one further
non-activating TEST schema revision: the exact BLS historical JSON source URL,
media type, parser version and 256 KiB size cap. Treasury and DOL predicates,
content-addressing, timestamps, RLS and ACL remain unchanged. The schema accepts
opaque bytes only; it is not source authority, JSON validation or canonical
fact admission. BLS history is separately normalized as latest-vintage research.
No runtime grant, network, scheduler, canonical writer or production release.

## Shared Bronze NBP historical source scope v4

Extend only the existing capture constraint from v3 to the fixed eight Table A
history API URLs and three annual CSV archive URLs. Bound each body to 512 KiB,
keep distinct source profiles, canonical media, parser version, generated digest,
RLS and existing ACL. This scope cannot authorize requests, writes or a daily
schedule; durable capture must use separately reviewed trusted execution.
No production approval. Existing Treasury, DOL and BLS profiles are preserved.

## Control Plane finalizer v2: pg_net transaction clock semantics

Actual hosted TEST on pg_net 0.20.4 showed response `created` (default now())
preceding the committed claim, while the receipt's acquisition timestamp
followed the claim. Treat created as the transport transaction timestamp,
not completion time. Retain the request-to-expiry bound on created, the
post-claim acquisition-to-expiry bound, 60 second time separation limit,
exact request and receipt identity, digest, body limits and current authority.
This append-only version preserves v1 and its historical contract. The v2
regression reproduces the observed timestamp ordering and rejects a
pre-request transport clock, pre-claim acquisition and expired acquisition.
No role, route, schedule, source or production changes.

## Shared scheduler entrypoint v1

One private invoker tick coordinates the first registered Treasury route.
It takes the same advisory lock as dispatch and inspects at most two pending
rows. Multiple pending rows fail closed. A pending attempt is finalized through
v2 even when new dispatch is disabled; the finalizer enforces current approval.
Otherwise delegate to the registered dispatcher. At most one action per tick;
unexpected exceptions roll back and propagate. No new grants, schedule, source
rights, direct network call or legacy changes. The scheduler binding itself
is separate infrastructure admission. Future routes must preserve bounded
cardinality and isolate failures, not add per-source schedules.


## Proposed reusable pure JSONB batch profile (TEST only)

The `pure_jsonb_batch_v1` proposal uses the same process registry, immutable
migration ledger, DDL identity, formatter, and offline PostgreSQL runner.
The existing `pure_plpgsql_v1` admission remains unchanged. This batch
profile accepts Bronze/Silver deterministic transforms with zero relation
reads, writes or network calls; local JSONB rows and nonrecursive lexical
CTEs only. The new AST gate rejects relation access, data-changing CTEs,
implicit clocks, dynamic statements and unqualified callable identities.
Only approved pure builtins and explicitly mapped earlier pure process
dependencies are admitted. The latter must match the exact prior migration
identities and hashes; the runtime runner installs those bytes before the
candidate, in a disposable database. API roles including service_role have
no execute grant. Resource bounds and determinism require actual negative
and replay tests; static analysis is not a general SQL sandbox.

The ETFIQ pilot is a draft TEST-only use of this profile. It does not admit
new source rights, raw HTML retention, capture persistence, a route, a
scheduler or canonical writes. The shared writer/capture profile and actual
trusted response lineage remain separate. Final shared registry merge is
coordinated by P07 and requires successful CI and reviewed exact artifacts.

## Shared market capture schema qualification (proposed TEST only)

The exact v6 capture constraint preserves every v5 source predicate and
adds only four fixed ETFIQ page URLs with a derived-computed JSON media
type, parser version 1.0.0 and 64 KiB cap. This is storage shape, not
source authority or validation of contents; the licensed-field gate and
trusted finalizer remain mandatory. No EODHD raw-retention authorization.

One shared retrieval event relation is cross-cutting Control Plane audit
metadata for a single-response execution, not a fourth data layer or a
second scheduler. An execution and unique request identify an event;
capture FK links deduplicated content. Response hash basis distinguishes
original entity bytes and decoded HTTP text. The exact source-specific
linker must validate the correspondence of execution/request/capture,
actual response, authorization and timestamps in a locked transaction.
Foreign keys do not prove that authority. No grants, transport admission,
writer, canonical publication or first cutover. The existing exact schema
runner and ledger remain mandatory; no generalized schema exemption.

The legacy create-only production Bronze package remains frozen at v4 and
continues to reject v6. The offline rehearsal alone verifies that rejection,
then rehearses the byte-identical frozen package against a synthetic v4
reference; the exact v6 migration runs in the separate schema rehearsal.
This is not a production release generator or approval for an in-place
upgrade. Later unrecognized successors and invalid v6 identity fail closed.

The public TEST evidence bundle admits the exact retrieval metadata
contract C.SHARED.RETRIEVAL.001 at its one registered source path, with
the same reviewed schema profile, TEST_ONLY status and migration digest.
Other identities, paths, effects and active status remain rejected.
This changes neither protected production authorization nor the frozen
create-only release generator.

## ETFIQ bounded capture I/O qualification (TEST only)

Use the existing exact bounded runtime profile, not a generic write gate.
The private computed store performs at most one content insert and one
match lookup (two relation operations), the private reader one lookup.
Both require the already admitted computed envelope function and v6
shared capture schema. Zero network calls; no source authority or event
publication. CI requires the complete pair, exact digests and existing
schema rehearsal; tests perform deduplication, explicit cutoff rejection,
replay and rollback. Trusted request-to-event binding remains separate.

## DOL dated history schema qualification (TEST-only proposal)

Reuse the existing exact schema gate and disposable PostgreSQL runner.
The cumulative v7 capture scope retains all v6 predicates and admits only
two exact URL/length/SHA256 combinations under a distinct history-only PDF
profile. No broad PDF retention, dispatch, quota or rights change. The
cumulative source-domain DDL is 102 formatted nonblank lines; classify it
as domain within the existing 200-line limit, not a generic atomic exception.
The second exact create-only shape is a private Silver research table with
FK lineage, unique capture/date and enforced false canonical and PIT flags.

This SDLC-only proposal admits no application artifacts. A separate
append-only registry/ledger PR must exercise the exact bytes with the
existing runner, preserve prior scope and reject altered documents and
authority flags. Owner review of this narrow schema qualification is
required before merge. The actual immutable originals and private release
evidence remain outside public Git; protected deployment and the guarded
data replay package are separate. No runtime, scheduler, grants or production
authorization.

## P07 trusted Treasury retrieval finalization (TEST-only proposal)

Qualify the exact successor to the Treasury finalizer, not a generic caller
supplied event writer. Reuse the current bound pg_net response, route approval,
committed claim, execution lock, original HTTP bytes and digest checks.
The only new effect is append of one durable retrieval event, bound to
the same execution/request, capture and actual acquired timestamp before
the terminal update in the same transaction. Content deduplication remains
independent of execution identity. No event on invalid response; a write
conflict rolls back the transaction. Terminal replay returns the prior state,
including historical v2 executions without retroactive event fabrication.

The candidate is exact-digest qualified, SECURITY INVOKER, private, no new
grants or transport. Separate application admission adds the source and
synthetic parity fixture, exercised by the existing isolated schema runner.
Owner approval of the shared-runtime qualification and later protected
activation is separate. This does not admit ETFIQ/EODHD profiles, change
the common scheduler or allow production writes.

## P07 ETFIQ execution and terminal guard (TEST-only proposal)

Separate exact v4 transport DDL (73 lines) from the exact ETFIQ trigger
guard (86 lines). Both are atomic schema artifacts, not activation.
All v3 transport constraints remain. Four fixed ETFIQ page process IDs
are reserved only with an immutable, canonical, bounded occurrence scope.
The terminal guard requires execution/request/event/capture correspondence,
the fixed process-to-page URL, computed media/parser identity and ordered
acquisition and recording times. It forbids a successful transition with a
foreign page/source, a failure after successful retrieval, and terminal
mutation. A trusted transport adapter must separately establish the actual
response; the guard does not attest caller-supplied digests. Both schema
profiles must be rehearsed together in the existing isolated runner.
No scheduler, route, rights, generic event API, canonical writes or PROD
activation. Explicit owner review of this narrow qualification is required.

## P07 ETFIQ read-only proof qualification (TEST-only proposal)

Use the existing exact bounded runtime profile, not a generic procedural
or clock exception. The two private, atomic validators have no writes or
network calls. The batch scope validator reconciles the original occurrence
union and exact reserved request set, with a bound of 512 occurrences and
four requests. The page proof uses explicit finite as-of time and checks
terminal execution, actual receipt/request identity, correct capture and
response digest, or a terminal failure with no fabricated capture evidence.
It is not a full receipt scope or queue/authority validator; the trusted
binder and settlement still own those checks.

Pin both source digests and the synthetic dependency and parity fixture
digests. The existing disposable schema runner must admit and run the
pair together against the v4 execution and event guard. No independent
generic event writer, scheduler change, route activation, grant or PROD
approval. Owner review of this narrow SDLC profile is required before merge.

## P07 ETFIQ settlement read proof qualification (TEST-only proposal)

Two additional private atomic validators, zero writes/network, explicit
finite as-of. The receipt set validates every selected terminal-page receipt,
exact occurrence and transport proof, and historical queue resolution for
successful receipts. Failure scope chooses the newest currently eligible
vintage per code, defers older eligible targets and excludes revoked authority.
The caller owns trusted cutoff and locking; no attempt write or finalization
is admitted. Both profiles depend on the existing read proof pair and run
with exact pinned synthetic dependency and parity fixture in the disposable
runner. Actual queue regression remains separate. No clock exception, new
authority, routing, scheduler or production activation.

## P07 ETFIQ audit and monitor projection qualification (TEST-only proposal)

Reuse the existing exact bounded runtime profile. Two private read-only
functions consolidate admitted batch scope and receipt proof; neither has
writes, network calls, implicit clocks or new grants. Both use a finite
explicit cutoff and fail closed on future dispatch/page terminal state,
invalid markers, disposition/receipt mismatch or unavailable evidence.
The monitor converts exceptions into an explicit evidence gap, never a
successful empty result. It does not activate or replace the existing
worker audit or runtime health consumers.

Pin exact source and fixture digests; require both profiles and the four
previously admitted validators in the disposable schema runner. Test
pending, verified receipt and vintage, replay, forged scope/digest, cutoff,
missing input and private ACL. A hosted regression with exact validators
and synthetic relation shapes passed; exact v7/v4 schema rehearsal in CI
and full multi-page consumer regression remain required. The read budget
is a conservative declared relation-operation envelope, not measured query
latency. Maximum batch scope remains 512 occurrences and four requests.
No effect expansion, scheduler, route, canonical write or production
approval. Separate application admission and explicit owner review required.

## Treasury shared tick v5 (exact TEST-only qualification)

Reuse the bounded runtime checker for the exact v4 successor: replace only
Treasury's finalizer call with the admitted v3. NBP/BLS ordering, transport,
locks, private invoker ACL, existing scheduler and source rights are unchanged.
Budget inherits v4 with one additional event write and one additional read
allowance; no increased network bound. The existing disposable Treasury routing
fixture and separate real NBP/BLS function regressions exercise the exact digest
with synthetic transport. This profile PR admits no SQL or migration; the next
functional PR registers the exact bytes and runs the same gates. No generic
profile or gate relaxation, no production authority.

## P07 ETFIQ terminal failure receipt binding (TEST-only qualification)

Exact private trigger function, existing bounded runtime checker. Reuse the
admitted failure-scope and page-proof profiles. The binder locks the existing
terminal execution and derives receipt provenance from its authorized scope,
not caller-supplied evidence. Null status/provider/key are rejected explicitly.
It only mutates NEW in the trusted caller transaction; no independent table
writes, retrieval event, network call, new grant or installed route.

Pin source and focused fixture digests; isolated runner uses the registered
capture/execution/guard schema and admitted read proof dependencies. The fixture
attaches the function to a synthetic receipt table only and removes its trigger
at the end. Hosted rollback test PASS on exact v7/v4, real guard and validators,
synthetic queue/receipt shapes: eight invalid cases, revoked authority, valid
selected newest vintage, proof before/after terminal state, private ACL and
zero retrieval events. No provider traffic or actual receipt-route parity.
Read budget is a conservative envelope, not a measured latency claim.
Separate functional TEST admission and actual routing qualification required;
no first activation authorization. Independent review NOT_PERFORMED.

## P02 ETFIQ event binding read qualification (TEST only)

Qualify the exact private read-only event binder, not a generic writer.
It accepts one execution, a finite caller cutoff and up to 512 validated
candidate occurrences; reads the actual event/capture/execution and existing
computed reader. Uses admitted pure projection and binding dependencies.
Returns at most 55 dispositions for one sector page; select exact vintage
before newer/older alternatives; missing family is explicit INVALID_SCHEMA
with no projected fact. Caller remains responsible for target authority,
trusted response acquisition, page scope and locking.

Pin exact source and fixture hashes. Reuse existing schema runner and
real cumulative v7 capture/v4 execution plus retrieval and terminal guard.
Install exact prior pure dependencies, exercise full/price-only/flow-only
capture with 59 candidates, 55 dispositions, replay, cutoff before event
and terminal completion, private ACL and cleanup. No HTTP, canonical writes,
permission or route changes. Functional admission is a separate append-only
registry/ledger PR. Federated scoped promotion, no production authority.

## P02 ETFIQ receipt verifier qualification (TEST only)

Qualify the exact private read-only verifier, not the writer or a generic
receipt proof. Require finite ordered cutoffs and one execution identity,
1..55 unique dispositions within 256 KiB, exact receipt cardinality,
timestamps, provenance, source, status, fact identity and legacy Gold
input predicate. No writes, implicit clock, network or new grants.
The declared read budget bounds direct relation operations and per-target
fact/predicate calls; actual predicate cost remains a separate integration
and performance check. Caller owns trusted binding and authorization.

Pin the exact source, fixture, dependency fixture and both previously
qualified pure helper migration digests. The disposable schema runner
rehearses the exact verified bytes with only a temporary namespace remap,
in a single psql session, on synthetic receipt/fact relations and a
synthetic legacy validity predicate. Positive saved/matched/failed set,
reordered replay, 19 invalid cases, private ACL and final count checks.
This is not actual receipt-trigger or Gold certification. Existing hosted
rollback evidence is recorded in #133. Separate functional admission and
exact CI required; no production authorization or gate weakening.

## P02 ETFIQ page receipt binding qualification (TEST only)

Qualify the exact private trigger as a Control Plane adapter. It validates
immutable dispatch scope and current source authority, reads the real event,
rebinds the selected target and validates new or matched fact and notes.
Only NEW is mutated, no independent writes or network calls. Reuse the
admitted event binder and pure helpers. Pin source and focused fixture bytes.

The isolated runner reuses the actual admitted execution/capture/event and
guard, with synthetic application relations and queue/validity doubles.
Attach the exact trigger to a temporary receipt table only. Test saved,
matched and stale failure, forged status/notes/fact, revoked authorization,
lineage, private ACL and cleanup. This is not actual queue/Gold parity or
legacy trigger routing certification. Read budget is a conservative direct
relation envelope, not measured cost of nested validators. No activation,
new rights or policy relaxation. Separate functional admission follows.

## P02 ETFIQ atomic writer qualification (TEST only)

Qualify the existing private 127-line orchestration function at the Control
Plane boundary. Reuse the exact Event Binder, Page Receipt Binder, Receipt
Verifier and pure helpers. One page, up to 55 new facts and 55 receipts;
lock authority/facts, reject revoked or conflicting inputs and partial
replay, verify every receipt before returning. No terminal state write,
network, new grant, route or archive change. The caller owns the transaction.

Pin source and focused fixture bytes. The disposable runner reuses the actual
admitted event/capture/execution guard and exact trigger/verifier; only the
application-side relations and queue/validity predicate are synthetic.
Test saved/matched/stale dispositions, missing trigger, revoked authority,
existing conflict, injected rollback, partial replay and terminal replay.
The 110 write envelope is a cardinality bound; the read envelope is a
conservative estimate, not measured query cost. Full-page performance,
actual queue/Gold, routing, concurrency and hosted durable TEST are separate
gates. No policy relaxation or production authority.

## P02 ETFIQ transport preparation qualification (TEST only)

Exact private Control Plane orchestration of the existing transport response,
one locked dispatch, one request, four bounded approved URLs, at most 512
candidate occurrences and 55 computed rows. No HTTP, independent data write,
new grant or route. Owner approved absolute dispatch + 10 minute deadline
on 2026-12-14; late available and missing responses expire, with terminal
failure accounting in the separate finalizer. No additional requests.

Pin source and focused fixture hashes; reuse the three canonical pure helpers.
Offline CI uses temporary synthetic dispatch, queue, transport and parser
doubles; it exercises adapter control flow, not production parsing parity.
Hosted TEST with actual unchanged legacy parser definitions is separate
evidence. Private parser catalog definitions are not committed. Require exact
parser identity and actual queue/receipt parity before runtime release.
Declared read budget is a direct relation-operation estimate; full-page
performance, concurrency, durable TEST and protected CD remain separate.
No production authorization or gate weakening.

## P07 ETFIQ terminal failure attempt qualification (TEST only)

Qualify the existing private page-failure attempt atom from #148. One bound
receipt, current terminal execution, exact occurrence and transport proof;
serialize by shared ETFIQ and occurrence advisory locks, reject stale or
conflicting attempts, append at most one existing-ledger row. No archive,
retrieval event, observation, route, network or grant changes. The caller
owns the outer page transaction. Read budget is a conservative envelope.

Pin exact source and fixture hashes. Reuse the registered v8/v4 schema,
read/settlement proof and failure binder fixtures. The isolated CI runner
uses the existing pinned synthetic Warsaw slot function, synthetic queue,
receipt and attempt tables with PK/FKs and binding CHECK, and rolls the
whole attempt rehearsal back to a savepoint. Hosted #148 separately tested
the actual private slot function and attempt identity trigger. CI does not
copy or certify those private definitions. Focused fixture covers terminal
transport failure, replay, forged digest, same-slot conflict, manual conflict,
retry-wait, ACL and zero archive/retrieval events. Successful transport with
failed page dispositions and integrated contention remain separate gates.
Functional admission is separate; no PROD authorization.

## P02 ETFIQ dispatch reservation qualification (TEST only)

Qualify the existing exact #133 private reservation trigger. One original
DUE dispatch, at most four approved page request identities and 512 due
occurrences. Recheck authority and queue, reserve at most four executions
with the approved ten-minute expiration, preserve the original target set
in the inserted log row. No additional HTTP, archive, grant or route.
The enclosing dispatch owns the transaction; SMOKE is unchanged.
The read budget is conservative and the write budget covers four execution
rows, not the caller's log insertion. The mixed function/revoke/trigger
artifact is pinned as a whole; installation is activation-only.

CI clones the already qualified v4 schema into temporary tables, installs
the exact retrieval schema and terminal guard, and exercises synthetic
queue/authority/dispatch relations. Positive four-page reservation, global
request collision, duplicate/missing targets, revoked authority, invalid
URL, daily cap, ACL, and rollback. Fixed Warsaw prior-day fixture avoids
a midnight boundary. Actual queue/transport composition is separately
qualified on hosted TEST; no durable activation. No policy relaxation.
Separate functional admission follows.

## P02 ETFIQ trusted capture qualification (TEST only)

Exact previously hosted-tested capture source, preserving the existing symbol.
Control Plane orchestration reads the bound execution and calls admitted
Bronze storage/read functions and prepare adapter. At most one computed
capture and one retrieval event, no HTTP, terminal write or new authority.
The 64 direct/transitive relation-read estimate is a conservative budget;
full-page performance and production transport remain separately gated.
CI uses cloned shared schema and exact registered dependencies with synthetic
SPY parser, checks identity, pending, HTTP error, revocation, rollback,
replay, scope and ACL. Prior four-page actual-parser hosted parity is distinct.
Separate functional admission; no production installation or route.

## P02 ETFIQ page finalizer qualification (TEST only)

Exact previously hosted-tested successful page orchestration; preserves
capture/event, fact/receipt and terminal transition in one transaction.
Bounded composed writes: 2 capture/event, up to 110 writer, 1 execution.
Read budget 4100 conservatively sums admitted dependencies and local reads;
full-page performance and actual transport remain separately gated.
Focused CI uses exact admitted functions with temporary application relations
and synthetic SPY response/parser. Proves pending, invalid response, revoked
authority, partial prior, unbound receipt rejection, rollback, replay and ACL.
Failure settlement and batch route are separate. No runtime install or PROD.

## P02 ETFIQ transport failure finalizer qualification (TEST only)

Exact pinned #148 transport failure composition. A failed page has no
capture or retrieval event. A valid response cannot be finalized as failure;
any transient capture/event from that rejected call rolls back. Up to 55
selected indicator receipts plus one terminal transition (56 committed writes).
Read budget 1200 is an estimated conservative composition of capture,
scope and per-receipt binder budgets; full-page performance remains gated.
Reuse the page finalizer's synthetic application fixture and exact admitted
capture, failure scope, binder and proof. Five isolated scenarios cover HTTP
failure, adapter rejection, expiry, revoked authority and deferred targets,
including newest eligible vintage, rollback, replay and private ACL.
Failure attempts, batch settlement and route activation remain separate.

## P02 ETFIQ exact batch finalizer qualification (TEST only)

Qualify the existing #148 batch settlement function without changing its
bytes. One private orchestration over admitted execution, dispatch scope,
receipt set and attempt atom; at most 61 bound occurrence attempts and one
batch marker update. No HTTP, archive, observation, route, scheduler or
permission change. The read envelope (6000) is an estimate, not measured;
full 61-target runtime and hard deadline are separate release gates.

The focused fixture reuses the actual admitted scope, terminal receipt
proof, failure binder, receipt set, attempt atom and audit. Synthetic
success receipts and queue exercise PENDING, VERIFIED, PARTIAL, FAILED,
SKIPPED, unaccounted target rejection, rollback, replay and private ACL.
The runner checks exact dependency ledger identities and executes under a
savepoint on the disposable database, with the attempt tables and Warsaw
slot fixture recreated only inside that savepoint. Hosted full-route
composition and actual queue/trigger, concurrency, DR04/05 and protected
CD remain separate. Functional source/fixture admission follows separately.

## P02 ETFIQ exact batch route qualification (TEST only)

Qualify the existing exact #148 private route over admitted page, transport
failure and batch finalizers, original scope and terminal audit. No source
requests, archive, scheduler, grants or Gold changes. The conservative
514-write and 28000-read envelopes are composed estimates, not measured
full-batch performance. Actual route contention, full 61-target workload,
real queue and parsers, deadline and hosted TEST remain release gates.

The focused isolated two-page fixture uses exact registered SQL remapped
to temporary clones, synthetic queue/slot/parser/HTTP, actual reservation,
capture, event, fact, receipt binders, attempts, settlement and audit.
Exercise empty pending, partial pending, HTTP failure, rollback at both
success and failure boundaries, terminal replay, corrupt proof and ACL.
No durable application writes. Functional registration follows separately.
