# P02/P07 — atomic ETFIQ dispatch reservation rehearsal

Status: TEST candidate only; not a registered migration or active trigger.
Parent main 294936267ecb72525381e5241700adaec35e1c0b.
Independent review NOT_PERFORMED.

## Existing baseline and proposed integration

Read-only catalog verification: existing ETFIQ tick obtains the provider
advisory transaction lock, selects due occurrence IDs, issues at most
one request per necessary approved page, inserts one DUE log row and
returns. It currently does not populate original_due_ids at dispatch.
The existing daily cap and slot identities remain unchanged.

Proposed private BEFORE INSERT trigger on that same log, only DUE
REQUESTED, reuses the same transaction lock and exact request IDs.
It checks slot/key, same Warsaw day, one DUE batch per day, exact
four permitted page URLs, unique positive request and original scope
IDs, aggregate cap 512, current enabled/free/approved source authority,
ready timestamps and due status at dispatch. Set-based partition by
exact URL reserves all page executions and persists original_due_ids
in the same transaction. Global request exclusion and per-page
scope guards stay in force. No new HTTP call, scheduler or queue.

The trigger verifies all IDs selected by the existing dispatcher;
it does not independently prove that the dispatcher selected every
eligible queue item at its original selection timestamp. The actual
tick was read but not modified or executed in this rehearsal.
No historical scope is fabricated.

## Artifact hashes and test evidence

- `tests/fixtures/etfiq_dispatch_reservation_candidate.sql`: `04d69da72c2255d5a71ef704848305da2af230cb13eff886515af0e3345306c5`
- `tests/fixtures/etfiq_dispatch_reservation_parity.sql`: `5b1ccea6601a4cade7cd62cccea19b4a05c32773225d776d58b208026d3a4c02`

Hosted TEST with actual registered execution v1/v2/v3 and capture v1/v6,
candidate execution v4 and scoped guard, actual shared event schema,
synthetic queue/approval/log fixtures (including log slot uniqueness).
Four page reservations, five original occurrence IDs, two sector dates,
eight rejection scenarios: missing page, duplicate occurrence,
unknown occurrence, collision with a pre-existing pair request,
wrong URL, duplicate request ID, revoked source, daily cap. Atomic
rollback of reservation verified on rejected inserts. SMOKE unchanged.
Final temporary counts: five executions (one pre-existing pair and four
pages), two log rows (DUE and SMOKE), five targets. No actual provider
request or durable installation.

## Remaining

P07 must review actual tick selection timestamp/complete scope,
trusted transport and source authority, guard immutability and rollback
with the actual dispatcher, replacement finalizer and receipt routing.
This hook must NOT be installed in isolation with the legacy finalizer.
Real concurrent execution, fresh durable TEST, CI qualification and
protected CD remain open. No source rights, Gold, scheduler or PROD change.
