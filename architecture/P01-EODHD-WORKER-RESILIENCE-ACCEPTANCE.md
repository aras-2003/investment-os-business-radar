# P01 — worker candidate, failure tests and exact-event acceptance

2026-12-13. Source-local candidate only; no route, scope, scheduler, grants,
quota, shared registry, production or lasting TEST changes.

## P0 status

| Gate | Result |
| --- | --- |
| Bounded original entity reader | 8/8 local Node v22.16.0 tests PASS |
| Exact offline patch applicator | 6/6 synthetic checks PASS |
| Patch application against deployed worker v20 source | 6 exact anchors PASS |
| Full Deno worker compile and trusted execution binding | OPEN |
| Read-only exact-event database acceptance | 2 positive / 3 negative hosted TEST PASS |
| Replay, transaction failure and retry | Hosted TEST PASS |
| True two-session contention | UNVERIFIED |
| Fresh actual end-to-end accepted source response | OPEN |
| Independent review | NOT_PERFORMED |

## Worker

The current private preflight v20 provider path parses response JSON before
retaining original bytes. The exact-source patch manifest
P01-EODHD-WORKER-PATCH-DRAFT.json pins baseline source and bundle digests,
six exact replacements, candidate source and helper digest. Its optional
handoff is unreachable from existing callers until the trusted P07 route
binds it. Existing identity, two-call quota reservation and qualification
checks are not weakened. No fallback to legacy write after an unverified
new handoff. New path requires exactly both authorized close series, same
UTC window, and a verified outcome. Response returns only sanitized status
and execution identity; no bytes, API token, price arrays or arbitrary
handoff output. The private finalizer must independently validate exact
execution identity, authorization, request/reservation and original HTTP
entity evidence; the patch does not implement that trust boundary.

The reader buffers at most 1 MiB decoded HTTP entity plus bounded copy,
checks HTTP 200 and JSON media, strict UTF-8/shape, retains original bytes
and hashes them without reserialization. Timestamp is sampled once after
complete read. Offline tests cover exact SHA, identical and differently
formatted bytes, stream chunks, 1 MiB bound, cancellation, invalid status/
media/UTF-8/JSON/shape and interrupted transport.

Local commands:
```sh
node --test tests/fixtures/eodhd_capture_response_v1.test.mjs
node scripts/p01_apply_eodhd_worker_patch.mjs --self-test
node scripts/p01_apply_eodhd_worker_patch.mjs PRIVATE_INDEX_TS NEW_PRIVATE_OUTPUT_DIRECTORY
```
The last command requires the exact private source file and creates a new
directory outside the public repo. It does not deploy. The manifest was
applied in memory against actual deployed v20 source with six unique
anchors and exact candidate digest; full Deno build not executed.

| Artifact | SHA-256 |
| --- | --- |
| capture_response_v1.mjs | c86c2a5e6d2b1f4143e9c7fcd829debda772c671633a77d08d22485ed2aa0d9d |
| eodhd_capture_response_v1.test.mjs | 46c534728f931aac44eb0ee06307a8acd8cb92f4c34cb2cb74328aa9dd6a5e29 |
| p01_apply_eodhd_worker_patch.mjs | 133aa8396e5261a4ed9f4ab4c0e3248ddafdaa0fbd01bcdcf58e29527613800d |
| eodhd_event_acceptance.sql | e130505c24b960d0a19384f798ef6ef2e0291674bf8371e88de2cc99168eb053 |
| p01_eodhd_concurrency.sh | a8e25400ca730eb1cce0c8fae569bb3a8b561fd1718d0f9f2c724e0174d1f842 |
| eodhd_concurrency_seed.sql | 5e3b793979ce4d344ce2cac85ec14e32b229ff8297a471db98080cabe9ff84ed |

## Exact-event acceptance

Read-only query in tests/fixtures/eodhd_event_acceptance.sql verifies the
independently identified execution/request/process/symbol/digest/retrieval/
expected status/cutoff, shared capture bytes and timestamps, approved
series, exact paired receipt keys, full canonical row and digest parity,
source/unit/currency/basis and projected receipt IDs, and current qualified
reader as of the cutoff. Returns PASS_DB_READBACK or BLOCKED_DB_READBACK;
no latest-row guessing, no source payloads in output.

