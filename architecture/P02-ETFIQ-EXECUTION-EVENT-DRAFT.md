# P02/P07 — exact page execution and event linkage rehearsal

Status: TEST candidate only; not a registered migration or active route.
Parent main 294936267ecb72525381e5241700adaec35e1c0b; CI 49164309130 8/8 PASS.
Rehearsed exact candidate commit 996b7530892c4a3ad63ee7c00fb12682a5ca5ec7 twice on hosted TEST.
Independent review NOT_PERFORMED.

## Rationale and boundaries

Existing v3 execution schema admits EDGE_CLAIM, DIRECT_PAIR and BLS
DIRECT_SINGLE. ETFIQ requires one existing batch with up to four pages,
one globally unique request per page and independent occurrence vintages.
Read-only actual baseline: 3,904 ETFIQ computed occurrences across 61
codes, all expected_dates equal the single source_date and release
reference is ETFIQ plus date. Eight existing DUE batches have matching
Warsaw slot keys but no original_due_ids: selected legacy IDs are not
evidence of complete original dispatch. Do not invent historical scope.

Candidate uses the existing execution relation and proposed transport
DIRECT_ETFIQ_PAGE. Four fixed proposed process identities:
B.ETFIQ.SECTOR.001, B.ETFIQ.VOO.001, B.ETFIQ.RSP_IVV.001,
B.ETFIQ.SPY.001. No extra scheduler, worker, queue or transport request.
Store only immutable sorted triples of occurrence_id, indicator_code,
source_date; derive expected single date and release reference under
the actual verified source contract. Maximum 512 triples per page and
256 KiB; trusted dispatch must enforce aggregate batch cap 512, exact
page URL and complete eligible scope across all pages in one existing
dispatch transaction. Per-row constraint does not prove that authority.
Keep global request exclusion, BLS scope guard, old route and terminal
constraints. New guard forbids mutation of new scope and terminal rows.

## Exact synthetic artifacts

- `tests/fixtures/etfiq_execution_schema_v4_candidate.sql`: `ec3bc1ac06bb692a4b52a06de7d604d9bd1a788853c45d995387a3398482dc9c`
- `tests/fixtures/etfiq_execution_guard_candidate.sql`: `4a1adbf60e6300f32f34830ad9dc8a19a730593d5227daa4b8cd91f069fa6c13`
- `tests/fixtures/etfiq_execution_event_parity.sql`: `8ca6a6fdd8cc0190bdf54771a7e8dfd4a327994549cd9808dc40707ff3bf4cae`

Install actual registered v1/v2/v3 execution DDL in pg_temp, followed
by candidate v4 constraint and guard; actual registered v1/v6 capture,
shared retrieval event schema, computed envelope and store; existing
candidate low-level event linker. Only schema qualification and low-level
linkage tested, not actual HTTP, trusted dispatch, receipt or finalizer.

Hosted TEST results: existing 3 transports and four ETFIQ page identities
accepted, distinct price/flow vintage in same page, 7 invalid cases rejected
(incl request overlap with existing pair, invalid date, scope and identity),
mutation of dispatch scope and terminal row rejected. Two SPY executions
using different request IDs and response hashes share one capture; exact
replay returns 0, conflicting event hash rejected, terminal replay returns 0.
Final temporary counts: 8 executions, 1 capture, 2 events, 1 distinct
event capture. Independent cleanup readback: 0 temp tables/functions,
0 durable ETFIQ captures; durable event relation absent.

## Remaining integration gates

Low-level linker still trusts a privileged caller; does not itself prove
page URL, original response digest, queue completeness or receipt linkage.
Before admission, P07 must bind the exact process/page and actual private
dispatch/response, enforce complete immutable scope, current source
authorization, one batch/day and existing quota/locks. The actual
trusted finalizer must verify every original occurrence, bind receipts
and terminal state to real event in one transaction. Schema permits
terminal transition by a trusted writer, not evidence that it is correct.
No production or source rights authorization; no Gold or scheduler change.
