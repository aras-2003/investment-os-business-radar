# P03 — isolated SEC settlement concurrency experiment

DRAFT EVIDENCE ONLY — DO NOT MERGE. This is a branch-only test invocation,
not an alteration of protected main or a new release gate. Existing CI smoke
runner and jobs are unchanged except for this candidate-only additive step.

Exact registered three SEC atoms, independently checked ledger SHA256; synthetic
source-local tables and authority, no private schema or production writer.
Independent PostgreSQL sessions in the existing network-isolated Docker
container. Test same request and distinct same-content attempts for commit and
rollback, require actual blocking PID before asserting replay or deduplication.
Verify one capture, separate retrieval events/index checks per successful
attempt, correct terminal references and digests, no leaked writes on malformed
payload, revoked authority or simulated writer failure. Drop disposable database.

This tests a reference implementation, not real Control Plane compatibility,
live authority, approved retention or source access. Hosted sequential actual
legacy-writer rehearsal remains separate (#198). No provider calls, hosted
database writes or production credentials. Full local checks NOT_EXECUTED;
independent review NOT_PERFORMED.
