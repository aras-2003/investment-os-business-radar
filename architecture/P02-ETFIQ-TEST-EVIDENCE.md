# P02/M08 ETFIQ migration evidence — 2026-12-13

Status: PARTIAL, TEST candidate. No production changes. No provider calls made by this work.
No real market observations or response bodies are included in this repository.

## Profile reconciliation

| Group | Approved | Disposition |
|---|---:|---|
| Sector returns (11 × 3) | 33 | Automated projection pilot |
| Sector flows (11 × 2) | 22 | Automated projection pilot |
| VOO | 3 | Automated projection pilot |
| RSP / IVV | 2 | Automated projection pilot |
| SPY / SMA200 | 1 | Automated projection pilot |
| UCITS | 2 | Existing manual-only approved path; defer automation |
| Total | 63 | 61 pilot, 2 deferred |

Source authority: approved computed inputs only; no raw price, holdings, shares, AUM or dollar-flow persistence. Existing approved manual scanner fallback stays outside this automated pilot.

## Read-only production reconciliation

83 open occurrences: 22 flow retry on Dec 7, 39 price retry on Dec 8, 22 flow due on Dec 11.
Other states: 405 resolved, 3416 not due. The legacy worker chooses eligible current
vintages; it must not relabel or force-resolve older outstanding dates. Stale source
vintage is evidenced; the reason for publisher lag is not established.
Latest saved daily batch: 61 observations, 39 price/return on Dec 11, 22 flow on Dec 10.
The 61 receipt records reference one distinct computed group payload and four requests.
There were no retained HTTP response rows for those requests. Do not synthesize source
bodies, capture IDs or SHA-256 from the legacy computed receipt payload/MD5.
The latest canonical data was read only. Exact source availability is not a forecast.

## Hosted TEST evidence

Actual retained computed batch from production was transferred only into an isolated
temporary TEST session; no production payloads are committed. Exact SQL projection
candidate (commit afda410828bcd21745206898a36bc09bebb4a520, temporary namespace only)
produced 61/61 exact canonical matches, zero duplicate projection keys, identical replay
and reversed input order. The first compilation attempt failed, corrected before PASS.

At explicit as-of 2026-12-13T17:51:00Z, unchanged legacy Gold function bodies were
rebound only to temporary dependencies using the same actual 61 observation/receipt
records, authorized profiles and active DR04/05 model specs. Result:
- DR04 FULL, metrics and result exact vs production and candidate vs legacy.
- DR05 FULL, 11/11 sectors, full JSON including ranking and lineage exact vs production and candidate vs legacy.
- Both DATA_GAP when respective required data missing or before batch retrieval.
- This is latest-batch parity, not a full historical replay.

Synthetic fixture suites for both SQL candidates PASS on hosted TEST using temporary
functions, including ACL checks for anon/authenticated, replay, invalid URL/date/status,
duplicate profile rejection, missing percentage and independent flow vintage.
Temporary functions explicitly dropped; temporary tables ON COMMIT DROP.
These are not persistent ingestion, writer concurrency or source capture tests.

## P07 handoff / closure gates

1. Review and register the two source-local process/migration proposals in the shared
   append-only registries; assign/confirm IDs and dependencies; run protected CI.
2. Reuse shared scheduler and dispatch log, one daily batch and at most one request
   per each of the four existing approved pages. Preserve daily cap and retry policy.
3. At actual HTTP retrieval compute response evidence before expiry; hash basis is
   decoded UTF8 text, not wire bytes. Run existing approved computed parsers transiently.
   Persist only authorized computed fields with a distinct projection digest, actual
   request ID, receipt/capture ID, parser version and retrieval timestamp. Shared capture
   contract currently does not admit ETFIQ; P07 must review this minimized representation.
   Do not retain full HTML or underlying source data; if exact raw retention is mandatory,
   stop pending explicit source authorization instead of fabricating Bronze.
