# P03 — response evidence and settlement reference

Status: resource and settlement evidence only, NOT_ADMITTED. No runtime or policy change.

## Hosted synthetic performance rehearsal

Exact decoder and projection from reviewed P03 #190, in a rollback-only TEST
transaction. Generate unique synthetic rows, 1,000 issuer IDs and a 49-ID
qualified scope. The body and decoded JSON are transient, not persistent.

| Rows | Synthetic input bytes | Decode ms | Project ms | Candidates |
| ---: | ---: | ---: | ---: | ---: |
| 5307 | 535809 | 773.54 | 44.64 | 294 |
| 10000 | 1008948 | 1423.99 | 83.51 | 490 |
| 50000 | 5040388 | 7286.16 | 438.06 | 2450 |

All source/parsed/scoped counts matched expected values. One measurement per
size; not a production SLA, memory or storage-compression measurement. All
temporary objects and functions were absent after rollback. Do not retain
large decoded JSON projections or infer an unlimited raw-body budget.

## Transport evidence

The existing SEC worker consumes decoded HTTP text, not independently verified
original wire bytes. The independent rollback-only reference fixture validates exact
reserved request/response identity, expected dated master URL, status,
timeout/error disposition, eligible ET date/window, timestamps and bounded
content. Its SHA-256 basis is DECODED_HTTP_TEXT_UTF8; it claims no original
HTTP bytes and retains no body. Verified in hosted TEST, including 16
rejection cases, timezone/DateStyle invariance, and changed-content digest.
The independently executed reference fixture remains traceable at commit d7822fb70d0e7976ab27b99ae8b5b106748cb19d. Its duplicate file is removed from this PR: #197 is the single response-proof candidate, with broader classification coverage. These are checks on supplied values, not proof of their authority. Runtime
admission must read the reservation and transport response from trusted
relations; a caller must not self-attest them.

## Finalizer boundaries

1. Reuse existing SEC target-date selector and document queue. Preserve
   existing publication window, bounded lookback, daily cap and retry spacing;
   apply any stricter approved attempt cap. No additional scheduler.
2. Lock the exact reserved execution/request and verify current source scope,
   date, URL, response identity and authorization; no alias to BLS or ETFIQ.
3. Compute the decoder and scoped projection before settlement. Use exact
   qualified CIKs; preserve all 17 legacy forms.
4. Only when exact retention rights and shared capture schema permit: append
   deduplicated capture, then distinct retrieval event, then existing scoped
   index check; independently read back counts and identity. Mark execution
   terminal last, within the same transaction. On failure roll back the
   successful-publication path, retain only permitted failure evidence, leave
   the target date eligible subject to existing caps.
5. Replay must match capture/event/queue identity and avoid duplicate records.
   Different attempts remain distinct. Concurrent calls and actual target
   schema must be tested before runtime admission.

The current shared retrieval event requires an actual capture FK. Do not
invent a capture ID or store a substitute body to satisfy the FK. The
metadata sweep authorization is not proof of full raw-index retention rights.
Reconcile the exact approved transport/retention profile, shared execution
shape and resource budget before adding any shared migration. A source
occurrence for an event-metadata scan must not be misrepresented as a dated
financial-indicator publication.

Independent review NOT_PERFORMED. No provider fetch, permission change,
application migration, durable TEST or PROD deployment in this reference PR.

## Hosted transaction settlement rehearsal

#197 merged through protected main at 8fa1ea46c44292f750be36001746410ed437ead0;
exact-main CI 49371624496 8/8 PASS and all six reviewed blobs identical.

A private, source-local TEST schema contained six synthetic tables, five synthetic
reservations, a row-locked settlement reference, synthetic authority and scope,
the exact response proof rebound into that schema, and the actual legacy daily
index writer with schema/lock rebinding. The already-installed decoder and
projection were called without modifying them. No shared tables or live provider
responses were used. This is a transaction experiment, not an admitted finalizer
or a faithful substitute for all actual Control Plane constraints.

Sequential transaction assertions passed: two successes, terminal replay without
additional writes, subtransaction rollback followed by successful retry, malformed
index rejected, revoked synthetic authority rejected, and an injected constraint
failure at the writer after capture/event insertion rolled back those writes.
Successful footprint: two captures, two retrieval events, two index checks;
three failed requests, zero leaked success writes; result reference and digest
matched. Outer rollback restored all five requests and zero captures/events/checks.
The private rehearsal schema was removed and both installed atoms were preserved.

