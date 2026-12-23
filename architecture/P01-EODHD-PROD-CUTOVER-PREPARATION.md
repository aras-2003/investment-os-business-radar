# P01 — production cutover preparation (2026-12-23)

Status: **DRAFT / NOT ADMITTED / PROD UNCHANGED**.

## Business acceptance

Eight approved instruments only. TEST actual provider capture and Silver publication
passed for all eight (4,036 facts); replay produced no extra capture. A post-capture
hold and configuration inverse retained the capture history. The full legacy-return
configuration rehearsal is distinct from verified operational continuity on PROD.

TEST and PROD share the existing provider account, per owner attestation. The
account observation on 23 December at 10:16 UTC was 16 consumed of 20; four left.
Activation requires a fresh observation with at least 16 available after
conservatively adding local reservations. Do not retry metered calls to prove
the limit. The limit is shared across environments; quiesce other clients.

## Minimum deployment path

- Reuse the installed worker, current provider token, shared tick and existing
  protected production workflow. No new PROD endpoint or scheduler.
- Candidate adapter `scripts/deploy_eodhd_cutover.py` remains unregistered. Its
  intended transaction uses exact source and baseline pins, rehearses both
  directions, checks owner approval again, observes quota immediately before
  commit, guards the local ledger, and verifies committed configuration.
- Private gateway/retention input is proposed as COPY data in the same locked
  transaction, not a string literal in a SQL statement or a public file.
  A hosted rehearsal and logging review of this new staging boundary are
  mandatory before admission. Do not commit the private envelope.
- The quota observation is intended to reuse a temporary nonce-restricted TEST
  diagnostic using the already installed TEST credential, then restore exact
  TEST worker source. Confirm the exact diagnostic and its restoration,
  including expiry, before admitting the adapter. No token change.
- Complete existing draft stack, qualify adapter/approval boundary and protected
  CD package registration, require successful exact-main CI and private evidence.
  Owner's same-run production approval must bind the evidence and exact SQL
  identity; no direct PROD SQL/Edge deployment.
- Observe eight Bronze captures and Silver receipts on first natural cycle;
  reconcile unknown outcome rather than automatically retry. Keep existing
  history and downstream consumers intact.

## Recovery limitations

The pre-capture inverse is not a post-capture rollback. The tested hold stops
all eight routes without deleting history after successful capture/publication
and ticket drain; it deliberately refuses unresolved failed/unpublished work.
It is not a general emergency stop. Qualify failure-state containment before
production release.

The legacy price scheduler had repeated failures upstream of EODHD in the latest
PROD observation; do not describe its return as a functioning rollback. Only
six instruments have a legacy route, not CLD and DIG. Automatic legacy return
is deliberately blocked in this candidate pending scheduler qualification.

No activation, evidence staging or additional metered provider request was
performed on PROD for this preparation.

## Emergency containment qualification (2026-12-23)

Hosted TEST: the exact emergency SQL completed with eight synthetic REQUESTED
and eight legitimately transitioned FAILED executions alongside retained existing
history. All eight dispatch calls returned BLOCKED_CONFIGURATION; all eight
unclaimed ticket claims returned P01_EMERGENCY_STOP. HTTP queue count, execution
and quota fingerprints, Bronze and Silver counts were unchanged within the
transaction. ROLLBACK and independent readback restored the original claim
fingerprint, zero wake/route secrets, no generic dispatch or legacy test table,
nine retained EODHD executions and zero pending. No new provider data requests.

This is emergency containment, not operational legacy recovery: the shared tick
and route authorizations remain intact for already claimed work. A worker
already outside the claim transaction may finish; no attempt is made to cancel
an in-flight external HTTP request or erase evidence. A subsequent resume
requires explicit corrective qualification. The existing normal HOLD remains
the quiet-state rollback path.

The draft adds EODHD_CUTOVER to the existing protected package registry,
exact-main resolver, verifier and workflow. Same-run owner approval must carry
the exact private evidence/SQL digest. The new activation evidence explicitly
requires the successful emergency qualification. No production credential
permission is added. The shared changes require full CI and protected merge;
this PR is not deployment authority. Private COPY staging/logging and the
temporary quota-only TEST probe still require qualification before acceptance.

## Quota and private staging component qualification

On 23 December 2026 at 10:53 UTC the nonce/expiry-bound quota-only TEST diagnostic
reported 16 of 20 used, four available, zero market-data requests. Exact source
readback passed and the original TEST worker (both files and JWT verification)
was restored exactly. TEST readback retained nine executions, zero pending,
zero route/wake/staging secrets, and 16 local reservations. At this observation
the ACTIVATE gate is closed. At that time the plan was to re-render a fresh TEST diagnostic and restore its
predecessor. That plan is superseded by the dedicated-account section below.

The private stage now accepts only the publishable anon JWT, fixed production
gateway, and eight SHA-256 retention proof references; no EODHD key or private
document plaintext enters COPY. Both hosted environments reported DDL logging,
no duration statement logging, and zero parameter-on-error logging. These settings
are checked in the actual stage before transmitting COPY data. Hosted TEST
verified the staging/gateway/Vault/cleanup SQL with synthetic digest references
and explicit rollback, using INSERT only to transport the synthetic row because
the SQL connector cannot stream psql COPY. The exact COPY protocol, rollback,
commit, cleanup and absence of the synthetic row in server logs are exercised
in an isolated PostgreSQL CI database with a synthetic Vault interface.
This component qualification does not claim an end-to-end hosted COPY before
the protected execution. Both actual-DB rollback rehearsals still precede any
commit. No production change or paid request was made.

## Dedicated target account — protected diagnostic lifecycle

The former shared-account attestation is no longer sufficient. Historical TEST
quota evidence remains TEST-only. The protected activation candidate now requires
a separate target-account window attestation and actual hosted lifecycle
qualification before it may execute. The previously qualified diagnostic logic
is reused: nonce, five-minute expiry, JWT gateway, fixed account endpoint,
bounded response, no price requests and no credential export.

The existing protected environment Edge access credential is scoped to the
cutover executor in addition to the prior Edge packages. No new credential is
created. After SQL forward/inverse rollback rehearsals and exact owner approval,
the executor creates a single dedicated diagnostic slug, requires absence before
creation, verifies identity and JWT, queries the target account, then removes
only the exact newly created diagnostic and confirms absence. The main runtime
worker is never replaced. Any uncertainty blocks activation; an expired
diagnostic is inert and needs reconciliation before retry. The ordinary local
cap of 20, admission budget of 16, 120-second freshness, same UTC day and local
ledger guard remain unchanged. The old TEST probe cannot authorize PROD.

Synthetic lifecycle tests do not constitute hosted lifecycle qualification.
Until the latter and exact main CI are evidenced, this is a candidate only.
