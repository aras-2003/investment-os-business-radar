# Treasury event-to-Gold integration qualification

Source-local disposable fixture treasury_gold_event_binding_parity.sql.
Requires exact admitted v3, shared retrieval event schema, existing mock
Vault/pg_net and execution schema v3 or compatible, Treasury Silver/H15,
Gold and report reader; no network. Run inside a rolled-back transaction
in a coordinated isolated PostgreSQL environment. Do not execute on PROD.

Two trusted synthetic responses for distinct executions have the same XML
and distinct retrieval timestamps; v3 must persist two events referencing
one capture. Read the actual report reader at each completion, assert exact
execution, request, capture, original HTTP hash and ordered time lineage,
both spread values and noncanonical flags, and replay the older cutoff after
the second completion. Existing G2 fixtures test invalid bytes/conflict rollback;
existing Gold fixtures cover no eligible capture, stale and H15 classifications.

This is an integration acceptance fixture, not a new event writer or runtime
report producer. The existing report reader v1 does not expose per-execution
retrieval event in its returned JSON; the eventual report consumer must bind
it to execution_id and project verified event metadata at generation time.
A missing pre-v3 event must be an explicit gap, never the original capture
retrieved_at masquerading as a fresh receipt. Store alongside the immutable
report cutoff; delivery must read stored fields, not recalculate.

P07: attach scripts.run_treasury_gold_release_candidate.rehearse after
rehearse_gold and before the inactive finalizer release runner. It installs
Gold package and then uses exact ledger-pinned event/v3 DDL inside a separate
rollback-only test, reusing the mock Vault/pg_net and execution schema v2.
It checks absence of event/v3 and unchanged execution/capture/HTTP/queue
counts after rollback. No shared runtime or scheduler change.
