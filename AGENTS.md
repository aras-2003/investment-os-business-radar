# Agent engineering contract

This public repository is intended to become the technical source of truth for Business Radar. It currently contains only a sanitized bootstrap. Do not treat it as a complete production baseline.

## Mandatory development rules
- Read architecture/standards.json and the public architecture guide before coding. Reconcile the current branch, active pull requests, and the actual deployment baseline. Coordinate overlapping changes; do not overwrite another agent's work.
- Exactly three logical data layers: Bronze (authorized captures/evidence), Silver (typed qualified facts and elementary metrics), Gold (consolidated business states and scores). Control plane is cross-cutting; reports are consumers.
- One processing unit, one explicit purpose, deterministic algorithm, typed inputs/outputs, version, scope, trigger, dependencies, lineage, failure behavior, tests and resource budget. Atomic logical execution; set-based physical batches. No network I/O in calculation functions. No direct raw-provider bypass from Gold.
- Follow AR01–AR18. Format before measuring LOC. Limits: atomic 100, domain 200, orchestration 150; max procedural nesting 3. No minification, artificial splitting, or unapproved exceptions. Existing debt must be baselined, not hidden or silently rewritten.
- Never alter existing strict methodology, weights, data authorization, historical archives, or runtime schedules as a side effect of refactoring. New code must comply; existing code evolves with tested parity.
- Work on a separate branch, submit a pull request, and attach real test evidence. Do not claim that a check passed if it was not run. No direct production DDL or deployment without the owner's explicit release authorization and validated rollback.
- Public repository: never commit private data, production dumps, provider payloads, access tokens, passwords, private endpoints, account details, live configuration, or sensitive identifiers. Use synthetic fixtures; review SQL literals, migration history, logs and artifacts before publishing. Public Git history cannot be made private again by merely deleting a file.
- Run the local bootstrap checks before publishing: python3 scripts/check_architecture.py and python3 -m unittest discover -s tests -v. These checks are intentionally limited; a green bootstrap check is not full architecture certification.

- Follow architecture/READABILITY.md. Keep Python canonically formatted and SQL readable; run the formatting and synthetic PostgreSQL checks. Review the CI Markdown summary and never claim production quality from synthetic fixtures.

The business mandate and operational decisions remain in the private project documentation. Keep technical decisions traceable without exporting private content.

## Release provenance and parallel work
- Follow architecture/RELEASE-POLICY.md. Branches/PR refs are TEST only. Production code must be the exact current protected main SHA after PR merge, main CI, affected-scope private release evidence and authorization enforced by protected package CD. First cutover and escalated changes require explicit exact-artifact owner approval. No direct production SQL/Edge code from a branch or chat, including hotfix/rollback. Do not configure production credentials before enforced environment controls are verified.
- Keep SDLC/process changes in a separate PR from business functionality. Reconcile overlapping changes before merge; use stacked PRs only while the baseline is unmerged. Re-run checks on main after merge.
- Discover reusable Skills Factory capabilities before inventing a process; use appropriate available skills, record the actual scope of execution, and route by risk. A loaded instruction is not an independently executed review.

## Federated SDLC v3.0 — owner-approved mandate (2026-12-14)
- Every workstream owns its full SDLC through production readiness: implementation, scoped shared changes, exact profile qualification, process/migration registration, CI/CD preparation, isolated TEST, review, protected merge and exact-main verification.
- No routine P07 approval or authorship gate. P07 owns architecture coherence and coordinates actual conflicts, incompatible dependencies or system-wide risks, not each standard change. A stream may prepare its own bounded shared admission and merge after mandatory gates and documented self-review, without waiting for unrelated work.
- Announce shared-path/ID changes and dependency closure in the central coordination issue before editing. Reconcile overlapping changes with their owners; serialize shared merges, revalidate against current main immediately before merge, and verify exact main CI afterward. Never overwrite another stream or reuse stale evidence.
- Keep policy and SDLC changes separate from functional PRs. New exact profiles and protected package paths within existing approved architecture, rights and release controls are allowed; weakening gates, broadening authority, changing methodology/security/schedules or destructive actions require owner decision.
- First and escalated production activations require separate exact-artifact owner approval. Routine production release only through already implemented standing authority in protected CD. No blanket production authorization or new credential access.

## Process and migration contracts
- Maintain architecture/processes.json and architecture/migrations.json together. See architecture/PROCESS-CONTRACTS.md. Each source needs a versioned contract and migration digest, tracked tests, resource budget and rollback. Historical migration entries are append-only. Use an admitted reusable profile and reviewed contract/ledger with actual static and isolated runtime gates; new effect classes require qualification. Existing pilot controls remain intact. Registry edits alone never authorize production.

## Review mode
- Owner-approved solo-maintainer mode: perform and document a separate self-review pass on the full diff and exact SHA before merge. Label independent review NOT_PERFORMED; never fabricate GitHub approval. Apply every mandatory CI gate and resolve material findings. Owner approval for first production cutover and changes to policy, security boundaries or methodology remains mandatory; standing routine authority requires executable protected CD. Unrelated legacy debt is recorded, not a package veto. See architecture/RELEASE-POLICY.md.
