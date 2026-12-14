# P07 — DOL_HISTORY protected package admission proposal

Stacked on exact P06 #122 head babad1f8dbb5caaf7ba91a49077b0c5d8a4433e1, base main d9ecae544afc496b8770a94ebf93446e617a9291.
This is a proposal for a separate, bounded protected CD admission, not
production authorization and not a change to the generic Bronze executor.

Only DOL_HISTORY_PRODUCTION_RELEASE_V1; fixed verifier/candidate digest and
fixed deploy_dol_history executor. Existing package-production workflow
retains exact-main CI, same-run owner environment approval, serialized
production lock, private evidence and protected credentials. The executor
requires separately identified PROD baseline and isolated TEST evidence,
rechecks immutable originals, exact v5-derived DOL-only scope, rollback
render, live tick and catalog fingerprints and capacity. Unmodified
rollback against target before forward, exact-main recheck, committed
readback, no auto retry. No provider traffic, new cron, ETFIQ scope,
canonical/PIT/Gold writes, or standing production authorization.

This routing proposal does not itself qualify the Python/data-replay
process profile or resolve the exact registry and migration identities
for the v5-plus-history branch of the cumulative Bronze scope. Those
affected-scope decisions must be recorded before merge; do not pretend
the cumulative v7 migration is the deployed v5-plus-history variant.
P06 evidence reports 19/19 private tests and exact public CI; original
Silver fixture OID before/after was not captured. Do not label that
specific proof PASS. Private evidence must be rebound to eventual exact
main, current review window and candidate digest after admission.

Owner decision required on this admission (and separately on the actual
protected deploy run). Independent review NOT_PERFORMED.

## Restack and parser prerequisite

Main 8b5d2b67eadfeb37962b73c735425b988c7cdbd1 includes all 15 source-local files from #122;
all 15 blob IDs match the previous stacked branch. The six remaining
CD paths are retained. For DOL_HISTORY only, provision distro-signed
Poppler if absent, verify pdftotext and log its version before invoking
the credential-bearing executor. No deployment credentials in provisioning.
All existing protection checks remain intact. Exact alternate v5 plus
history dependency/effect qualification and fresh CI remain required.
