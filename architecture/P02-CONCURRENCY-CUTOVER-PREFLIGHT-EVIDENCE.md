# P02 concurrency and cutover preflight — 2026-12-14

Main 3381cc1ec49d9b9869eaba8ba2333c14fa483d9f; no production writes.
Exact #189 evidence-only draft 8d9c581e381941c21bf11ca7f556c3be35fb4346.
CI 49354116902 8/8 PASS; postgres job 151883131483:
- 34 ledger digests and 10 candidate blobs verified.
- Page/page, batch/batch, page/batch, COMMIT/ROLLBACK: 6/6 actual advisory waits.
- Every case: 3 observations, 4 receipts, 1 attempt, 1 event, zero archives.
- Cross rollback B=NOT_FINALIZED; retry restores complete outcome.
- Synthetic application queue/parser/slot, actual cumulative schema v8/v4 and canonical P02.
- #186 attempt writer blob bab947de34c51a1912e582d5c1ec98d60f7b68b7 equals tested #148 candidate.

Read-only production catalog:
- ETFIQ tick digest matches #148 draft; unique patch anchors 2/2.
- Worker receipt audit digest matches; unique anchors 7/7.
- Runtime health digest matches; unique anchors 3/3.
- Generic receipt trigger excludes NBP pair and BLS single, not ETFIQ page.
  Exact scoped exclusion and two disjoint ETFIQ binder predicates drafted.
  Temporary marker-trigger probe PASS 11/11, not live routing qualification.
- Legacy DUE 9 terminal batches, all archived, 433 receipts, zero archive
  errors, zero pending, zero DUE archive-eligible. Legacy receipt_finalized_at
  null for all nine is not an unprocessed batch; preserve archives, do not backfill.
- ETFIQ exists in protected package input list but is preflight-only, not
  deploy allowlist. No deployment permitted until exact package admission.

Next: P07 #185/#186 and remaining source-local reservation/capture/page/batch/
route admissions, coordinated actual generic receipt trigger regression,
fresh durable TEST and protected package CD. Do not merge evidence bundles
or #189. No Gold, source rights, schedules, permissions or production changes.
Independent review NOT_PERFORMED.
