# P02/P07 — reserved ETFIQ Bronze composition
Status: TEST candidate only; not registered or deployed. Exact candidate a8f5432534bdf9f5131afd467cb9bc5d38928c75.
Independent review NOT_PERFORMED.

## Composition

Private execution-ID-only entrypoint locks the existing provider and
dispatch row before execution; verifies the original ID union and the
exact page/request mapping against immutable reserved executions, then
invokes the existing parser adapter. The scoped adapter takes
first-observed time after reading the response, checks the same proposed
10-minute deadline, and returns derived computed content only. Store and
event linker are called in the same outer transaction. Replay uses
stored event and capture, not the expired response. No new HTTP calls.
This helper MUST NOT be independently committed before Silver receipts
and terminal transition. Replay is not sufficient for Silver recovery:
parser-family errors and full original target disposition are still
needed in trusted finalizer, not inferred from partial parsed output.
Existing late-response behavior differs from proposed deadline; review
before activation.

## Exact artifact hashes
- `tests/fixtures/etfiq_capture_reserved_candidate.sql`: `81e771f16f4ab6ed507eebc169ece5595f47ab38a2eac48934319081f9bae40a`
- `tests/fixtures/etfiq_prepare_response_scoped_candidate.sql`: `b6119a4e3f15360c7f37ff60ab1b8a95c7325904df985f78b2d01a5fec4258da`
- `tests/fixtures/etfiq_reserved_transport_parity.sql`: `fe3000fc3ce653cc6cf31fddaf205ec7007c7061188483b8562c112f10b94a50`

## Actual hosted TEST
First orchestration attempt exceeded tool-call limit before any ref
change; split artifact commit and hosted test. Actual registered
execution v1/v2/v3 and candidate v4, temporary LIKE INCLUDING ALL clone
of hosted capture relation (RLS and revokes restored), exact v6 scope,
registered event schema, proposed guard/reservation/linker, registered
pure response/computed/project and store/read; actual legacy parser
definitions read from PROD and rebound into pg_temp. Synthetic queue,
approval, log and HTTP response, not actual network evidence.
Full four-page composition PASS: sector 55, VOO 3, RSP/IVV 2, SPY 1,
61 computed rows, four execution IDs, four content captures and four
events. Exact decoded text SHA256 checked against synthetic HTML.
Pending, HTTP503, revoked sole target, injected rollback and truncated
original scope tested; replay all four after deleting transient
response rows returned same capture/envelope, no extra events or captures.
Independent cleanup readback: 0 temp tables,
0 temp functions, 0 durable ETFIQ
captures, durable event relation present=false.
No terminal success, actual receipt, Gold evaluation, fresh provider
request, durable installation, source rights or production change.

## Remaining
Trusted complete queue selection and dispatch immutability, admission,
per-occurrence disposition incl missing/revoked/resolved family, actual
receipt trigger and terminal finalizer, exact DR04/05 parity and
concurrency, durable fresh TEST, full CI and protected CD. No scheduler
or Gold methodology change.
