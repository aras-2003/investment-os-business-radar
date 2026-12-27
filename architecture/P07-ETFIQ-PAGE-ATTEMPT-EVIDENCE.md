# P07 G2 — page receipt to existing failure attempt ledger

TEST-only draft; no runtime qualification or activation.
Exact hosted TEST candidate 6ed965ece1817eb02d94c1d14d2e476c212a0be7.
Attempt function SHA256 1914a37ceddcad0741a83019979f0d7b552326784d20e68566d514254898cf0e.
Reused actual deployed queue and slot definitions, actual archive identity
trigger and attempt table PK/FKs/checks, exact page binder/capture/finalizer
from #133/#148, synthetic data and temporary schema only.

PASS_P07_PAGE_ATTEMPT_LEDGER: 23 failed page receipts (22 invalid FLOW,
1 stale vintage) map to 23 BOUND_SOURCE_FAILURE attempts with actual
(receipt_id,run_key) identity, 23 RETRY_WAIT, 38 RESOLVED, zero global
archives. Exact replay returned ALREADY_RECORDED for every receipt with
no added row. Forged response digest and successful receipt rejected.
Retain existing attempt slot logic and next-day retry policy. No schema
change to attempt ledger or fake batch receipts. The first test assertion
used an ambiguous PL/pgSQL alias; corrected and reran successfully.
Final fixture line wrap is whitespace only. Rollback, no permanent writes.

Remaining: original batch scope union and all terminal page dispositions,
truthful failure receipts for missing/invalid transport with no event,
route change including existing audit/health consumers, exact runtime
admission, fresh transport, concurrency, protected CD. The existing
worker_receipt_audit_v1 joins legacy batch run_key and expects v1 evidence;
runtime_health_v1 reads legacy parsed values. Both must be reconciled
before switching route; do not copy facts or receipts to satisfy them.
Legacy ETFIQ tick archive path must not invent a global snapshot per page.
Independent review NOT_PERFORMED.
