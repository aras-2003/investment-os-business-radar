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
