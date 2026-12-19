# P01 — inactive direct Edge replacement

The protected package EODHD_DIRECT_EDGE requires the exact installed receipt
of EODHD_DIRECT_SQL and the unchanged inactive stage/claim/tick/cron baseline.
It replaces only the known claim-only worker, version 1, with the qualified
status-only direct transport. It cannot change any SQL, route, schedule,
provider credential, authorization or quota. JWT remains required.

The private evidence binds the exact predecessor metadata (including
source and bundle hashes), new source files and TEST inverse proof. The
executor reads predecessor metadata twice, revalidates protected authorization
and SQL boundary, then sends one deployment request. No retry on uncertain
outcome. It requires the same worker identity, incremented version, changed
bundle, matching Management API readback and unsigned gateway denial.
An independent exact file readback is required before route activation.
The prior source remains available in the private approved evidence;
committed restoration is a separate protected corrective release.

Hosted TEST 2026-12-19: exact previous claim-only worker deployed as version 5,
then exact target restored as version 6, both with JWT enabled and exact
two-file source readback. No pending executions, configuration or EODHD cron;
prior IUIT execution and Silver result retained, current-day reservations zero.
No source call, PROD change or SQL installation was made in that rehearsal.

Do not merge this subsequent package while the exact main SQL release is
awaiting installation; main drift invalidates its authorization.
