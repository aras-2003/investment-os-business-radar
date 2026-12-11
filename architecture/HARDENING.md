# Quality hardening and promotion policy

This public bootstrap does not contain production source or all business metric definitions. The matrix lists all 18 architecture requirements and all 10 model families; the exact atomic metric inventory must be reconciled against the authorized private catalog and source before promotion. No formulas, weights or provider rules are inferred.

## Gates

- `bootstrap-policy`: policy/graph/path checks and synthetic unit tests.
- `quality-matrix`: completeness of AR01–AR18 and DR01–DR10 coverage requirements, no unverified requirement promoted by editing a JSON status. In bootstrap, application SQL/source additions fail closed until a reviewed reconciliation gate is implemented. No fake green production verdict.
- `sql-static`: PostgreSQL 17 parser-based syntax and SQL-function body checks on synthetic examples; it will parse tracked SQL, block unclassified functions, and reject unsafe or unverified constructs. Full migration parity, PL/pgSQL canonical formatting, semantic call graph and integration tests remain separate gates. The checker is deliberately not a replacement for the database.
- `secret-history`: version/digest-pinned Gitleaks on reachable checked-out history; logs redacted. This cannot prevent already-published secrets, and cannot prove that arbitrary private business data is absent.
- `release-readiness`: manual release validation, not deployment; intentionally blocks release while production reconciliation and executable evidence gates are missing. No production credentials or deploy job.

- `workflow-lint`: pinned actionlint validates workflow syntax and expressions.
- Private inventory reconciler: compares exact metric ID sets and contract completeness; synthetic negative tests run within quality-matrix. Actual production files never enter public CI.

- `readability`: Ruff canonical format/lint and tracked text hygiene.
- `postgres-integration`: isolated PostgreSQL 17 synthetic contract, PIT, replay, ACL/RLS and rollback smoke tests. Not production regression.
- `quality-summary`: human-readable aggregate report, fails closed if any required job is failed, skipped or missing.

Require all eight PR checks in branch protection. Never merge code with failed or missing mandatory checks. Main may not be protected yet: configure a ruleset in GitHub Settings and verify it independently. Require PRs, up-to-date branch, named status checks, no force push/deletion/bypass. Enable secret scanning/push protection, Dependabot, and restricted Actions permissions. Before first merge, review workflow changes. Solo-maintainer self-review is permitted under RELEASE-POLICY.md; no independent approval is implied. Configure mandatory local pre-push secret scanning and human publication review; the tracked hook is opt-in and not a server-side gate.

## Release evidence — fail closed

Do not replace missing evidence with a boolean or hand-written PASS. Every active atomic metric must have a versioned contract, canonical implementation mapping, explicit source/units/period/as-of, positive and negative fixtures, no-change and correction tests where applicable, and lineage. Every DR model must have reference results for approved methodology and explicit gap status. A blocked or not-due metric can be legitimate only under its approved contract, not treated as an invented numeric value. Require complete reconciliation of the active metric ID set; count alone is not sufficient. Never publish private IDs or values merely to satisfy CI.

Next: import sanitized current code on a coordinated branch, register canonical process and metric contracts, compare migrations and inventory privately, implement isolated integration/rollback/ACL tests and per-process resource budgets, add evidence-bound release and drift checks. Existing runtime scheduler is unchanged.

## Public safe checks locally

```sh
python3 scripts/check_architecture.py
python3 scripts/check_quality.py
python3 -m unittest discover -s tests -p 'test_architecture.py' -v
git config core.hooksPath .githooks
```

Install pinned dependencies for parser tests using requirements-ci.txt. The pre-push hook requires installed Gitleaks and scans the local history, not private production data.
