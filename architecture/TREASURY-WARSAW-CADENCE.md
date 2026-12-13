# Treasury Warsaw cadence — isolated runtime candidate

Reuse the existing five-minute shared scheduler and its private dispatcher
entrypoint. The new read-only planner uses the existing Warsaw slot helper;
no additional scheduler, clock conversion, provider, or credential is needed.

Policy: 08:00 and 20:00 Europe/Warsaw; latest due slot on the current local day
only, no overnight replay. At 20:00 a missed morning slot is not replayed.
A failed attempt consumes its slot. Pending execution takes priority. At most
two Treasury attempts per local day, including historical UTC-midnight
reservations. Historical reservations are mapped by actual requested_at for
compatibility; their recorded IDs, slot_at and terminal evidence are never
rewritten. The actual one-shot production smoke is preserved.
Unchanged snapshots and weekends are not evidence of fresh publication.

Dispatcher v2 requires an approved route with cadence WARSAW_08_20 and no
due_hour_utc field. Existing disabled routes remain disabled. The existing
shared tick, fixed Edge URL, claim bridge, receipt validator, Bronze parser
and deduplication are unchanged. Only a separate protected activation may
change the route. No new source or security rights.

Isolated CI binds exact artifacts and tests fixed 2026–2027 slot boundaries,
DST, legacy reservation, pending-first, failed slot, two-attempt ceiling,
and actual new dispatcher behavior at the test clock with mock transport.
The complete migration and synthetic fixture roll back; existing smoke
ledger and scheduler state must survive. No actual hosted request in this PR.
Subsequent gates: hosted TEST rollback rehearsal with actual helper parity,
protected exact-main installation/activation with private evidence and owner
approval, then observe natural AM/PM cycles. No Silver/Gold publication.

## Protected activation

TREASURY_WARSAW_ACTIVATION installs only the two pinned functions and changes
only the existing Treasury Vault route, atomically under the existing shared
locks. Exact prior core, unchanged core, Bronze, legacy jobs, helper identity,
prior successful smoke and source scope are bound in private evidence.
The executor rehearses with rollback, checks exact main again, commits once,
then reads back configuration and function identities. It never directly
dispatches or creates a cron job. The existing active scheduler takes over
after commit. A failed or ambiguous commit requires reconciliation, not retry.
The first naturally scheduled AM/PM cycles are separate operational evidence.
