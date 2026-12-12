# Protected Bronze v5 in-place upgrade

One additive scope migration, BR-B-SHARED-05. Exact catalog v4 → v5, no grant,
source permission, worker, scheduler or canonical mutation. Existing immutable
capture metadata, acquisition timestamps, body lengths and both stored and
computed digests are compared under an exclusive table lock. Wrong baseline,
wrong target or altered evidence rolls back. Successful repetition is refused,
not replayed. First run the exact transaction with rollback in protected CD,
then recheck main before commit. No automatic retry of ambiguous outcome.

Package BRONZE_SCOPE_V5, main only, exact-main CI, private reviewed evidence,
protected production approval. Existing create-only BRONZE package is not reused.
No downgrade of a populated v5 table. Future changes require forward migration.
Coordinate NBP and BLS runtime admission separately. Complete shared scheduler
registration against the old catalog before this upgrade, or requalify it
against v5; this package never changes cron.
