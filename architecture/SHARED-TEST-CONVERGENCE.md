# Shared TEST schema convergence (rollback-only builder)

Refs #218 and #96. This is a separate SDLC-only qualification, not a
deployment executor and not a production release. The eight public SQL
inputs are existing registered immutable migrations; no source code
or registry change is introduced.

The known TEST starting state is canonical Bronze v5, Execution v2,
retrieval absent. The intended state is v8/v4/retrieval v1 with all
three existing scope/terminal guards. Catalog fingerprints include
owner, ACL, RLS, columns and generated expressions, validated
constraints, indexes, policies and trigger definitions/ACL; namespace
normalization is used for temporary rehearsal comparisons.

The builder verifies the eight exact IDs, paths, SHA256 and dependencies
against the TEST ledger. It constructs one bounded rollback-only
transaction with shared locks, exact baseline checks, pending execution
rejection, row hash preservation, target fingerprint and no invented
events. The builder never connects to a DB and has no commit/deploy mode.
Do not manually change ROLLBACK to COMMIT or use it against production.

Prior hosted rehearsal verified 15 exact migrations, the 8 forward
steps and preservation of 19 existing TEST captures and one execution.
The new builder requires its own CI and exact SQL qualification. Before
any persistent TEST execution, qualify an executor tied to an actual
separately scoped TEST connection, exact-main CI, shared serialization
and post-commit verification. Current protected package CD is PROD
only; no TEST credential path has been verified. No new credential
access, source activation, scheduler or production rights are proposed.
Private model/parser closure is separate in the private repository.
Independent review NOT_PERFORMED.
