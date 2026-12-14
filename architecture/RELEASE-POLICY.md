# SDLC promotion policy v3.0 — federated scoped promotion

## Non-negotiable boundary

Branches and pull-request merge refs are TEST only. Production code comes exclusively
from the current protected main commit, after merge and successful main CI.
Never deploy a feature branch, PR merge ref, tag checkout, arbitrary SHA, local
working copy, or an agent-generated SQL patch directly to production.
Hotfixes and rollback migrations follow the same PR -> main -> production path.
A recovery operation uses an approved corrective commit on main, not an
unreviewed historical checkout. Runtime data operations are a separate mandate.

## Scope and decision rights

The release unit is a versioned package and its affected dependency closure, not
the entire historic platform. Record the legacy baseline and unresolved drift;
unrelated legacy debt is not a veto. Drift in a touched identity, dependency,
security boundary or shared scheduler is a blocking issue until resolved.

| Decision | Required evidence / authority |
| --- | --- |
| Standard implementation within an admitted profile | Contract, tests, exact-source review and CI; no new source-specific policy exception |
| Routine package promotion | Existing approved source and runtime scope, exact-main evidence, tested rollback, protected CD, and standing authorization encoded in that workflow |
| First production cutover or new source/transport rights | Explicit owner authorization and affected-scope operational evidence |
| Necessary shared runtime, exact profile, registry/ledger or protected package changes within approved scope | Workstream-owned SDLC; coordinate actual conflicts and dependency closure; preserve all gates; no routine P07 approval |
| Destructive change, security/permissions, methodology, scheduler, source rights or release policy/gate change | Explicit owner decision; no standing authorization |

The owner approved scoped promotion on 2026-12-12 and the federated mandate on 2026-12-14. Standing authority
does not by itself enable deployment: until the package's protected workflow
actually implements and verifies the relevant authorization, retain explicit
exact-artifact approval. Never weaken a stricter active workflow by interpretation.

## Federated execution and shared integration

Each stream owns its affected package end to end through production readiness.
Necessary shared contracts, profiles, runtime, registry/migrations and protected
CD implementation are within this mandate if they preserve approved rights,
architecture, budgets, methodology, security and release gates. P07 is the
architecture/conflict coordinator, not a mandatory routine approver or author.

Before shared edits, announce affected paths, IDs and dependencies in the
central coordination issue. Resolve actual overlap with the affected streams,
not by global HOLD. A conflicting interface, migration order or material
system risk blocks only the affected scope until resolved. If no such conflict
exists, proceed without waiting for P07. Serialize shared merges through
protected main: verify current base and required CI on the exact candidate,
refresh stale evidence, merge one shared change at a time, then verify exact
main CI before the next dependent merge. Do not bypass branch protections.
Maintain append-only migration history and reconcile process IDs/digests.
Each stream records its self-review and closure evidence. Separate SDLC and
functional changes; preserve TEST isolation. This is organizational authority,
not new platform permissions, source rights or production activation authority.

## Promotion sequence

1. Developer: one scoped branch/PR, baseline and contract IDs, synthetic tests.
2. TEST: isolated rehearsal from branch or PR, no production credentials.
3. Review: documented self-review in the approved solo-maintainer mode below;
   independent review when available.
4. Merge: required CI, documented review, resolved conversations and protected main;
   no direct pushes or bypass.
5. MAIN: rerun CI on exact merged SHA. Build/rehearse the same immutable artifact.
6. PROD: verify authorization for the exact main SHA and immutable artifact under
   the package's protected workflow. Require private affected-scope staging/parity,
   rollback and operational evidence; recheck current main immediately before any
   write. Serialize deployments, never cancel an active production deployment.
   Record SHA, digest, authorization and outcome.
7. Verify deployed version, operational smoke test and drift; abort on mismatch.

If main advances before deployment, requalify the new main SHA. Never substitute
a different artifact. Release failures are BLOCKED; do not make manual MCP
DDL/Edge deployments to work around CI. The generic whole-platform bootstrap has no deployment authority; a qualified
package workflow is the only permitted production executor.

## Required repository settings (owner action; verify separately)

- Main ruleset: require PR, current required quality checks (including
  quality-summary), review of changes to CI/policy, no force push/deletion,
  no bypass for automation. Required approvals may be zero in solo-maintainer mode;
  independent GitHub approval is not currently mandatory.
- Production environment: deployment branches restricted to main only; protect
  credentials and require explicit owner approval where available. If settings
  cannot enforce these controls, keep production credentials out of Actions
  and keep automated deployment disabled.
- Test environment: separately scoped credentials and database, never prod.
- Enable available secret scanning and push protection. Review before public push.

## Decision rights

