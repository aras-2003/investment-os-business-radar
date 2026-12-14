# P02 exact ETFIQ batch finalizer — focused rehearsal preparation

Status: DRAFT / NOT_EXECUTED. Do not merge this preparation independently.
Baseline: #186 head 306744577ff2d924349b0487b464ee41d8faf7e9. Exact existing #148 source
`tests/fixtures/p07_etfiq_finalize_batch_candidate.sql`, blob
`c2f8981198c0c076271b672ff345d4f0f74d6e7d`; do not rewrite it.

Proposed process C.ETFIQ.BATCHFINAL.001, migration BR-C-ETFIQ-BATCHFINAL-01.
Direct dependencies: shared execution, C.ETFIQ.BATCHSCOPE.001,
C.ETFIQ.RECEIPTSET.001 and C.ETFIQ.ATTEMPT.001. Audit is a test
verification dependency. Private caller; zero HTTP, grants, archive or
Gold changes. Maximum committed logical writes: 61 bound occurrence
attempts plus one batch marker (62). Estimate reads conservatively and
verify the full 61-target budget separately; not a measured result.

The new focused fixture uses actual admitted scope, terminal transport
proof, failure binder, receipt set, attempt atom and audit; the terminal
success receipts and queue are synthetic. Five logical states: PENDING,
VERIFIED, PARTIAL, FAILED, SKIPPED, plus unaccounted target rejection,
rollback, replay, original-scope dispositions, zero archive and ACL.
It is not a test of provider parsers, real occurrence queue or transport.

Runner integration: install the existing pinned read/settlement/projection
and failure-binder fixtures in isolated CI; start a savepoint, load the
pinned synthetic Warsaw slot and attempt dependencies, exact attempt
source and the exact batch finalizer source, then execute the new fixture.
Rollback the savepoint even on success. Qualification profile and runner
changes must merge separately before functional registration; no registry
or migration changes in this draft. Full page/route composition, hosted
TEST, contention, DR04/05 parity, 61-profile resource and deadline evidence
remain separate gates. No deployment approval.

Earlier #148 hosted evidence reported 61-target complete, partial, failed,
HTTP-503 partial and skipped outcomes. It is not fresh evidence for this
draft. Independent review NOT_PERFORMED.