4. Bind projection to exact due occurrence and family vintage, independent price/flow
   freshness, known retrieval timestamp, and actual approved capture. No implicit date
   substitution or forward fill. Unknown publication time remains unknown.
5. Integrate set-based writer using existing canonical uniqueness, atomic receipt and
   occurrence closure only for exact accepted vintage. Test durable duplicate replay,
   conflict, concurrency, missing capture, quota, freshness and no Gold changes.
6. Hosted TEST with fresh authorized capture and bound lineage before production CD.
   Production only protected main CD; no activation, no new cron in this branch.

CI: not asserted before actual run. Persistent Bronze, writer replay and full
end-to-end production acceptance remain OPEN. The two-source-attempt limit has
not been consumed by this work.


## Increment 2 — computed capture and transactional replay rehearsal

- Added source-local computed capture envelope and contract proposal, SHA-256 bound
  to exact code. Strict computed-field allowlist, 64 KiB input projection budget per
  page, exact full available family cardinality, no raw HTML or underlying data.
  Hash basis is explicitly PostgreSQL JSONB text UTF8, distinct from the decoded
  HTTP response hash. The trusted caller still has to verify actual response/request
  binding and publication authority. No persistent capture insertion in this patch.
- Synthetic envelope fixture PASS on hosted TEST including ACL, duplicate and
  partial-scope rejection, mismatched source, unapproved fields and deterministic
  sorting/hash. Initial compile failure corrected.
- Retained actual legacy computed batch: four page groups, 61/61 rows accepted,
  23,595 bytes total envelope JSON text. The response digest was a synthetic
  placeholder for this rehearsal only, not a reconstruction or a live capture.
- Read-only PROD verified one exact registered source occurrence per observation,
  61/61, and matching unique constraints in PROD and TEST. The fixture
  `tests/fixtures/etfiq_replay_rehearsal.sql` uses temporary tables with the same
  canonical observation and receipt unique keys and a set-based rehearsal writer.
- Actual hosted TEST: first write 61 observations / 61 receipts; same run replay
  0 / 0; different run replay 0 / 61 (NO_NEW_DATA). Final observations 61,
  receipts 122, exact occurrence links 122, both duplicate counts zero.
  Original first-observed timestamp unchanged. Conflicting value, wrong vintage
  and changed target identity on same run all rejected; subtransaction rollback
  clean. Functions explicitly dropped and temporary tables ON COMMIT DROP.
- Independent readback: zero temporary ETFIQ test tables/functions and zero
  canonical ETFIQ observations in hosted TEST. No runtime or production writes.
- These tests use real computed data but not fresh HTTP. They do not prove
  persistent writer integration, concurrency, live capture binding or route
  admission. Replay fixture is non-deployable and not a production writer.

CI run 49144238302: readability, bootstrap-policy, workflow-lint and secret-history
PASS; SQL-static and quality-matrix FAIL due to unreconciled artifacts/paths.
P07 still owns shared files and admission. No gate bypass.
The three dated groups of 83 open legacy occurrences are unchanged.


## Increment 3 — capture to exact occurrence binding

- Production read-only: existing worker already consumed the one-per-Warsaw-date
  batch quota; no pending request. No additional HTTP request was made.
- Added source-local binding function and synthetic regression fixture.
  Reconstruct and verify the full computed envelope; use explicit actual retrieval
  timestamp and trusted eligible target snapshot; select exact observed vintage
  before latest eligible fallback, with stale/missing outputs unable to publish.
  Output carries capture ID, request ID, independent hashes and source date.
- Hosted TEST replay: actual retained 61 computed rows across four legacy request
  IDs; historical queue as-of batch retrieval contained 144 eligible targets.
  Result 61 EXACT_VINTAGE, 0 duplicates, 4 distinct request IDs, exact selected
  occurrence ID set equal to saved legacy execution, projection vintage match.
  The other 83 are not resolved or rewritten. Capture IDs and response hashes
  were synthetic placeholders solely for temporary rehearsal; original HTTP
  bodies are not available. No assertion of trusted durable capture.
