# BR-B-NBP-03B — paired enqueue candidate

**TEST fixture only; not admitted to the application ledger.** Candidate uses
the actual legacy public NBP endpoints, net.http_get signature and log column
names, not a second production worker. No scheduler, payload retention or
new source. Its exact source is tested against an offline signature-compatible
stub. No actual HTTP is permitted in CI.

## Process card

- ID B.NBP.ENQUEUE.004 (candidate), Bronze, bounded_transport_v1, version 1.0.0.
- Input: explicit as_of, Warsaw floor slot, selected due occurrence (nullable),
  source approval and smoke flag, supplied by the existing trusted worker.
  Caller must prove authoritative approval and due selection; these are not
  independently verified by the adapter. Caller must process pending and archive
  work before entering this branch, and hold the original worker lock.
- Output: legacy dispatch status, or INVALID_INPUT/BUSY; request IDs and run key
  in existing log. No capture success implied.
- Dependencies: existing pure dispatch atom, existing worker advisory lock,
  radar_runtime.nbp_fetch_log, net.http_get (fixed public URLs, 15s timeout).
- Effects: at most two enqueues and one log insert in caller transaction.
  No exception swallowing, dynamic SQL, commit or retry. Existing dispatched_at
  default retained; request and log failure abort the transaction.
- Isolation: SECURITY INVOKER, pg_catalog search path, API roles denied.
  Source/slot/occurrence authority, pending handling, log/FK/index/extension
  parity and actual owner privileges are integration gates, not proven here.
- Rollback: no application migration yet; disposable mock schema removed by
  container destruction. Existing code remains sole production owner.

## Acceptance

Actual candidate with synthetic dependency tests: fixed endpoints, timeout,
unique request IDs and correct roles, source rejection, not due, duplicate,
ordinary cap and smoke precedence, second-enqueue and final-log failure,
explicit rollback, retry, same-worker lock contention and ACL. Preserve
existing rules; smoke is an exception to the cap as in legacy. Mock has a
synthetic clock default, not real wall-clock behavior; timezone/day rollover,
source authorization, occurrence FK and pending lifecycle need actual integration.

Static qualification is exact-path scoped. The candidate must parse, match the pinned formatter's exact lexical tokens
(including quoted literals, disregarding only inter-token whitespace), retain
readable lines of at most 120 characters, have at most 100 body lines and
three procedural nesting levels, and contain no dynamic SQL. This deliberately
permits readable wrapping instead of the formatter's overly long lines.
Candidate and offline stub are independently pinned by SHA-256; changes require
a scoped review, not a generic PL/pgSQL or network exception. Generic application checks and release policy
are unchanged. Both files are fixtures, not TEST migration bundle entries.

Real TEST pg_net 0.20.4 and log are absent. An isolated rollback-only dependency
probe can test queue semantics if approved and supported; never commit live
requests. Actual transport and retention remain unverified. No cutover until
the full source-family acceptance and exact-main owner release approval.
