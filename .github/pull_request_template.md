## Purpose and scope
- Process ID(s), layer(s), algorithms and changed contracts:
- Existing baseline/active parallel work checked:
- Architecture requirements and any approved exceptions:
- Test evidence, determinism/PIT/lineage, performance and rollback as applicable:

## Public repository checks
- [ ] Reviewed all changed files and history for secrets, sensitive literals, production data and restricted payloads before push.
- [ ] Used only synthetic test data; CI logs/artifacts contain no private information.
- [ ] Bootstrap checks and all applicable implemented gates passed; missing evidence explicitly marked UNVERIFIED.
- [ ] No changes to production, data rights, runtime schedules or methodology outside the approved scope.

## Promotion and review
- [ ] Scope is TEST only until merged to main; no production credentials or deploy from this branch.
- [ ] Changes to CI, architecture rules, business methods and acceptance criteria are separately disclosed and reviewed; owner authorization recorded where required.
- [ ] Exact candidate SHA, CI run, test evidence and rollback plan are recorded; no missing evidence marked PASS.
- [ ] Production rollout (if applicable) will be authorized separately for the exact current main SHA after main CI.

## Review evidence (required before merge)
- Mode: SELF_REVIEW / INDEPENDENT_REVIEW
- Independent reviewer and evidence, or NOT_PERFORMED (approved solo mode):
- Reviewed commit SHA and base:
- Full diff, contract/architecture, negative paths, test quality, publication safety and rollback findings:
- Corrections and unresolved risks:
- CI run for reviewed candidate:

Do not merge with unresolved material findings or missing mandatory evidence. Self-review is not GitHub approval.