Hosted TEST using eight actual production legacy definitions, exact P01
functions, synthetic transport metadata and isolated schemas:
WRITTEN and NO_CHANGE pass; wrong process, digest and early cutoff block.
Initial fixture failed closed because its clock cutoff was later than the
start of the multi-statement tool transaction; corrected explicit cutoff
validation against current clock without future-time allowance. Exact
committed SQL rerun: five scenarios PASS, rollback clean.

Execute only on admitted schema and a private read-only connection.
Bind transaction-local PostgreSQL settings with prefix br_p01. for
execution_id, process_id, request_id, symbol, body_sha256, retrieved_at,
expected_status and as_of, from independently verified private evidence.
Use a new private read-only transaction, UTC/ISO YMD and ON_ERROR_STOP.
Use parameterized set_config(name,value,true) calls in that same transaction;
missing settings block, malformed casts error and must also be treated as BLOCKED.
Do not use a connection pool that changes the transaction/session between
binding and query execution. Treat missing, errored, non-PASS or multiple results as
BLOCKED; separately qualify trusted transport and exact quota usage,
release provenance, actual source authority and runtime permission.
P07 may use an equivalent shared event/result shape; reconcile this query
to the admitted contract before actual acceptance. Do not invent IDs.

## Failure/replay and contention

Hosted TEST with actual eight legacy functions and synthetic shared
storage was exercised across distinct backend sessions. Two requests
for the same event gave VERIFIED_WRITTEN (504 facts) and ALREADY_RECORDED
(0); two distinct events gave VERIFIED_NO_CHANGE (0 each). Final one
capture, three events/results, two vintage/projected receipts, 504 facts.
However, backend start/end timestamps showed no overlapping calls, even
though the host requested parallel execution. No observed lock wait, so
real contention is UNVERIFIED. Dedicated temporary schemas removed and
cleanup independently confirmed. TEST has no existing dblink/pg_background;
no extension or scheduler change.

Additional isolated rollback test from committed four-event seed and eight
actual legacy functions: first write, same-event replay, two no-change
events, fourth event intentional exception after publish, absent partial
result, retry succeeds. One capture, four retrieval/result rows, two
original vintage/projected receipts, original availability unchanged, zero
extra revisions and clean rollback. Synthetic recorded_at aligned only
within test transaction, not actual transport proof.

New standalone scripts/p01_eodhd_concurrency.sh requires a new disposable
local PostgreSQL database br_p01_concurrency_test, precreated client roles
and reviewed private eight-function dependency SQL with independently
verified SHA-256. It refuses non-loopback or nonempty application DB,
requires two live psql sessions and observed pg_blocking_pids/advisory wait
for each race, and checks rollback/retry and final exact cardinalities.
Shell syntax checked locally; actual runner not executed because psql/
PostgreSQL unavailable locally. Do not mark concurrency PASS without the
actual observed blocking evidence. P07 can invoke this source-local runner
within the admitted isolated CI; no new shared CI workflow or scheduler.

## Remaining P0 gate

Integrate exact worker patch and trusted binding, consolidate event
metadata with P07 shared contract, qualify dependency closure/static
profiles and execute real concurrent runner. Then obtain one actually
authorized fresh capture via existing controlled runtime and exact event
readback, verify protected release and full CI. No source requests or new
quota reservation performed in this increment. Existing v20 unchanged.

## Acceptance SQL parser correction — 2026-12-13

CI 49150404073 returned 5/8; sql-static included a SQL parser rejection.
Replaced psql-only placeholders in the read-only acceptance SQL with typed
transaction-local current_setting bindings. No static gate edits or bypass.
Actual hosted TEST with the same eight legacy functions and synthetic
transport: 2 positive (WRITTEN, NO_CHANGE), 4 negative (wrong process, hash,
cutoff, missing parameters), all PASS with clean rollback. The tested SQL
had SHA-256 e961c5aa7aff90891de3dea8545d8d949c09ae64b5bce5a25d121ab8c758c8c6;
subsequent line wrapping preserved the whitespace-normalized token stream.
Current artifact SHA-256 is
2a4f2054c86ab3d948c8816dc61978e3a937cfac9a6ea8fc736273187f6daf6f.
Old hash in the original evidence table remains historical, not the current
release digest. No full CI PASS asserted. P07 admission, explicit clock
profile checks, full Deno build, true contention and fresh transport remain open.
