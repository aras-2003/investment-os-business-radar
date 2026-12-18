# EODHD_STAGE — inactive SQL staging candidate

Status: rollback-only rehearsal planner; not registered with production CD.

The stage composes the nine exact TEST_ONLY migrations pinned in
`P01-EODHD-STAGE-SOURCES.json` in ledger dependency order. It verifies five
direct shared prerequisite source identities but never applies them. There
are eight functions, one result table (RLS enabled), and one scoped trigger.
The existing TEST-only public/private claim bridge and claim-plan overlay are
excluded. No source authorization, worker, dispatch, scheduler, provider call,
quota reservation or publication is performed.

Run from the candidate checkout:

```sh
python3 -m scripts.eodhd_stage_release --commit "$(git rev-parse HEAD)"
python3 -m scripts.eodhd_stage_release --commit "$(git rev-parse HEAD)" --sql
```

The latter prints a bounded transaction ending in ROLLBACK, not an executable
release package. Never send this to PROD. The planner verifies source bytes
from the immutable local Git object, not the working tree; the manifest and
each ledger identity must agree. The transaction rejects pre-existing stage
identities, checks core relations, and verifies function security, table RLS
and privileges, trigger, empty result table, and the complete cron catalog
hash. It does not invoke business functions. Existing legacy dispatch is
out of scope and must remain unchanged.

Before protected CD registration: establish exact deployed dependency
fingerprints (including Bronze scope v8, shared execution/retrieval, ETFIQ
guard and legacy EODHD relations/functions); rehearse against a disposable
TEST baseline without the nine identities; assert no objects remain and
no other catalog/data changes after rollback; qualify a pinned corrective
artifact and verify exact-main CI, private evidence and owner authorization.
Relation presence is not dependency parity. Hosted TEST already contains
the P01 objects, so do not drop them to make this rehearsal pass. No
production credential, endpoint or runtime is needed by the planner.

This is intentionally not an activation or a deployable package.

## Shared scope drift and additive rehearsal

A read-only hosted comparison found identical definitions for 12 of 14 direct
prerequisite functions/relations. Two shared tables diverge: Bronze contains
SEC in PROD versus EODHD in TEST; PROD execution supports SEC transport/attempt
fields while retaining EDGE_CLAIM. Replacing either shared schema with its TEST
version is not admissible. Do not copy the cumulative v8 constraint onto PROD.

The additional synthetic CI rehearsal takes v7 plus a synthetic SEC branch,
locks the affected relation, checks the exact baseline predicate fingerprint,
and ORs only the final pinned EODHD disjunct onto the existing expression.
It checks both SEC accept/deny and the existing eight positive/eight negative
EODHD tests, followed by stage rehearsal and transaction rollback. Exact live
SEC definition, target baseline, shared release approval, and protected CD
registration remain private/release gates. This is not a production migration.

## Post-commit corrective qualification

The corrective generator is exclusively an offline rehearsal surface. It requires
the exact original scope text and its SHA256 plus a fingerprint of all eight
installed function definitions/owners/ACLs, result-table owner, column ACLs,
indexes, policies, schema, scoped trigger and
additive predicate. Under bounded locks it rejects existing P01 data, execution
or claim bridges and any object drift. It drops only the named P01 objects with
RESTRICT (never CASCADE or data deletion), restores the original constraint and
verifies the scope hash and unchanged cron. The CI runner tests committed install
and committed corrective on disposable synthetic SEC data, plus drift/data
denials. No protected deploy executor is registered by this qualification.

## Exact target pin and receipt rehearsal

The offline target planner accepts all fourteen named dependency identities
with owner, normalized ACL, structure, non-internal triggers and policy
fingerprints from the private target qualification. No private pins are
tracked here. It rejects missing, extra or changed identities before staging,
under bounded relation locks. The before/after preservation comparison masks
only the exact Bronze scope constraint and the P01 terminal guard trigger;
all other fingerprint components, including column grants, must match.
The pinned create-only stage and additive scope retain their original checks.

The transaction returns a rehearsal receipt binding the source commit,
original scope hash, canonical target inventory, installed stage fingerprint
and preservation hash. The guarded inverse requires that receipt, checks the
preservation hash again, executes the existing guarded reverse plan and checks
the entire original inventory after restoring the scope. Both public planner
outputs end in ROLLBACK. The isolated CI runner alone exercises a synthetic
committed install/inverse and negative dependency/ACL/data tests.

A rehearsal receipt is not a trusted deployment receipt or authorization.
The actual production installed fingerprint does not yet exist; a protected
executor, durable post-commit evidence and explicit owner approval are still
required. Do not copy TEST grants or introduce a commit path in this planner.

## Disabled-stage execution core (not admitted)

The execution core regenerates the target rehearsal from a digest-bound private
data input, never executing arbitrary private SQL. It expects a protected
authorization callback and an error-stopping database runner. It checks the
pinned cron fingerprint, runs a rollback-only forward rehearsal, then a complete
forward/inverse rehearsal in a single transaction ending in rollback. Both
receipts must agree before it rechecks protected authorization. The forward
commit transaction must reproduce the receipt and prove inactive state before
COMMIT; an independent read-only transaction repeats the verification. It
returns a digest bound to the exact source, private input and installed receipt.
No raw target fingerprints should enter public logs.

Any uncertain commit or readback failure requires manual reconciliation; the
core never retries or commits a corrective script. The durable digest is evidence
only and must be paired with the protected run and private receipt readback
before any future corrective authorization. The public allowlist, workflow,
production credentials and package admission are intentionally unchanged.
Only disposable PostgreSQL CI supplies an execution runner at this stage.

## Protected schema-only admission

`EODHD_STAGE` now has an explicit protected package adapter. The protected
preflight regenerates the data-only candidate from the fixed qualification-v2
manifest at private main and exact public main; it never executes private SQL
or reads database credentials. Only the exact successful owner-dispatched
preflight with its five-job inventory and unique identity markers qualifies.
The earlier staging-v1 preflight does not qualify this executor.

A separate reviewed private release envelope at
`releases/evidence/eodhd_stage/current.json` on the `release-evidence` branch
must bind public and private main, candidate and qualification SHA256, exact
preflight run, target project, current rulesets and seven scope reviews.
Evidence expires after 24 hours. The existing production owner environment
approval remains mandatory for the separate deploy run; protected checks and
both exact main identities are checked again before commit. No envelope is
created by CI or preflight. Existing transport hold and inactive guard remain
mandatory; there is no EODHD activation package or scheduler mutation.
The only permitted committed change is the disabled schema stage. Any uncertain
commit/readback requires reconciliation, not retry. Production stage execution
and its private readback remain unperformed until the explicit owner release.