- Hosted TEST synthetic suite PASS: exact older target preferred over later
  target, stale target yields null projection, empty scope, deterministic order,
  tampered digest/body, pre-retrieval cutoff, duplicate target, wrong provider,
  invalid date contract, ineligible/late target, revoked API role access.
- P07 must bind capture identity and actual request/authorized scope from private
  shared runtime (not caller assertions); verify current authority and due state
  transactionally, handle unobserved due targets, and perform durable writer
  and receipt binding. No persistent changes or production authorization.
- Prior CI 49144791632: readability, secret-history, workflow-lint, bootstrap
  passed; SQL-static and quality-matrix failed on shared admission.
  No common registry edits or bypass. Independent review NOT_PERFORMED.


## Increment 4 — historical automated batch parity

Read-only legacy reconciliation: all six successful/partially successful
automated receipt groups with a retained computed payload and SAVED_VERIFIED
status, covering 2026-12-06 through 2026-12-13. Excludes smoke runs, failed
receipts, manual-only data and legacy observations without those batch receipts.
Hosted TEST exact candidate functions in temporary namespace, separate
transactions per run; no source payload, real request IDs or metrics in Git.

| Batch date | Page groups | Exact canonical rows | Missing | Extra |
| --- | ---: | ---: | ---: | ---: |
| 2026-12-06 | 1 | 1/1 | 0 | 0 |
| 2026-12-07 | 1 | 22/22 | 0 | 0 |
| 2026-12-08 | 4 | 39/39 | 0 | 0 |
| 2026-12-11 | 4 | 61/61 | 0 | 0 |
| 2026-12-12 | 4 | 61/61 | 0 | 0 |
| 2026-12-13 | 4 | 61/61 | 0 | 0 |
| Total | 18 | 245/245 | 0 | 0 |

Bidirectional exact equality on canonical code, date, value, provider, URL,
series, publication timestamp and metadata except legacy run/method fields.
Unique code/date count equals expected count in every group. Distinct flow
and price dates and partial family batches accepted. Synthetic response digest
solely for the rehearsal; no reconstructed trusted original captures.
Reusable parameterized harness: tests/fixtures/etfiq_history_parity_rehearsal.sql.
No private inputs are stored in the repository.

Storage observation, not physical DB measurement: 4,681,713 bytes of repeated
legacy group_payload JSONB text across the 245 receipts; 95,483 bytes of
computed capture envelope JSON text across 18 page groups. These are logical
payload sizes, not relation/TOAST storage estimates and not a migration saving
guarantee; new receipt linkage and index costs excluded. No old rows deleted.

Backlog read-only: 83 open. Last bound failure STALE_VINTAGE for 22 flow targets
dated 2026-12-07 and 39 price targets dated 2026-12-08; no bound failed receipt
for 22 flow targets dated 2026-12-11. No source availability claim beyond
recorded receipts, no forward-fill, no re-labeling or extra source request.
P07 must handle explicit source-date gaps separately from runtime integration.

## P07 admission proposal

This isolated draft uses the exact current main registry as its baseline. Four P02 SQL atoms and their synthetic tests are carried forward. The earlier rehearsal harnesses stay at source-local PR #127 (not part of the deployable migration ledger). Three input constraints were tightened: response character/byte cap, explicit ISO dates in projection, and finite timezone-qualified target timestamp in binding. All four modified synthetic suites passed together in hosted TEST using temporary functions; the first composition attempt was rejected for malformed SQL and corrected. Previous historical/DR parity refers to the source-local revision and must be reconfirmed against the integrated revision before release. No durable capture, writer, or source requests were performed. Independent review NOT_PERFORMED. Do not merge before coordinated review and mandatory CI.
