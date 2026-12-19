# P01 — IUIT-only direct wake and terminal reconciliation

TEST-only candidate. No production authorization, source call, scheduler change,
or configuration installation is implied by admission.

## Behavior

- Exact IUIT process, one attempt per UTC data day, first eligible shared tick
  from Warsaw 08:00. No automatic provider retry or instrument expansion.
- An absent, disabled or malformed wake configuration fails closed. Only
  project-bound, unexpired anon JWTs can enter the queue; the ticket is a
  nonprivileged one-use execution binding. The worker owns its service credential.
- The dispatcher checks the existing quota; the authoritative two-call reservation
  remains the atomic worker claim. Queue payload never contains provider bytes.
- The existing tick's Treasury/NBP/BLS priorities, entrypoint and cron command
  are unchanged. Only pending IUIT uses direct expiry; HTTP responses cannot
  establish terminal evidence. Already committed Bronze is reconciled to the
  existing Silver publisher; publication failure rolls back and never retries
  the provider. A failed SQL publication may be retried on a later tick.
- The old TEST tick has two routes; the observed PROD tick has three. The new
  successor is pinned to the three-route public predecessor, not installed on
  either environment by this PR.

## Evidence (2026-12-19)

Exact synthetic isolated SQL on hosted TEST:
`PASS_IUIT_DISPATCH_ROLLBACK`. The real database engine exercises exact
execution/receipt guards, date and quota checks, queue payload, prior dispatch
priority, pending/expiry/replay, wrong route and ACL. Network and private Silver
writer are mocked. Actual prior IUIT PIT parity and authenticated HTTPS gateway
were qualified separately by PR #270; this is not a new live source cycle.

Rehearsal SQL SHA256:
`d82045fd2e26625f1eda9d85af93e9304d2802062724788c2955af458df4e951`.

Independent readback after initial rehearsal: no residual schemas, one prior
IUIT execution/result, zero current-day reservations, no EODHD cron.
The production protected release still requires exact inactive SQL/Edge package
and a separately authorized shared tick/routing activation with inverse.
