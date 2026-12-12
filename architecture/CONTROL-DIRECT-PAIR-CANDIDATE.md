# Shared direct HTTP pair — TEST candidate for issue #96

## Design

Keep the existing shared execution table and one scheduler. An additive version
distinguishes existing claimed Edge receipts from direct paired HTTP transport.
One logical execution owns two distinct positive request IDs, two distinct
roles, and the expected calendar date. No fabricated claim is needed for
direct transport. Existing Edge routes retain their claim requirement.
A GiST exclusion over two singleton request-ID ranges enforces cross-role
uniqueness in the same relation; it needs no new extension or sidecar queue.

The schema enforces identity and state shape, not successful response evidence.
Only a reviewed private dispatcher may reserve an actual authorized pair.
The finalizer must lock the execution, verify both bound responses, current
authority, exact route and occurrence, deadlines, media and size; delegate
parsing and capture to Bronze and atomic qualified publication to Silver.
Missing responses stay pending until expiry. Failure is terminal and auditable.
A direct-pair success must reference durable evidence, not a caller assertion.

## Compatibility and scope

Existing rows use EDGE_CLAIM and RECEIPT defaults. The original claim function
cannot claim direct pairs because their claim digest must be NULL.
No grants, new schedule, new source rights, network requests or production
activation. No claim that this SQL template is an admitted migration.
Before promotion: register exact reviewed DDL in the append-only ledger;
qualify dispatcher and finalizer effects, shared scheduler routing, TEST
rollback, source approval, canonical USD receipt parity and protected CD.

## Tests

Use the original execution schema and claim function, apply the candidate
inside the isolated PostgreSQL runner, test cross-role request collisions,
invalid pairs, missing claims on Edge, denial of Edge claims on direct
pairs, RLS and client ACL. Roll back the entire test.

## Hosted TEST evidence

On 2026-12-12 at 20:22:49 UTC the candidate and fixture passed on actual
hosted PostgreSQL 17 in a rollback-only transaction. Both collision directions,
equal IDs, missing role and date, a fabricated claim, missing legacy claim,
legacy success without a claim and denied client access were rejected as
expected. The original claim function refused a direct pair. Readback restored
v1, the one existing execution, and zero pending executions. No HTTP or live
source write occurred. CI remains mandatory for the exact updated commit.

## NBP dispatcher candidate

The new dispatch function derives the date and occurrence ID from the existing
canonical due queue, shares the legacy NBP lock, rejects concurrent legacy
operation, enforces both source approvals and the two-pair Warsaw-day budget,
and enqueues exactly two fixed HTTPS requests in one transaction with the
shared reservation. No real request is made in CI. The V2 USD authorization
marker is deliberately absent in the existing deployment: the legacy ingest
function verifies an old paired-worker payload and the old USD-only API URL.
Do not fake that provenance. A separately reviewed canonical receipt adapter
must support the actual dated Table A URL before any route activation.

## Pair completion precondition

The shared read candidate locks the exact execution, rechecks source authority
and the due occurrence, and checks both HTTP identities, status, media, size
and transport timestamp. It returns READY only when both are present within
the deadline; no body or success status leaves this gate. Dispatch disabled
still permits approved completion; revoked approval blocks it. The direct
pair timeout is ten minutes to permit the five-minute shared tick cadence.
Use first database observation time for decoded UTF-8 bytes, not a fictional
provider publication timestamp. Bronze capture and canonical receipt must
still commit in one outer finalization transaction.

## Registered TEST-only Control Plane contracts

The shared execution schema v2, exact NBP dispatcher and exact response reader
are registered with append-only migrations, fixed digests and explicit resource
budgets. The existing claim and Treasury tests run on the expanded shared
schema. The two NBP runtime profiles use their own isolated paired transport
fixture after exact digest checks. No production authorization or scheduler
activation is implied.
