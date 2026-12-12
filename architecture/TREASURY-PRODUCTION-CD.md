# Treasury / shared Control Plane production package

Status: DISABLED-CORE PROTECTED CD implementation candidate. Actual deployment requires exact-main CI and private evidence plus owner approval. No first-cutover
authorization is created here. Reuse package-production.yml and its one
protected connection and private evidence registry. No per-source CD workflow.

## Stage 1: non-activating database core

Build from the exact main commit using scripts/treasury_core_candidate.py.
Nine pinned registered SQL artifacts: Treasury parser and capture, shared
planner, execution relation, claim, dispatcher, finalizers v1/v2 and tick.
The existing shared Bronze relation is an external dependency, not recreated.
The transactional guard requires an independently reviewed target Bronze
catalog fingerprint and absent new objects/route; postconditions verify
restricted ACL, empty execution registry, unchanged Bronze structure and
fail-closed tick. Historical finalizer v1 is preserved, v2 is the active caller.
This candidate does not include bridge grants, Edge deployment, scheduler
registration, source approval or any historical replay.

Acceptance before protected CD admission: exact-source review, unit/isolated
PostgreSQL candidate tests, actual target dependency and catalog parity,
package-level rollback rehearsal and postcondition evidence, explicit
main-only package verifier/executor and owner-approved immutable release.
The TREASURY workflow choice binds only this public disabled-core candidate to verify/deploy. Legacy private Treasury candidate preflight is not interchangeable and is excluded from this workflow choice.
Do not use the generic TEST migration bundle as a production executor.

## Stage 2: one shared scheduler and admitted transport

TEST has an available but not installed pg_cron extension. Qualify managed
extension enabling separately; do not install extensions from the data-layer
migration. PROD already has pg_cron. Register one shared job, proposed name
business-radar-control-plane, cadence */5 * * * *, calling only
SELECT investment_os_internal.br_control_tick_v1(); initially inactive.
Guard exact job identity, owner/database, schedule and command; never overwrite
an existing different job or touch legacy cron jobs. Do not create a Treasury-
specific job. While migrating other routes, keep legacy jobs unchanged until
each has its own verified cutover. Rollback disables only this job, preserves
execution evidence and allows already-authorized pending attempts to finalize.

Worker and bridge require separate target-specific security/managed-egress
qualification, exact deployed Edge source, verified gateway and claim RPC.
No privileged credential is placed in pg_net. Provision the private route
disabled, prove one hosted TEST run through scheduler, then verify protected
production approval and one bounded production smoke. A disabled route must
produce no network dispatch. Schedule activation is not part of core DDL.
No H.15 replacement, canonical facts publication or new source rights.
