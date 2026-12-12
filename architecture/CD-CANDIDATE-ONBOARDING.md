# Protected CD candidate onboarding

The existing package-production workflow adds preflight-only package choices:
DOL, TREASURY, SHARED_FINALIZER, BEA, FED, CENSUS and ETFIQ. NBP and BLS
retain their existing deployment admission; other packages fail closed for
verify/deploy. No new environment, credentials, schedule or database access.

Candidate preflight runs only from public main, checks exact-main CI and
protection, pins private main and reads five fixed files from
`releases/packages/<package-slug>/candidate-v1/`. It verifies sizes,
package identity, manifest scope and SHA-256 for forward.sql, rollback.sql,
verification.sql and test-evidence.json. It rechecks both main revisions.
It never executes SQL, interprets private code or authorizes production.
PASS means artifact integrity only, not truth of test evidence.

Manifest exact fields: schema_version (integer 1), package (choice name),
scope ("TEST_REHEARSED_CANDIDATE"), files (exact four filenames mapped to
lowercase SHA-256). Manifest and evidence are private and reviewed separately.
Missing files or private main drift block. No private payload in logs.

Onboarding order: DOL (including shared runtime dependency), Treasury,
Shared Finalizer; then BEA/FED, Census and ETFIQ. Before actual deployment,
each source must have its reviewed executor, dependency and schema guards,
transactional migration, compatible rollback/corrective migration,
runtime/readback verification, current private evidence and protected approval.
Source families that share runtime functions must use coordinated baselines;
do not overwrite concurrent source changes. The existing allowlist is not
expanded until those conditions are met.
