# BLS protected production CD

The existing shared manually dispatched public package workflow is scoped to the existing BLS
request-body cutover. It reuses the NBP protection checks, exact-main CI
verification, database TLS configuration and production concurrency group.
It does not replace the generic blocked whole-system release gate.

Public verify mode checks only public CI and visible protection. The protected
production job requires the actual owner environment approval comment
`BLS PUBLIC_SHA PRIVATE_SHA CANDIDATE_SHA256`, both current main commits,
fresh private release evidence and the exact rebuilt ZIP digest. It reads
only six allowlisted files from the private repository; no private checkout
or private executable scripts. The token must be fine-grained read-only
Contents access to that private repository, with expiration. Store it
only as the public production environment secret BR_PRIVATE_READ_TOKEN.
Existing DB secrets remain in that environment. No private Actions needed.

The evidence source is the shared secret or the private Git registry (see
[shared CD](PACKAGE-PRODUCTION-CD.md)), with package BLS and its actual reviewed
record. The registry branch is separate from the private source main. It binds
scope BLS_PRODUCTION_RELEASE_V1, public and private commits, ZIP digest,
project ref, review timestamp, inventory/Gold/rehearsal manifest SHA256,
ruleset review, actual managed-egress evidence and review references
(including archive regression and application admission). Do not fill
missing evidence with dummy references. No evidence or private SQL is
printed or uploaded. Both actual SQL files must equal the rehearsed bytes.
The full lexical Gold inventory and shared dependencies are checked
against the target catalog, not assumed complete dependency proof.

Deploy uses the existing worker identity and package guards, then verifies
installed definition and schedule. No new scheduler or request. No
automatic rollback or retry after an uncertain write. Rollback requires
a separately reviewed corrective main release. Natural cycle remains
required after DDL verification.

Current status: scoped CD candidate only. Actual target qualification, private
read token, reviewed release evidence, ZIP digest, owner approval and
live workflow verification remain required. Do not run deploy until all
conditions have been met.
