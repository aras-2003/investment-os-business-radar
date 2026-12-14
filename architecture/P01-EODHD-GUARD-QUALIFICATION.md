# P01 — exact terminal execution guard qualification (SDLC-only)

Scope: one private TEST-only trigger on the existing execution ledger.
All non-EODHD rows pass through unchanged. Eight exact process IDs only;
the reservation identity is immutable, one claim may be consumed, and
terminal state is immutable. A successful transition requires one matching
retrieval event, original-byte hash, matching capture and original URL,
and finite ordered clocks with the event on the execution UTC day.
The original capture URL uses its own acquisition date, not the event date.
A failed transition cannot have an event. No historical event is fabricated.

Exact AST and contract validation, invoker, empty search path, API roles
revoked, two relation reads maximum per transition, zero row writes/network
by the guard. No new grants, scheduler, route authorization or source rights.
The guard does not independently authenticate a provider response or protect
privileged direct mutation of capture/event tables: those remain private
trusted-writer and privilege-boundary obligations. First release requires
actual target catalog, private parity and protected CD separately.

Functional TEST migration and actual PostgreSQL fixture must follow as a
separate PR; existing historical test reservations must be changed to
reservation then claim before executing against the guarded schema.
No application migration in this SDLC-only proposal. Independent review
NOT_PERFORMED; self-review and exact full CI before protected merge.
