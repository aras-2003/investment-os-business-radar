# SDLC promotion policy v1.0

## Non-negotiable boundary

Branches and pull-request merge refs are TEST only. Production code comes exclusively
from the current protected main commit, after merge and successful main CI.
Never deploy a feature branch, PR merge ref, tag checkout, arbitrary SHA, local
working copy, or an agent-generated SQL patch directly to production.
Hotfixes and rollback migrations follow the same PR -> main -> production path.
A recovery operation uses an approved corrective commit on main, not an
unreviewed historical checkout. Runtime data operations are a separate mandate.

## Promotion sequence

1. Developer: one scoped branch/PR, baseline and contract IDs, synthetic tests.
2. TEST: isolated rehearsal from branch or PR, no production credentials.
3. Reviewer: independent review of code, contracts, quality policy and test changes.
4. Merge: required CI, approved PR and protected main; no direct pushes or bypass.
5. MAIN: rerun CI on exact merged SHA. Build/rehearse the same immutable artifact.
6. PROD: owner explicitly authorizes exact main SHA and artifact digest after
   private staging/parity, rollback and release evidence; recheck current main
   immediately before any write. Serialize deployments, never cancel an active
   production deployment. Record SHA, digest, approvals and outcome.
7. Verify deployed version, operational smoke test and drift; abort on mismatch.

If main advances before deployment, requalify the new main SHA. Never substitute
a different artifact. Release failures are BLOCKED; do not make manual MCP
DDL/Edge deployments to work around CI. No production deployment implementation
or credentials are included in this repository bootstrap.

## Required repository settings (owner action; verify separately)

- Main ruleset: require PR, current required quality checks (including
  quality-summary), review of changes to CI/policy, no force push/deletion,
  no bypass for automation. No self-approval; arrange an independent reviewer.
- Production environment: deployment branches restricted to main only; protect
  credentials and require explicit owner approval where available. If settings
  cannot enforce these controls, keep production credentials out of Actions
  and keep automated deployment disabled.
- Test environment: separately scoped credentials and database, never prod.
- Enable available secret scanning and push protection. Review before public push.

## Decision rights

Developer/agent proposes and implements; reviewer assesses independently;
repository owner approves policy changes and production release; automation
executes only authorized artifact. Missing reviewer or evidence means blocked,
not self-approval. Skills Factory is preferred when an appropriate capability
exists; discover first and record actual evidence, never claim an agent ran
when only instructions were loaded.

## Evidence contract

Record immutable SHA, artifact SHA-256, PR and CI run, environment, test scope,
approval, rollback plan and post-deploy verification. Public evidence is
sanitized; private evidence stays in the authorized private system.
The current release-readiness workflow only checks provenance and deliberately
blocks release until production evidence gates are executable.

## Public CI evidence

All Python unit tests are discovered in one dependency-qualified job, not manually
selected per test filename. The quality-summary job writes Markdown and JSON from
one set of actual prerequisite job results. Evidence records PR candidate SHA and
tested merge/checkout SHA separately, plus run ID and attempt. The artifact has
seven-day retention and contains only sanitized aggregate engineering evidence;
it does not certify production, actual financial metrics or private parity.
