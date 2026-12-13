# P02/P07 — exact page receipt binding and actual queue resolution

Status: TEST candidate only; not admitted or installed. Exact candidate 7ffb90e1329127674ac5646830404d4e29703b41.
Independent review NOT_PERFORMED.

## Integration finding
The deployed occurrence queue requires worker_evidence.run_key,
source_group, registered_scope_ids AND dispatch_scope_ids, in addition
to exact release reference and Gold-valid facts. Prior synthetic binder
did not model all of these fields. This is a correctness requirement,
not a new Gold methodology.

New source-specific private trigger derives active targets for the receipt
code from immutable page scope, exact registered occurrence identity and
current due/approved/free/enabled status. Rebinds event and existing
deterministic projection, independently validates status, matched or new
fact value/time, notes, request/log URL, and replaces provenance fields
with actual execution/event/scope evidence. Retains the exact existing
queue evidence contract, one receipt per selected code per page, no raw
body or group_payload. Uses existing postgres-only private trigger
convention. This candidate reuses full binding for each receipt; bound
page cardinality <=55; runtime budget measurement remains required.

## Exact artifact hashes
- `tests/fixtures/etfiq_bind_page_receipt_candidate.sql`: `47c1d658dedb0a9a15e9a8144aaf11150cecc7c1c748af2db959fbc01057ad66`
- `tests/fixtures/etfiq_actual_queue_receipt_parity.sql`: `7b5ea168d9059845f1167f07b08b44d28d9db422df7361e7d91aee13222fdd30`

## Actual hosted TEST
Temporary clones of hosted execution and capture relations plus
candidate v4/v6, event schema, scoped guard/linker and source-local
store/read/bind/write functions. Exact deployed Gold predicate and
occurrence queue definitions fetched read-only from PROD and rebound
to isolated temporary fixtures; unrelated scoped-data branches empty.
Synthetic VOO three-code captured envelope, one reserved execution and
matching log. Actual new binder on temp receipt table (not synthetic
binder); forged FAILED receipt rejected. Existing writer produced
3 facts/3 receipts; real queue reported 3 RESOLVED and actual Gold
predicate accepted 3 facts. Replay 0, byte-equivalent receipt JSON,
then scoped guard accepted matching terminal SUCCEEDED.
Independent cleanup: 0 temporary tables, 0
temporary functions, 0 durable ETFIQ captures,
durable event relation present=false.
No fresh HTTP or production writes.

## Remaining
This proof is three exact-vintage VOO codes, not 61-code Silver parity.
Missing PRICE/FLOW family is still not returned by existing bind_capture;
need deterministic disposition for all original targets incl older
vintages, resolved/revoked/absent. Production receipt trigger still routes
AUTO-ETFIQ-PAGE prefix to legacy binder; P07 must qualify coordinated
exact exclusion and replacement route, never install standalone.
Complete batch finalizer must capture+write+receipt+terminal under same
transaction, persist disposition and bind archive/attempts. Full 61
parity and DR04/05, partial/failed cases, rollback and concurrency,
fresh durable TEST, CI and protected CD remain open. No scheduler, rights,
Gold or production changes.
