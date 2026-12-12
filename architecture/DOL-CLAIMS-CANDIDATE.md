# BR-B-DOL-01 — national claims XML candidate

Status: **TEST qualification candidate; not admitted, not connected, not released**.
This independent source-family change does not modify NBP, BLS, Treasury, shared
scheduling, live credentials, existing source qualification, or model weights.

## Business outcome and public source

Weekly seasonally adjusted initial unemployment claims, four-week moving average,
in persons. The US Department of Labor publishes the national claims release and
offers XML access via its [weekly claims data page](https://oui.doleta.gov/unemploy/claims.asp).
The XML snapshot is not the historical release vintage. The official dated release
remains the qualification comparator; no current snapshot may overwrite a vintage.
Do not assume provider backend availability, source authorization, or automatic
release equivalence from this offline test.

## Candidate process contract

| Field | Candidate definition |
| --- | --- |
| ID and version | B.DOL.PARSE.001 / 1.0.0 (proposed, not registered) |
| Layer / class | Bronze / domain; procedural parser, not pure SQL atom |
| Implementation | `business-radar/bronze/dol/parse_snapshot_v1.sql` |
| Trigger / scope | Explicit authorized capture, one national XML snapshot |
| Input | Decoded XML text and explicit observed date |
| Output | JSON object: run date, counts, latest populated week, typed source-field rows and timestamp basis; no canonical indicator ID |
| Validation | Exact national root; 2–120 weeks; chronological Saturday sequence; trailing blank rows only; bounded positive integer claims; no DTD or entity declarations; backend errors rejected |
| Dependencies | PostgreSQL XML and scalar builtins; no relation reads or network |
| Side effects | None; immutable parser, invoker, empty search path |
| Failure | Explicit exception; do not capture as qualified or publish a row |
| Lineage | Caller retains source identity, capture hash, request receipt and observed timestamp; parser returns source field and source run date |
| Replay | Identical input yields identical output; publication time is not inferred |
| Budget | 100–1,000,000 characters, maximum 120 rows; 0 network, 0 writes, 0 relation reads; domain LOC limit 200 |
| Security | Deny PUBLIC, anon and authenticated function execution; verify actual roles at admission |
| Test | `tests/fixtures/dol_snapshot_parity.sql`; no-DDL probe builder under scripts/diagnostics |
| Rollback | Before admission, discard branch; after future cutover, reviewed corrective main migration to restore previous routing, with existing observations untouched |

The public candidate deliberately omits the private canonical indicator identifier
and existing integration metadata. A future Silver adapter must bind the qualified
source rows to the existing indicator without changing its methodology.

## Evidence recorded 2026-12-12

- Main baseline inspected: `17a87323a71341413cddb675c06067dff1957b76`.
- Candidate parser blob: `d175b55324149a8162e0dfd893aa506c3ee1183f`.
- Synthetic test fixture blob: `0592401bad66d98be908e1f08b7e1212063f35f9`.
- Existing production parser: read-only synthetic invocation matched the expected
  two source dates and values, trailing blank week, and explicit vintage limitation.
  No production write or real provider payload.
- Existing TEST environment: parser and comparator absent at preflight.
- TEST anonymous block generated from candidate body and synthetic fixture:
  **17/17 passed**, including a repeated valid case and 15 negative cases.
  Result: `ANONYMOUS_BODY_ONLY_NO_DDL`. No persistent DDL, migration history,
  scheduler, or market data was written. Function-level ACL, actual installation,
  deployed source identity and end-to-end equivalence remain unverified.
- Reproduce the body-only SQL with
  `python3 scripts/diagnostics/build_dol_body_probe.py`; inspect generated SQL,
  execute only in authorized TEST. For the full test, install the exact candidate
  on a disposable PostgreSQL instance with expected schema and roles, then execute
  the tracked SQL fixture. The generator is not a deployment mechanism.
- Skills Factory catalog reviewed: no applicable software implementation or SDLC
  workflow was exposed. No independent review performed.

## Remaining release path

1. Separate scoped SDLC admission of the procedural parser profile, with exact
   dependency and effects allowlist, formatted LOC/nesting and executable checks.
   The existing pure-SQL application allowlist must not be bypassed.
2. Add the approved process and append-only migration ledger entry with SHA-256,
   isolated exact-function/ACL test and rollback evidence. Reconcile current main
   and other active branches; do not change unrelated source families.
3. Qualify actual DOL XML capture on approved transport; verify dated release
   comparison for exactly the expected two weeks, reject revised or stale snapshots,
   preserve bounded retries and source lineage.
4. Connect Bronze to the existing Silver mapping and canonical release qualification;
   verify idempotency, replay and no unauthorized writes. Complete TEST queue-to-
   consumer smoke and retain existing strict model calculations.
5. Self-review exact diff/SHA, required PR CI, merge to main, rerun main CI, prove
   private parity and rollback. Release only with exact-main artifact approval
   and implemented release gates; verify PROD receipt, freshness, and consumer read.

The current main release gate is explicitly and unconditionally blocked by policy.
Do not use a direct MCP deployment to work around it. No status is promoted by
this document alone.
