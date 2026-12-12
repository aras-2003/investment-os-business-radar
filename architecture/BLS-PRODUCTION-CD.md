# BLS protected production CD

The existing shared manually dispatched public package workflow is scoped to the existing BLS
request-body cutover. It reuses the NBP protection checks, exact-main CI
verification, database TLS configuration and production concurrency group.
It does not replace the generic blocked whole-system release gate.

Public verify mode resolves the exact current-main successful protected BLS
preflight and validates its run, job and fixed identity output. The protected
production job requires owner environment approval of that same immutable
workflow run and successful verify job, both current main commits,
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

## Protected read-only preflight

Select BLS / preflight on main.
The owner approves the existing production environment for the explicitly
read-only job. Only the private read token and ordinary GitHub read token
are supplied to the step; no database credentials or release evidence.
The job independently resolves exact-main CI, checks visible protection,
reads current private main, rebuilds the exact Python ZIP, compares both
rehearsed SQL files and rechecks both main refs. Only commit IDs and the
candidate digest are logged. No archive or private SQL is uploaded.

This verifies the configured private token and candidate construction, not
database readiness, complete managed-egress evidence or deployment authority.
Deploy mode automatically discovers the successful exact-main preflight, pins its
run ID and private SHA/ZIP digest in verify outputs, and rechecks the same
preflight identity after owner approval. No manual hash or comment. If either
main advances, rerun preflight and requalify evidence. Existing database guards,
reviewed evidence and private ZIP verification are unchanged.

The resolver captures hosted job logs in memory. GitHub CLI may reject ANSI
escape sequences in runner logs; the explicit allowance applies only to the
fixed job-log read endpoint, never to terminal output. Raw logs are not printed.
The existing size, provenance and unique plain identity-line checks remain.
