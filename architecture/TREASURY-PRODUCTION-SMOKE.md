# Treasury one-shot production smoke (candidate only)

The disabled route deployment passed. No source request has yet been made in
production using the new Control Plane. Before any smoke release, reconcile
shared tick v3 with the already-installed disabled Treasury route (#109).
Do not delete the route, enable cron or dispatch other sources.

The candidate atomically enables the route only inside the dispatch
transaction, enqueues exactly one Treasury execution using the existing
dispatch function, then restores the original disabled configuration before
commit. The worker sees only the committed disabled route; claim and finalize
require approved=true, not enabled=true. No credential value is emitted.
An actual commit is required to exercise pg_net; a rollback rehearsal is not
a live transport test. A failed or ambiguous dispatch must never be retried
automatically. Reconcile the execution register first.

Acceptance: scheduler inactive, exact route unchanged/disabled, one
Treasury execution bound to its HTTP response and claim, terminal SUCCEEDED,
capture digest and identity verified, no other executions. Finalize only the
bound execution in bounded separate transactions, including expiry; repeat
finalization must be idempotent. Validate capture receipt and source dates
without claiming that a weekend snapshot is newly published. No Silver/Gold
publication or recurring schedule in this smoke. If it fails, leave route
and scheduler disabled, retain the terminal evidence and diagnose.

Next gates: exact isolated SQL fixture regression, shared tick v3 protected
deployment, fresh target fingerprints, exact-main CI and private evidence,
owner-approved protected production CD. This branch is not executable CD
admission, and no production writes are authorized by its existence.
