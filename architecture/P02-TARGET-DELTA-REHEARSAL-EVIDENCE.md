# P02 shared schema delta rehearsal — 2026-12-14

Exact main f2e96a76aee8db8de5b3758b3b323bff616313e9; main CI 49360529421 8/8 PASS.
PASS_P02_TWO_TARGET_DELTA_V7_V4 on hosted TEST with BEGIN, isolated temporary
tables cloned from actual TEST tables including all constraints/indexes,
existing TEST rows copied in-database, savepoints per variant, final ROLLBACK.
No production rows or private payloads exported. Five source SQL digests
checked against main ledger before rebinding investment_os_internal to pg_temp.

Test path: actual TEST v5/v2 without retrieval; apply direct cumulative v7,
execution v3, v4, retrieval schema, ETFIQ terminal guard. Production-shape
path: start from same clones; emulate actual PROD Bronze DOL-only variant
using exact read-only catalog constraint definition (digest in draft),
canonical v3, existing retrieval schema and one synthetic existing event.
Apply only v7, v4 and ETFIQ guard. Do not recreate retrieval or v3.
Actual production DOL history row compatibility was independently checked
by evaluating v7 constraint against all current captures, read-only.

Both paths: existing TEST captures and execution rows preserved byte-for-byte
(excluding new nullable execution columns); BLS and ETFIQ guards enabled;
Retrieval Event RLS and no broad role privileges verified. Valid synthetic
ETFIQ capture accepted, wrong URL and unrelated EODHD scope rejected;
unbound successful terminal update rejected, bound event then success
accepted. Production-shape path preserves existing synthetic retrieval
row with no recreation or data loss. Separate cleanup confirmed no temporary
relations/functions and no durable ETFIQ capture or retrieval table in TEST.

Pins and target paths: architecture/P02-ETFIQ-TARGET-DELTA-DRAFT.json.
No schema version downgrade, no v6 intermediate on PROD, no v8 EODHD
expansion in ETFIQ-only release. The v7/v4 variant must be coordinated with
P01/P07 and rechecked against exact live catalog before protected release.
This is isolated proof, not durable TEST or PROD deployment. It does not
qualify a final deployment executor, all finalizer admissions, live provider
calls or the private release manifest. Independent review NOT_PERFORMED.
