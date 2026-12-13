# Treasury one-shot production smoke

The Treasury route is deployed disabled. The shared scheduler is already
active for NBP. Do not pause it, modify NBP or create another job.

The candidate acquires the shared scheduler and both process locks in
the same order as tick v3. It rejects any pending execution or prior
Treasury execution, while permitting unrelated terminal ledger history.
It enables Treasury only within the dispatch transaction, enqueues exactly
one Treasury request using the existing dispatcher, and restores the exact
original route text before commit. No credential value is emitted.

The scheduler may finalize Treasury after commit. Bound finalization uses
the existing row-locked idempotent finalizer and accepts an already terminal
execution. Readback is bound to the exact Treasury execution ID and verifies
the capture identity and digest. A failed or ambiguous dispatch must never
be retried automatically: reconcile the Treasury ledger first.

Acceptance: one active shared scheduler, NBP route unchanged and active,
Treasury route unchanged and disabled, exactly one Treasury execution and
matching Bronze evidence, terminal SUCCEEDED. Unrelated ledger rows are
allowed and must not be modified by the candidate. Validate source dates
without claiming that a weekend snapshot is newly published. No Silver/Gold
publication or recurring Treasury schedule in this smoke. A failed smoke
leaves Treasury disabled without disrupting NBP.

The protected TREASURY_SMOKE package reuses the exact qualified transactions.
It requires an exact-main CI pass, private reviewed target fingerprints, fresh
source-scope evidence and same-run owner environment approval. The executor
first rehearses dispatch with rollback, then commits at most one dispatch.
It polls only the bound finalizer, at most 31 times with five-second spacing
and a 150-second polling budget; it never redispatches after an error.
Recheck main before each write. On any failure or timeout, reconcile the
ledger before any new decision. The shared scheduler may finish the request.
Public logs expose only status, not IDs, response bodies or credentials.
No recurring activation; Warsaw cadence remains a separate release.
