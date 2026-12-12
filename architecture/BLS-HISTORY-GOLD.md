# BLS historical Gold research v1

The existing production payroll MA3 and unemployment delta formulas are retained:
mean of three monthly payroll changes and difference of current and previous
three-month unemployment averages. Sahm research is current three-month average
minus minimum of the preceding twelve three-month averages, requiring fifteen
consecutive calendar months. Threshold 0.5 percentage points, not probability.
Round displayed results to four decimals and calculate the Sahm difference from
the exact difference of three-month sums before division. No mixed vintage,
imputation or treating absent months as zero. Each row exposes input month,
value, capture IDs and hashes, required/available coverage and missing months.

323 calendar months, four metrics, 1292 rows, 1250 numeric and 42 unavailable
(21 warmup and 21 missing-source results). The known October 2025 CPS gap
invalidates every overlapping Sahm window; earliest possible complete reference
month after the gap is January 2027, not a forecast of availability.
All values latest-vintage research only, not real-time historical signals,
PIT, canonical facts, strict MSS, or a full recession score. No change to
existing live/Gold functions or archive, scheduler, source or privileges.

Process G.BLS.HISTORY.001 / migration BR-G-BLS-01. Exact scoped invoker view,
private ACL, no new data table. Independent Python Decimal oracle, exact
transactional value/lineage comparison, TEST and PROD source catalog guard.
Protected package BLS_GOLD requires exact-main CI, private reviewed evidence
and owner approval. No automatic retry of ambiguous outcome.
