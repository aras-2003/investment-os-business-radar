# Shared production package CD v1

One protected workflow, one production environment, one shared connection.
Package-scoped promotion under SDLC v2; this is not a relaxation of the gate.

- `package-production.yml` replaces `nbp-production.yml`. Package is a choice
  and a code allowlist, not a path, shell command or arbitrary module.
- NBP and BLS are scoped executor candidates; Treasury and DOL remain unadmitted.
  BLS verifies public CI first; the private artifact is rebuilt only after
  protected owner approval. Actual release qualification remains mandatory.
- Shared verify and approval controls bind exact package, current main,
  authoritative CI and candidate digest, actual owner approval and private
  ruleset review. Unknown packages and cross-package evidence fail closed.
- The existing NBP SQL, artifact generation and database guards are unchanged.
- Single environment connection: BR_PROD_DB_HOST, BR_PROD_DB_PASSWORD,
  BR_PROD_DB_CA. No package-specific credentials.
- One shared bootstrap/private evidence slot: BR_RELEASE_EVIDENCE. Version 1
  JSON envelope contains schema_version=1, package, evidence (the reviewed
  package record). Build privately using scripts/build_private_release_envelope.py.
  It validates identity and existing package evidence; it does not fabricate
  review or authorize release. Exact approval still required. One slot is
  intentionally serialized: replace only after a prior release is reconciled.
  No per-source secret is needed.

## Private evidence lifecycle

The existing private Business Radar companion repository is the durable registry.
Use its separate data-only branch `release-evidence` to keep source main identity
unchanged. Each admitted package uses `releases/evidence/<package>/current.json`
with the same reviewed envelope. Git history retains previous versions; store
actual deployment receipts under the package's receipts directory. The
first NBP cutover receipt and exact reviewed envelope have been archived there.

The production runner supports two explicit evidence sources:
- Default `secret`: existing BR_RELEASE_EVIDENCE environment secret.
- `private_git`: set production environment variable
  BR_RELEASE_EVIDENCE_SOURCE=private_git and configure the existing shared
  BR_PRIVATE_READ_TOKEN as a fine-grained read-only Contents token for the
  private companion repository, with expiry. No per-package secret.

Only the protected deployment or preflight job receives the token. The reader verifies
private repository identity, resolves the registry branch once, fetches the
fixed package path at that exact commit, bounds file size and validates the
envelope. Existing package validators still check freshness, candidate,
dependencies, ruleset and actual approval. No private data is printed.
A registry error blocks deployment; no fallback to another source.
Do not include credentials in registry files or use public Git/artifacts.
No new database storage or service; no change to owner approval.
Registry writers must be trusted maintainers. The reader is not an
attestation generator or an authorization to replay an applied cutover.
Runtime qualification requires actual protected read with the configured token.

## Run

Select package and verify or deploy. The workflow resolves successful exact-main
CI automatically. NBP also resolves and verifies its candidate digest. No manual
hash or approval comment for NBP: the actual owner review of the same immutable
workflow run is required, with successful verify job and revalidation on deploy.
BLS automatically resolves its private SHA and candidate digest from the
successful exact-main protected preflight. Both packages require owner
approval of the same immutable deploy run with successful verify job.
Fresh NBP evidence may be rebound only across explicitly reviewed non-runtime
changes, after baseline artifact identity, unchanged forward/rollback bytes and
ancestry verification. Original review age and private fingerprints remain intact.
Unknown changes or expired reviews block. Automatic evidence generation for new
runtime changes and standing routine deployment authorization are not yet active.
No automatic first cutover or bypass of environment approval.
For BLS, immutable verify outputs additionally pin the private main, ZIP digest
and preflight run ID; deploy rechecks that exact identity before rebuilding.
See [BLS CD](BLS-PRODUCTION-CD.md). Only deploy job receives private evidence and database connection secrets.
No change to the whole-platform release gate, scheduler or production data.

Protected preflight reports fixed missing/invalid credential and private evidence
stage codes without logging values. Both checks run before database connection.
Do not retry ambiguous production outcomes automatically.

For BLS, mode `preflight` resolves the private main and exact ZIP digest
using the existing protected environment and read-only token. It receives no database credentials, does not execute
SQL and cannot trigger deploy. Approval of this run is not release approval.
NBP's existing verify/deploy and evidence registry paths remain unchanged.

Exact-main CI resolution waits for a missing or pending authoritative push run
with at most 19 polls and 90 seconds of sleep. A completed unsuccessful latest
run, unexpected state, invalid provenance or exhausted wait blocks; no CI is
rerun and no earlier commit or successful run superseded by a failed one is used.
BLS preflight distinguishes main drift, protection, CI readiness and artifact
failure in fixed diagnostic codes. All original artifact and approval checks
remain mandatory. The workflow retains its existing timeouts.