Actual concurrent lock overlap: NOT_VERIFIED. The attempted two-session run could
not observe a blocked backend using pg_blocking_pids, so it raised a test failure.
No claim of concurrent safety; use an isolated runner with genuinely independent
PostgreSQL connections and assert the actual wait before commit/rollback replay.

The exact response-proof atom was then installed disconnected in TEST from the
qualified main commit, source and fixture digests matched ledger; registered
fixture and three-atom composition PASS; immutable/invoker/empty search path,
client roles denied. No new transport authority, live source, queue, scheduler or
PROD changes. Independent review NOT_PERFORMED.

## Source terms and retention decision boundary

SEC official [Webmaster FAQ](https://www.sec.gov/about/webmaster-frequently-asked-questions)
permits access and reuse of government-created and public EDGAR content, including
scripted access subject to declared User-Agent/contact and a site-wide ceiling of
10 requests/second. Our existing source limits remain stricter. SEC's
[Accessing EDGAR Data](https://www.sec.gov/search-filings/edgar-search-assistance/accessing-edgar-data)
(reviewed November 20, 2026) confirms nightly master indexes, their five fields,
and later correction/removal behavior: historical daily indexes may not reflect
later post-acceptance changes, while full/quarterly indexes are rebuilt weekly.
Treat an index capture as dated observed evidence, not timeless current truth;
correction monitoring is a separate qualified scope. Never silently rewrite history.

External reuse permission is confirmed at documentation level. Internal full-body
retention approval, exact runtime transport qualification and capacity allocation
are not established by that permission. No actual provider body was fetched in
this review. Official Q4 directory was not accessible during documentation review;
actual file-size distribution and encoding remain unqualified. Existing synthetic
performance measurements are not actual source-size evidence.

Before first source capture, agree bounded source-level byte allocation, enforce
per-response and total budget before durable settlement, and retain exact decoded
text digest basis. Do not equate transport text with original wire bytes. Stop
admission when allocation would be exceeded; do not silently delete existing
captures or detach retrieval-event foreign keys. A separate reviewed retention
migration is required for any destructive lifecycle. Respect existing daily and
per-date caps, no new scheduler, no backfill or full-document downloads.

## Observed concurrency and source budget reconciliation

[PR #203](https://github.com/aras-2003/investment-os-business-radar/pull/203),
exact head a00203906bf0142d100ef1845382f250ee3a4ad5, isolated PostgreSQL job
[151950727428](https://github.com/aras-2003/investment-os-business-radar/actions/runs/49373031654/job/151950727428)
completed SUCCESS. Three ledger SQL SHA256 pins verified. Docker image digest
sha256:1eff563f6c868b9b433566e9f3cf6e5c79fbd3b95bf70ec7277d376cdbfc50d7.
All four cases observed a genuine blocking PID before the first transaction ended:

| Case | A | B | Capture | Events/checks |
| --- | --- | --- | ---: | ---: |
| Same request, commit | FINALIZED | ALREADY_TERMINAL | 1 | 1 |
| Same request, rollback | FINALIZED | FINALIZED | 1 | 1 |
| Distinct attempts, commit | FINALIZED | FINALIZED | 1 | 2 |
| Distinct attempts, rollback | FINALIZED | FINALIZED | 1 | 1 |

Each case also rejected malformed content, revoked synthetic authority, and
injected writer failure without leaking success writes. Actual blocking evidence
is isolated reference-model evidence, not actual shared-schema certification.
Full CI did NOT pass: SQL-static rejected the unqualified callable PL/pgSQL
fixture; quality-summary correctly failed. Keep #203 draft DO NOT MERGE. Do not
relax the gate; qualify the eventual exact application artifact and its dedicated
fixture under the existing admission process. The PostgreSQL job result remains
valid as an executed experiment, not release authority.

Read-only actual legacy SEC budget policy and access-hold pure functions:
14/14 policy cases and 7/7 hold boundary cases matched the expected result.
Reuse the current shared index/document transaction advisory lock, combined
cap of two requests per New York day, document cap of one, pending-request
exclusion, index priority and 24-hour access hold for 403/429. Dispatch and
reservation must share that lock and transaction; no parallel budget counter.
Preserve stricter approved per-date retry limits.

## Proposed exact Control Plane delta (not admitted)

- Treat the existing SEC index date/attempt/request ledger as source-event
  identity; do not create a fictitious financial-indicator occurrence.
- Qualify a distinct SEC single-response transport profile in the current
  cumulative execution schema; bind the exact process, INDEX role, finite
  expected date, request ID and slot, no BLS occurrence arrays or claim fields.
  Preserve existing request disjointness and add immutable reservation identity
  enforcement plus terminal binding validation. Do not alias BLS DIRECT_SINGLE.
- Extend only the cumulative capture scope with the exact dated official SEC
  master URL, decoded text profile, explicit parser version and bounded size.
  Reuse canonical uniqueness (source_profile, body_sha256), not the reference
  fixture's URL-based unique key. Before reuse, compare the exact stored URL,
  bytes, digest and source profile. Keep retrieval metadata distinct by request.
- Verify exact reservation/response and current authority, compute projection,
  record capture/event then existing scoped check, read it back, settle last.
  Maintain legacy missing-response deadline semantics without overriding a
  terminal state when a late response appears. Reconcile this explicitly with
  control execution expiry and test against actual shared schema constraints.
- Gate durable captures on a finite source byte allocation and retention scope;
  public reuse rights alone do not authorize a new budget, transport or purge.

No new source profile, shared migration, runtime installation, or PROD authority
is claimed by this design. Coordinate exact cumulative baseline with P01/P02/P07
before drafting application admission. Independent review NOT_PERFORMED.

## Actual cumulative shared schema rehearsal (TEST only)

Canonical main baseline 059b40faae63a6b4b3ef8b611a94f3aa5ddbd7cc.
Seven exact ledger SQL SHA256 pins verified inside PostgreSQL:
BR-B-SHARED-01, BR-B-SHARED-08, BR-C-SHARED-02, BR-C-SHARED-08,
BR-C-SHARED-11, BR-C-SHARED-14, BR-C-RETRIEVAL-01. Bronze v1 plus
cumulative v8 reconstructs the final source constraint; this is not a replay
of all eight chronological Bronze migrations. Execution v1 through v4 and
retrieval v1 installed in a source-local rollback-only schema via namespace
rebinding. No actual shared table altered. Read-only PROD catalog has earlier
source/transport scopes than these Git candidates; production parity is OPEN.

Synthetic SEC-only extension proposed DIRECT_SEC_INDEX / B.SEC.CAPTURE.001,
INDEX response role, exact finite index date and attempt, ten-minute expiry,
seven-day ET lookback, weekday and 04:00 ET dispatch window, no unrelated
claim/occurrence fields, unique date/attempt and existing global request
exclusion. These are structural checks, not dispatch authority. Proposed
capture profile SEC_DAILY_INDEX_TEXT_V1, dated SEC master URL, text/plain,
explicit parser version, 1,000..15,000,000 bytes technical bound (not a
retention allocation). Exact expected URL/date rechecked at event binding.

Hosted sequential scope rehearsal completed: baseline rejects SEC, preserved
synthetic BLS execution and Treasury capture; 16 negative execution/capture/
terminal checks rejected; two SEC executions, two distinct retrieval events,
one canonical (source_profile, body_sha256) capture, same stored URL. Terminal
transition requires bound event, matching request, source, digest, hash basis
and time; identity/terminal mutation rejected. All objects rolled back.

Separate hosted lineage guard experiment on the same seven pinned artifacts:
10 negative cases (request ID, digest, hash basis, dated URL, retrieved time,
cross-source event, event update/delete, capture update/delete) rejected.
SEC-specific candidate append-only guards preserved a synthetic non-SEC capture
update. Rollback clean. Both experiments used synthetic payloads and sequential
assertions, not a fully composed or admitted runtime. Guard locking and actual
shared-schema concurrent settlement remain to qualify; these experiments do not
replace the prior isolated four-case reference concurrency test. Candidate SQL
was assembled and executed in memory; no deployable migration or complete
versioned executable fixture is yet published for these two experiments.

Before functional admission, consolidate tested deltas into exact reviewed
artifacts, bind actual legacy reservation and writer in a single transaction,
add current authority and finite byte allocation checks, then execute actual
concurrent tests on the cumulative schema. Source metadata permission is not
full-body retention or a new transport grant. No scheduler, shared runtime,
source permissions, actual provider request or PROD mutation performed.
