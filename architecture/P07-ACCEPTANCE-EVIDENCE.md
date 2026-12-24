# P07 M34–M36: independent acceptance evidence comparator v1

The existing archive, BR-B02 delivery ledger and pre-dispatch manifest contracts
remain authoritative. This read-only audit helper compares independently retrieved
normalized observations. It does not create pages, write evidence, change
the report recorder, authorize source dispatch, or treat a retrospective or
shadow capture as a natural manifest.

## Contract

- `compare_delivery`: one Warsaw brief date, authoritative archived identity
  and digest, ten canonical model rows, independently extracted Notion and chat
  artifact identities/rows, actual scheduled run metadata, and the canonical
  ledger identity and page readback. For the existing 08:30 nominal task,
  early starts are permitted; a different date, nominal schedule, run, archive,
  or model set is not accepted. The caller must independently retrieve the
  configured task's history and output, not copy the ledger's claimed status.
- Each model row contains a unique DR01–DR10 code, canonical presentation
  status, and strict score and coverage as normalized display-precision
  strings or null. Mapping presentation labels and rounding must use the
  current report contract. Missing values are not zero. Do not copy the
  expected model rows into the observations or invent missing fields.
- `compare_manifest`: existing pre-dispatch snapshot envelope and independently
  collected terminal dispositions for the same slot. Compares distinct
  positive occurrence IDs, timestamp order, digest shape, empty scope evidence
  shape, and exact-set difference. Distinguishes accounted failures from
  resolution. It does not authenticate the supplied digest, policy, capture
  origin, receipt or lineage. The existing trusted structural guard and
  runtime receipt validation remain required.
- Output is a deterministic structured comparison: MATCH, mismatch, invalid,
  incomplete, or unverified. A matching chat artifact is not a user receipt.
  Full cycle and end-to-end verification are deliberately never asserted by
  this comparator. Do not use it as a production release gate.
- No network, persistence, new dependency or credential. One supplied slot
  and day at a time; model comparison O(10), manifest comparison O(n log n)
  for sorted missing/extra IDs; caller must use an existing bounded slot
  scope. Only aggregate status should be published; evidence remains private.

## Admission

Run the existing repository architecture checks, all discovered unit tests and
mandatory CI for the exact candidate. Reuse the current independent audit
rather than deploy another scheduler. Validate the real adapter's normalized
inputs against separately fetched archive, ledger, Notion and task output,
including an absent/truncated output case. Runtime admission is not in this PR.

Manifest closure requires a contemporaneous immutable scope capture before
the actual dispatch, exact settlement and actual receipt lineage. The shadow
journal and reconstructed queue must not be retroactively promoted. Integrate
only through the existing scheduler/recorder path after hosted TEST parity and
protected release; never change historical flags or fabricate empty scopes.

Rollback: remove the isolated comparator and its tests via normal protected PR;
no state migration, DB changes or external side effects.
