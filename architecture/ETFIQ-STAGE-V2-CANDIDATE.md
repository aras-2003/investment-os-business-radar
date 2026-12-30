# ETFIQ disabled-stage finalizer upgrade — candidate

Refs #218 and #300. This is a read-only source qualification, not an
executable CD admission. The existing stage v1 manifest remains immutable.

- Predecessor: installed disabled stage, finalizer migration
  BR-C-ETFIQ-BATCHFINAL-01.
- Successor: BR-C-ETFIQ-BATCHFINAL-02, exact v2 source; one
  different-vintage predicate change and replace-in-place DDL.
- Inverse: exact predecessor function with replace-in-place DDL; require
  verified predecessor and successor catalog fingerprints and ACL.
- No execution of the full v1 installer, no trigger enablement,
  no scheduler, provider, retry policy, Gold, or data operation.

Run `python3 -m scripts.etfiq_stage_v2_candidate --commit <full-sha>`
to verify the pinned v1 closure, the new ledger dependency, both source
digests and the exact reversible delta. The resulting hash identifies
only the public source pin, not a private deployment artifact.

Before protected CD admission, qualify the affected private catalog,
disabled reservation, zero pending ETFIQ dispatches, existing receipt
routing and ACL. Rollback-only rehearsal and independent readback are
mandatory. Do not silently overwrite TEST drift or activate either
environment. Full current production-shaped TEST and natural-cycle
acceptance remain separate gates; the synthetic 214-target regression
does not establish source freshness or the actual 600-second budget.
