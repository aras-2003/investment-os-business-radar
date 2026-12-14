# P02/P07 — common retrieval event candidate (TEST only)

This proposal is stacked on the ETFIQ persistence draft #133. P07 owns
the common schema, transport, process identity and dispatch admission;
P01 owns EODHD source-specific validation. No shared application schema,
scheduler, permissions, source authority or production state was changed.

## Contract

One metadata event per distinct control execution and control request.
Existing capture bytes remain deduplicated by (source_profile, body_sha256).
Event references existing execution and capture via FKs; execution_id is
the PK and control_request_id is unique. Store the exact response hash,
hash basis, retrieval timestamp and actual event recorded timestamp.
No response body, computed rows or credentials in the event relation.
Source profile and URL are obtained from the referenced capture.

ETFIQ: DECODED_HTTP_TEXT_UTF8, response digest is not the computed-body
digest. EODHD: ORIGINAL_HTTP_BYTES, response digest must equal the
stored original bytes digest. The EODHD control request identifies
the Edge invocation, not the underlying vendor request; source-specific
worker proof/reservation must remain separately verified.

Source-specific private finalizers must prove the exact registered
process, approved route, request/response, parser result, source rights
and due scope. The proposed generic linker is not that authority.
It locks the execution, checks request, capture, time and transport
shape, checks EODHD capture result reference and byte digest, and inserts
one event or returns 0 on exact replay. Changed replay fails closed.
For ETFIQ only a REQUESTED execution may create a new event. For EODHD
a validated SUCCEEDED capture execution is required. No update.
ETFIQ DIRECT_ETFIQ_PAGE is a provisional TEST transport label only;
it is not admitted by the current shared execution constraints.
Exact registered process IDs and page dispatch mapping remain P07 work.

ETFIQ source-local Silver binder now reads event metadata by execution
identity and checks captured body, event availability, request identity
and execution state. Existing projection and occurrence selection remain
unchanged. Explicit target snapshot must still be loaded and authorized
transactionally by the source-specific finalizer. A successful binder
result alone does not publish facts or certify the underlying HTTP.

## Proposed exact artifacts

| Artifact | SHA256 |
| --- | --- |
| tests/fixtures/shared_retrieval_event_dependencies.sql | d1f944e00432c202f7036e6237589d0cc0d147bac0f67a742dbe2c53fdd231e3 |
| tests/fixtures/shared_retrieval_event_schema_candidate.sql | aca2d953cfba9dad6dcc6dac2d706f0523df063998681117a6a211a8548cffd9 |
| tests/fixtures/shared_retrieval_event_link_candidate.sql | 32d341822c9465b5f8ebdb787ed7ab650d4d1428efef5b72f75ef455e6014823 |
| tests/fixtures/shared_retrieval_event_parity.sql | e0419deaad6c148f41e084dfd9038a1a5fe41be1e62c8f2139744fb2c6009971 |
| business-radar/silver/etfiq/bind_event_v1.sql | ab65616697b636ed129aff8117a48ab906b1aea682c1bb0a7dc2689c194d2cc5 |
| tests/fixtures/etfiq_bind_event_parity.sql | 21eb56649ed45b6506e7568f44708204d03351be9966d3376feaa9ca62c3c153 |

Proposed schema and linker are intentionally under TEST fixtures rather
than registered shared migration paths. The synthetic dependency is not
the production control-execution DDL. It models relevant columns with
unique execution/request IDs and the proposed transport. Shared admission
must reconcile the actual unique process/slot and disjoint request constraints.
The event linker is private invoker with explicit timestamps, two bounded
identity lookups, prior-event lookup and max one event insert, zero network.
Silver binder is a private STABLE invoker with one event/execution/capture
join and dependencies on the existing read and bind functions, zero writes
or network. All API roles revoked; schema RLS enabled. No grants added.

## Hosted TEST evidence

Actual PostgreSQL hosted TEST, temporary namespace and ON COMMIT DROP.
Common event fixture used synthetic content (not vendor data and not a
test of parser rights): 4 distinct events, 2 captures, 2 original-byte
and 2 decoded-text hash bases, replay 0, unchanged event timestamp,
changed hash/identity, wrong profile, wrong timing, terminal new event,
rollback and ACL rejected as intended. Measured event relation and
indexes 49,152 bytes for 4 rows; this is a small-test relation size,
not a production capacity estimate.

ETFIQ synthetic composition used the exact prior computed/store/read/
projection/bind candidates plus event linkage: 2 events / 1 capture;
later event hash, request and timestamp returned; repeat equal;
pre-event cutoff and failed execution rejected; ACL PASS.

Read-only real retained latest automated batch: 61 rows, 144 historical
eligible targets. Four actual retained page projections processed through
candidate capture store, synthetic event record, event-aware Silver bind.
4/4 event links, 61/61 EXACT_VINTAGE, 61/61 canonical values and metadata
equal, exact occurrence ID set equal to legacy, missing/extra/duplicate 0.
Every event replay inserted 0; binder output deterministic; historical
retrieval cutoff was rejected because event was newly recorded in TEST.
First comparison query failed on ambiguous JSONB subtraction; corrected
and repeated successfully. No real fresh HTTP response body or transport
identity is claimed. Private retained data never entered the public repo.

Independent post-test readback: 0 temporary functions/tables, 0 durable
ETFIQ captures, 0 canonical TEST observations; durable shared event
table absent. No concurrency test, trusted source-specific finalizer,
actual shared execution admission, canonical writer or production release.
Independent review NOT_PERFORMED.

## Integration decision

P07 to reconcile this single event contract with #126 source-local EODHD
proposal; avoid two source-specific event tables. Qualify exact process
identities and source-specific transport proof, then shared schema and
bounded linker. Keep EODHD source symbol/window validation and ETFIQ
per-page authorized due scope at their own adapters. Only after that
admit event-aware Silver and implement atomic canonical receipt/fact write
using the existing scheduler. Existing legacy ETFIQ receipt trigger still
requires repeated group_payload; no change before a trusted scoped route.
No new provider request, quota, rights, scheduler, Gold or PROD writes.
