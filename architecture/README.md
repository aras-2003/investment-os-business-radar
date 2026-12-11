# Architecture as code — bootstrap v0.1

## Boundaries
Bronze -> Silver -> Gold. Bronze retains permitted source evidence; Silver normalizes and qualifies facts and computes elementary metrics; Gold consolidates domain results, classifications and decision-support states. No fourth data layer. The control plane coordinates events, dependencies, retry, health and evidence. Consumers read validated products; publication must not recalculate unrelated business logic.

## Required process contract
Stable process ID, layer, purpose, algorithm and version, typed input/output, explicit scope/time and dependencies, trigger, quality status, lineage, idempotency, transaction boundary, side effects, resource budget and test cases. The same canonical inputs, method, configuration and as-of produce the same semantic result. Technical execution timestamps are separate. Missing or invalid inputs are explicit statuses, not invented values.

Logical units are granular; physical SQL execution is set-based. Incremental recomputation covers only affected keys/windows. Persist intermediates only with measured reuse or historical-reconstruction value.

## Gates and evidence
The machine-readable policy lists AR01–AR18 and initial complexity limits. The bootstrap check validates the policy, a minimal process registry and forbidden tracked paths. It does NOT parse SQL, certify actual dependencies or enforce runtime budgets. Production source inventory and a sanitized migration reconciliation are prerequisites for these next gates.

Future PR gates: parser/formatter and per-function LOC/nesting, contracts-to-handler mapping, dependency/layer analysis, deterministic replay, idempotency/PIT/lineage, ACL/RLS, unit/integration/regression tests, measured performance and rollback. Distinguish FAIL, UNVERIFIED, LEGACY_DEBT and APPROVED_EXCEPTION. No new unapproved violations. Do not hide existing violations in a blanket exemption. CI is not runtime ingestion scheduling.

## Public boundary
Only reviewed code and synthetic fixtures belong in this repository. Private source authorization, portfolio values and production configuration remain outside Git. Never publish raw database dumps or credentials. CI uses no production connection, no paid runner, and no deployment credentials in this bootstrap. CI checks happen after a commit is published and cannot prevent all public disclosures; pre-push review and secret detection are mandatory. Enable the available repository secret scanning/push protection and main branch protection in repository settings.

## Adoption
1. Coordinate with existing developers and reconcile the deployed schema/migration history to sanitized source.
2. Establish the versioned baseline, per-function classifications and exceptions.
3. Turn on mandatory SQL/contract gates and isolated tests.
4. Only then enable gated deployment, with staging evidence and explicit production approval.
