# Treasury tick v5 — protected activation candidate

P05 registers one bounded package, `TREASURY_TICK_V5_ACTIVATION`, through the
existing owner-approved exact-main CD. It replaces only the private tick caller
with the admitted one-call v5 successor. All other routes, scheduler, access
rights and canonical methodology remain unchanged.

The protected verifier binds the exact-main CI and candidate digest, including
the forward transaction, readback and corrective reversal rehearsal. Evidence
must include actual hosted TEST parity, committed reversal, target dependency
and route/scheduler review, existing capture and event catalog fingerprints,
current exact commit and fresh timestamp. The protected executor rechecks same
run owner approval and main, rehearses the forward transaction with rollback,
then rechecks main before committing and performs read-only readback. A failure
after write starts requires reconciliation, never blind retry.

The corrective SQL is not an executable production rollback mode. A reviewed
corrective main package and separate authorization are required if reversal is
needed. No event deletion, historical fabrication or production dispatch in this
PR. Synthetic CI is not actual hosted qualification; production authorization
and natural retrieval receipt verification remain separate gates.
