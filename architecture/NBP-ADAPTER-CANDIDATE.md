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

Real TEST pg_net 0.20.4, canonical queue and legacy-shaped log are now present.
Private rollback-only rehearsals against the exact adapter and authority
candidate verified queue/log atomicity, fixed endpoints and slot limits.
A single scoped live TEST smoke is permitted only under the contract below.
This does not admit a production worker or broader application profile.

## Authoritative dispatch boundary (candidate only)

B.NBP.AUTHORITY.005 receives only explicit as-of and smoke request from the
trusted worker. It acquires the same lock, prevents dispatch before finalization
or while pending, checks the existing exact source approval predicate, derives
Warsaw floor/next slot and day boundaries, selects a due occurrence, and invokes
the existing candidate. The original source authorization limits two paired
requests per Warsaw day and one per slot. The legacy smoke-first branch can
violate these limits; the outer guard fails closed for both smoke and due.
This is a deliberate rights-preserving tightening, not legacy parity in those
conflicting cases. No production policy or live worker is changed. Equal-date
eligible occurrences have an explicit descending ID tie-break; existing
production readback found no duplicate source dates in the NBP queue.

The fixture checks approval, cost, marker, due filtering, pending/finalization,
smoke limits and Warsaw DST. Still requires actual caller integration, log/FK/
index/ACL parity, real queue rollback tests, and scoped application admission.
The retained source approval is for published numeric USD mid, personal use,
and NBP attribution; full persistent HTML or API payload storage is not approved
by this contract. Do not retain response bodies absent an additional rights and
capacity decision. Hashes alone cannot enable full parser replay. Keep the
source's existing capture policy unchanged pending this decision.

## Live TEST smoke admission v1

Owner authorized continuation of NBP TEST qualification. This scoped decision
admits only a single credential-free paired smoke request on the isolated TEST
project, using the exact reviewed enqueue and authority fixtures from main.
It does not permit any live requests from CI or change PROD. No source rights,
quota, scheduler, retention or API privileges are expanded.

Preconditions: successful exact-main CI and separate review; current dashboard
and catalog evidence for the managed TEST boundary; reviewed actual fixed
request methods and URLs; no additional reachable application egress path;
no secrets in the TEST queue; existing approved NBP source profile copied as
configuration only. Confirm no other NBP request pair in the current Warsaw
slot across known environments, fewer than two pairs that day, no pending
attempt and no due production occurrence competing for that quota. Abort on
uncertainty or drift. Only trusted operator invokes the authority candidate,
with actual current clock and smoke=true. Do not retry blindly after commit.

Use the existing TEST log for one durable attempt, preserve exact request IDs
and run the existing transport classifier, capture evidence and actual parser.
Compare the resulting qualified date/value/release reference with the existing
verified production observation by read-only query; do not copy production data
into TEST or fabricate a due occurrence. Record only permitted numeric result,
reference, timestamps, HTTP status and legacy hashes in private TEST log; no
new financial fact, ingestion receipt, archive or permanent raw response.
On missing or invalid responses or mismatch, record failure without retry.
A real HTTP smoke is not evidence of full DUE ingest, archive or PROD cutover.

No application ledger admission or production policy change. Exact candidate
functions may be installed temporarily on TEST only, with API EXECUTE revoked;
remove them by exact signature after confirming no dependent worker. Preserve
the attempt log so quota/replay evidence survives cleanup. Production remains
subject to exact-main release policy and separate owner release approval.
