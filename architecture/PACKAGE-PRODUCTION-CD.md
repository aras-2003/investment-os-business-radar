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

The shared slot is a transitional transport for reviewed private evidence,
not a durable automated release registry. Never put its contents into public
Git, workflow inputs, or public artifacts. Keep the reviewed record privately,
keyed by package, SHA and digest; preserve actual release receipts.
An automatic private registry can replace this transport behind the same
envelope/validator. Do not reuse Vault/system_config as an attestation store
without qualifying access. A dedicated restricted registry requires its own
reviewed schema and CD admission; no direct production DDL for this change.
The initial refactor does not add a database table or secret store.

## Run

Select package and verify or deploy. The workflow resolves successful exact-main
CI automatically. NBP also resolves and verifies its candidate digest. No manual
hash or approval comment for NBP: the actual owner review of the same immutable
workflow run is required, with successful verify job and revalidation on deploy.
BLS still requires its private SHA and private candidate digest and exact comment.
Fresh NBP evidence may be rebound only across explicitly reviewed non-runtime
changes, after baseline artifact identity, unchanged forward/rollback bytes and
ancestry verification. Original review age and private fingerprints remain intact.
Unknown changes or expired reviews block. Automatic evidence generation for new
runtime changes and standing routine deployment authorization are not yet active.
No automatic first cutover or bypass of environment approval.
For BLS the approval additionally binds private main: `BLS PUBLIC_SHA PRIVATE_SHA CANDIDATE_SHA256`.
See [BLS CD](BLS-PRODUCTION-CD.md). Only deploy job receives private evidence and database connection secrets.
No change to the whole-platform release gate, scheduler or production data.

Protected preflight reports fixed missing/invalid credential and private evidence
stage codes without logging values. Both checks run before database connection.
Do not retry ambiguous production outcomes automatically.
