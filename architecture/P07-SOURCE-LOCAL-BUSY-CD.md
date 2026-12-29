# P07 source-local BUSY — protected release admission

This SDLC-only change admits one immutable private candidate for
C.SHARED.TICK.001. It does not update the sanitized public TEST tick v6
or authorize any source, schedule, permissions, replay, SEC or Gold change.
The private candidate retains the actual eight-route runtime predecessor,
successor, inverse and deployment guards; no live configuration belongs here.

The sole functional delta is to allow a BLS dispatcher-local BUSY response
to yield to the existing lower-priority EODHD routes. The global advisory
lock, pending-first ordering, transport validation, route priorities,
authorization checks and one-enqueue behavior remain unchanged. Historical
starvation is a hypothesis; mocked reproduction is not historical telemetry.

Qualification: 17/17 isolated hosted TEST behavioral checks; literal
predecessor/successor/inverse catalog roundtrip with exact locks and adapted
TEST environment guards; unchanged ACL and post-rollback idle TEST; read-only
PROD predecessor/dependency/manifest/cadence baseline passed.
The exact full production guard runs again in the protected job before any
write. No provider request, persistent TEST write or PROD mutation was made.

Uses the existing protected exact-main executor, private artifact integrity,
same-run gate, explicit release envelope, fresh review and exact private main.
The rehearsal runs forward then inverse in one transaction and rolls back
before rechecking the predecessor. No automatic retry on uncertain COMMIT.
Required follow-up: natural-cycle receipt and Silver evidence for all eight
routes; BLS isolation proof; quota, lineage and no unexpected changes.
Do not declare operational acceptance from the installation alone.

Review mode: SELF_REVIEW; independent review NOT_PERFORMED.
The private release contract must be reconciled with the global manifest v2
candidate before its separate release. No historical manifest row is rewritten.