Each stream proposes, implements, qualifies, self-reviews and merges its own
scoped package through the protected PR and CI process. P07 coordinates actual
conflicts and system-level dependencies. The repository owner authorizes policy
changes and first/escalated production releases; routine release only under
existing executable standing authority. Automation executes only the authorized artifact. Skills Factory is preferred when an
appropriate capability exists; discover first and record actual evidence, never
claim an agent ran when only instructions were loaded.

### Approved solo-maintainer mode

The owner accepts the temporary absence of an independent reviewer. Lack of a
second reviewer alone does not block a PR. Record review mode SELF_REVIEW and
independent review NOT_PERFORMED; never describe this as independent approval.
Before merge, reread the full diff against its base, inspect failure paths,
architecture/contract changes, test adequacy, public disclosure and rollback;
record findings, corrections, residual risks, exact reviewed SHA and actual CI
run in the PR. Repeat on material changes; unresolved material defects or missing
mandatory evidence block promotion. Do not mark self-review as a GitHub approval.
A fresh agent/context may assist when available, but independence is not assumed.

This exception does not waive CI, PR, main-only provenance, source rights,
security or release evidence. Changes to release gates, permissions, methodology
or risk limits require owner authorization. First cutover and escalated production changes require separate explicit owner
approval for the exact main SHA and artifact digest. Routine standing authority
must be implemented in the protected package workflow before it can be used. Reassess
solo-maintainer mode when an independent reviewer becomes available; only the
owner may change the exception or require GitHub approvals.

## Evidence contract

Record immutable SHA, artifact SHA-256, PR and CI run, environment, test scope,
approval, rollback plan and post-deploy verification. Public evidence is
sanitized; private evidence stays in the authorized private system.
The generic readiness workflow verifies exact-main CI and candidate artifacts.
Its whole-system release gate remains blocked while that baseline is unreconciled.
A scoped candidate can pass artifact verification independently; this is not
private target qualification or a deployment receipt. Protected per-package CD
verifies the affected dependency closure and actual release conditions.

## Public CI evidence

All Python unit tests are discovered in one dependency-qualified job, not manually
selected per test filename. The quality-summary job writes Markdown and JSON from
one set of actual prerequisite job results. Evidence records PR candidate SHA and
tested merge/checkout SHA separately, plus run ID and attempt. The artifact has
seven-day retention and contains only sanitized aggregate engineering evidence;
it does not certify production, actual financial metrics or private parity.

## Evidence-bound TEST bundle v2

A passing quality-summary produces a deterministic ZIP of the committed TEST-only
migration ledger and its registered SQL bytes. Each SQL SHA256 must match the
ledger. The report binds that bundle digest to the tested checkout and run attempt.
The artifact is a synthetic candidate, not an authorized production package.
The release-readiness manual workflow requires a successful exact-main push CI
run ID. It reads run/attempt/jobs/artifact metadata directly from GitHub using
read-only Actions access, requires all eight named jobs, checks the downloaded
archive SHA256 against GitHub metadata, validates the report and rebuilds the
bundle from exact checked-out main to compare bytes. Expired, missing, stale,
PR-only or mismatching evidence fails closed. It never trusts a manual PASS field.
Only public sanitized code and reports are bundled. Whole-system release remains
blocked; the optional NBP candidate verification returns its scoped result without
requiring whole-system reconciliation. It never deploys. Additional package
executors must implement equivalent or stronger actual evidence checks.

## Operator interaction

Owner-approved direction: routine admitted releases shall use standing authority
and automatic resolution of exact-main CI and artifact identity. No operator hash
entry. First cutovers and escalations require a real owner approval of the exact
verified immutable run; a redundant typed hash comment is unnecessary when the
protected workflow checks the run, successful verification and identical artifact.
Do not enable unattended production execution until a tested standing-authority
executor and environment protection boundary exist. NBP first cutover remains
protected by the existing environment reviewer. BLS uses exact-main protected
preflight evidence to resolve the private identity before the same-run approval;
the protected executor rechecks that exact preflight and rebuilt ZIP.

## Historical scanner adjudication

The reviewed historical exceptions are three immutable commit-scoped
fingerprints: ordinary NBP parser test prose and the explanatory comment in
an earlier exception file (PR #102), plus the synthetic legacy smoke fixture
identifier at aab7797e800a4c47f42e472110696ed629474e49, line 33 of
`tests/fixtures/p07_etfiq_monitor_patch_parity.sql` (generic-api-key).
None contains a credential. The third is a fixed test run identifier,
not a secret or provider authorization. The exact file,
including its terminating newline, is checked before invoking the pinned
scanner. Additional entries, a commit-independent entry, a missing file,
or a symlink fail the gate. All refs and all built-in rules remain in scope.
Only finding location metadata is emitted; the redacted temporary report is
removed on exit. The scanner exit status remains authoritative. No general
allowlist or scanner bypass is authorized. Any further exception requires
separate review and owner decision under the existing policy.
