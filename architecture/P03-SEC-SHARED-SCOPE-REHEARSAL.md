# P03 consolidated SEC scope and lineage rehearsal

Evidence only. DO NOT MERGE or deploy. All candidate SQL names a dedicated
p03_pkg_rehearsal namespace. Use a disposable database or rollback-only
transaction, with seven exact ledger source artifacts loaded under that namespace.
Base aac359a654b8c05a26d82f6dd87fedfaa1369b1c. No new source or retention authority. This consolidation includes
SEC-specific reservation immutability, terminal binding and capture/event mutation
guards. The event insertion additionally locks the SEC execution row; actual
concurrent behavior must still be witnessed on this exact schema and finalizer.

Files: capture scope, execution scope, lineage guards, synthetic assertions.
Do not install these under the shared production namespace. Actual trusted
reservation, current source authority, byte allocation, legacy queue writer,
finalizer and dedicated SQL-static admission are still outstanding. The generic
checker rejects unqualified callable test fixtures; this evidence branch is not
a waiver or runtime candidate. Full local checks NOT_EXECUTED; independent
review NOT_PERFORMED.

## Executed hosted TEST

Exact Git fixture commit 48a70809c54e593a3ea08959035654fcbd9cb47e read back, seven baseline SQL digests
verified inside PostgreSQL, namespace rebound in a rollback-only transaction.
Consolidated assertions PASS: 26 rejected cases; two terminal successful
executions, two events, one deduplicated matching SEC capture (plus separate
wrong-date synthetic capture); non-SEC Treasury update preserved. Namespace
absent after rollback. No actual provider response. The new offline shell
runner reproduces the same fixture sequence with the existing isolated Docker
container and requires existing synthetic anon/authenticated/service_role roles;
the shell runner itself has not yet been executed. No shared smoke runner edits.

## Composed shared-schema finalizer, hosted TEST

Exact Git candidate ae335e403f36e67bda517f70856d0c080784203d, with three additional tracked SQL files:
- p03_sec_finalizer_dependencies.sql (synthetic authority, scope, request and response,
  legacy check relation contract);
- p03_sec_finalizer_rehearsal.sql (bounded reference settlement and failure helper);
- p03_sec_finalizer_assertions.sql (fixed December 2026 synthetic scenario).

Read back from Git, verify 10 exact canonical ledger SHA256 pins (seven shared
schema artifacts and three SEC atoms), namespace rebound to p03_pkg_rehearsal.
The current actual legacy daily-index writer definition was read privately,
rebound to the isolated scope/check relations and isolated advisory lock,
and executed with the candidate. It is not published as a production dump.
All setup and settlement statements executed in one rollback-only TEST transaction.
Final response: rollback_clean=true, full settlement fixture PASS.

Nine classified requests: 2 FINALIZED, malformed index, revoked authority,
injected writer constraint failure, new capture exceeding synthetic logical cap,
HTTP 403, pending absent response, expired absent response. In addition,
terminal replay returns ALREADY_TERMINAL and mismatched legacy reservation
fails without settlement. Two successes reused one exact canonical capture;
two retrieval events and two legacy checks, both execution and legacy ledger
terminal states matched, 6 failures, 2 requested, no extra partial writes.
Exact-cap duplicate accepted; distinct new payload rejected. Preserved legacy
MD5 for its existing response_hash semantics and SHA256 decoded UTF8 in shared
retrieval event; no assertion of original wire bytes. The cap is synthetic and
not source allocation or authorization. Existing actual daily/attempt caps
are not bypassed by dispatch: all requests here are synthetic seeds only.

Two initial harness defects were corrected: nested dollar-quote delimiter in
the ephemeral digest assertion and ambiguous assertion alias in SQL (fixed at
ae335e403f36e67bda517f70856d0c080784203d). Final hosted execution passed. The fixed-date fixture must be rebased
for later tests because the actual legacy writer enforces its current date
window. Complete exact-schema concurrency, source rights/retention, actual
scope and request/transport binding and static runtime admission remain OPEN.
The current reference is not a deployable finalizer: actual production authority
and byte allocation need a trusted implementation; the reference caller's
explicit cutoff is only for TEST. Independent review NOT_PERFORMED.
No network, durable new TEST objects, source grants, schedule or PROD writes.

## Owner mandate — 2026-12-15

Deliver a reliable SEC publication index stream, not a document-analysis platform.
Minimum operational contract: issuer CIK and approved instrument mapping,
accession/document identity, filing date and form, source URL, observed availability
and retrieval time with explicit provenance (never infer exact publication time
from the index date), capture/event lineage and deterministic duplicate handling.
Amendments with different accessions remain distinct. No document-content crawling,
LLM extraction, embeddings, full-text analysis or new analytics in P03.

Closure gates, in order:
1. Current exact candidate CI including composed settlement, rollback and scope lock.
2. Actual hosted TEST writer/transport parity; verify issuer mapping, date semantics,
   capture/event lineage, deduplication, freshness and bounded failure recovery.
3. Admit only required runtime contracts through separate SDLC and functional changes.
   Confirm source authority, fair-access budget and retention allocation; reuse scheduler.
4. Protected CD from main; first production activation requires owner approval.
5. Operational evidence: publication stream, freshness and errors; no duplicate records
   or unexplained gaps across the agreed seven-day acceptance window.

CI 1221 (b0f5503): six jobs PASS; integration and summary FAIL because the
composed shell runner had a malformed quote and duplicated loop, before database
assertions. Corrected in 54b0edf; new execution remains unverified.
This evidence PR remains DO NOT MERGE. No production authorization or source grant.
