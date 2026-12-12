# DOL Silver publication candidate v1

Status: DRAFT / NOT ADMITTED / no production write authority.

## Process contract (proposed)

- ID: S.DOL.PUBLISH.001, version 1.0.0, Silver domain, maximum 200 formatted LOC,
  maximum nesting 3, at most two observation inserts and one receipt insert,
  no network I/O, no updates/deletes and no new persistent relations.
- Input: exact automatic run key and existing due occurrence ID. A trusted
  private dispatch/capture dependency must bind the official dated PDF, its
  validated pair, hash, byte size and release identity to the run and scope.
  No arbitrary client-provided facts or provenance flags.
- Dependencies: existing approved source registry, occurrence queue, canonical
  observations and ingestion receipts, point-in-time validator, receipt trigger;
  proposed private `radar_runtime.require_dol_capture_v1(text,bigint)`.
- Algorithm: lock the source identity, require exact two dates and a valid
  capture, preserve publication vintage, append new revisions only when the
  dated release is newer, reject conflicting same-vintage and out-of-order
  data. Exact same-run replay returns the prior receipt; existing identical
  same-vintage facts may be matched only if canonically valid. Both rows and
  receipt are committed atomically only if the existing queue resolves that
  occurrence to the actual bound receipt. Successful same-vintage reconciliation
  must not be recorded as a retry attempt.
- Lineage: official dated source URL, capture SHA256, run key, release date,
  receipt observation IDs and matched IDs, existing trusted trigger evidence.
  Technical retrieval/receipt time is separate from the verified release time.
- Security: invoker, empty search path, revoke execution from PUBLIC, anon,
  authenticated and service_role. Only a separately qualified trusted caller.
- Rollback: any missing binding or canonical validation raises an exception
  and rolls back both rows and receipt. After a future release, corrective
  main migration disconnects the adapter; preserve historical observations.

## Discovered integration gap

The existing automatic receipt trigger does not cover DOL. The existing
macro and qualified-global writers do not admit this source group. Do not
bypass these controls by selecting a different run-key prefix or constructing
fake worker provenance. The candidate therefore checks the actual receipt
binding after insertion and fails closed if it is absent. The dependency
and receipt-trigger extension require a private baseline review and actual
TEST transport evidence before admission. No new schedule is required:
reuse the existing occurrence queue and bounded retries.

## Tests

`tests/fixtures/dol_silver_dependencies.sql` defines synthetic tables and a
mock trusted capture/receipt binding, never to be installed on a real target.
The actual candidate file is exercised by `run_postgres_smoke.sh` with
`dol_silver_publication_tests.sql` in a fresh offline database. Tests cover
first pair, idempotent replay, revision retention, queue resolution, missing
receipt binding rollback, bad expected pair, conflicting replay and ACL.

Current main admits no bounded-write application profile. This branch is
intentionally a draft; the mandatory application/contract/SQL gates remain
in force. The integration test must not be interpreted as migration
admission, private dependency qualification, release permission or a PROD
receipt. Do not merge until the separate scoped persistence gate is approved
and executable, the process and ledger are registered, and full CI passes.
