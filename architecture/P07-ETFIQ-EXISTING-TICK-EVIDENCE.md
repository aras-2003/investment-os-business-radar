# P07 G2 — existing ETFIQ tick integration rehearsal

Status: TEST-only draft; not installed, not qualified for release.
Exact tested head 6094a076d4d23af93c670f2ceee5438d483c5956; current main d9ecae544afc496b8770a94ebf93446e617a9291.
Direct route entrypoint at a725c8ec1821211b43856c28340b8d4bebfec4b1:
PASS_P07_EXISTING_TICK_BATCH_ENTRYPOINT. Mixed synthetic transport with
three ready pages and delayed fourth page: 60 facts/61 receipts/one retry/
three events, zero global archives. Pending and terminal replay, injected
rollback, forged finalization rejected.

Exact existing tick definition read from PROD catalog; baseline SHA256
08348cf868d5cc65cd8eac65fb7e4a6632e85ee0c2965604bc5d40f0b92d7174.
P07-ETFIQ-TICK-PATCH-DRAFT.json: two unique literal replacements,
no copied private full function. Patched definition SHA256
ae466cdcd94ab411225dd988f7870bde8f5a2249dc24ded4c3d76315742e2115.
Actual patched tick rebound to isolated temporary TEST dependencies,
existing parser, queue, slot, global validity and archive identity
definitions read from PROD; synthetic HTTP only. Legacy row seeded
before reservation trigger installation; no disabling triggers.
PASS_P07_EXACT_EXISTING_TICK_PATCH:
61 receipts, 60 facts, one attempt, three events, zero global archives,
one legacy row archived through the unchanged legacy branch. Empty
pending, partial pending, forced rollback, delayed HTTP 503 and terminal
event-bound exclusion from legacy archive path all passed. To exercise
archive selection in the same disposable transaction, fixture adjusted
finished timestamps on the synthetic terminal log only, not event
history or persisted production rows. Everything rolled back.
Not a live HTTP, actual scheduler, durable TEST or PROD deployment proof.

The four read-only qualification PRs were restacked without SQL changes
on main d9ecae5 after Treasury #149 merge:
#150 f7a0f85407cf02c57422844cfa570a7cb2aee1ff CI 49180137908 8/8;
#151 95fba3029e888c2340385bf3c5fccfe08cb94c7c CI 49180159838 8/8;
#152 5acb76e9ee87f1dbe5986f9f5a84eb030d3674 CI 49180182132 8/8;
#153 91fde483004a7871805135eafd58ba77c1349b0a CI 49180205541 8/8.
Main CI 49179402047 8/8. Owner TEST qualification remains pending.
Initial bulk restack exceeded tool call limit; no refs changed on that
attempt. Subsequent individually checked restack succeeded.

Remaining: exact bounded runtime/writer and trigger qualification;
actual legacy worker_receipt_audit and runtime_health integration;
drain legacy pending work and bind reservation installation to protected
route cutover; real HTTP/concurrent sessions; DR04/05 and protected CD.
Do not activate the tick without all gates, no scheduler or source-rights
change. Independent review NOT_PERFORMED.
