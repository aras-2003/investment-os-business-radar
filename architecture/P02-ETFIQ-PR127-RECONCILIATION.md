# P02 — reconciliation of superseded PR #127

Status: 12/12 artifacts reconciled; recommend close without merge
after P07 acknowledgment. Preserve the old branch and immutable history.
Do not merge the older implementation into main.
Exact old PR #127 head 38d3c10e2ea8d6b282e9aa6d22e10b734529b943.
Current source-local successor #133 input 7fb6401b55242d4ab0058748d5f00c8b764dfbb7.
Exact main af2a3f2666888323b52d88fe7bf7286f9f479e2f.

## Per-file disposition

Paths below are relative to the repository. Git blob comparison
covered both main and current #133; main successor blobs match #133.
No application or fixture from #127 needs to be merged a second time.

| Old path | Disposition | Old blob | Main/successor blob |
| --- | --- | --- | --- |
| business-radar/bronze/etfiq/computed_capture_v1.sql | Identical on main | 1b373d0acdde50edf8586a80e784b25ab3eed487 | same |
| business-radar/bronze/etfiq/response_evidence_v1.sql | Main successor adds response size limits | 89b0547ec11ee860824877788d031b27f9ef590b | 60e4954f483aa279ac1c503afe7e7261ace9a004 |
| business-radar/silver/etfiq/bind_capture_v1.sql | Main successor requires explicit finite timezone-bearing cutoff | 6d77c062574c3bccd911c8df6c89b84866e044d6 | 8cecf7965f6b0437067e85680f9cb7c515395d7a |
| business-radar/silver/etfiq/project_v1.sql | Main successor adds finite observed date and strict date formats | 30ddf0e4b917d4699b3e2d5a9940665fc2d49d54 | 0808e5c8f32bd2a028446f175ceb00606ab3eb1d |
| tests/fixtures/etfiq_computed_capture.sql | Identical on main | a8df9f8e10bd80006899fa71bce139d5c439a10e | same |
| tests/fixtures/etfiq_bind_capture.sql | Main regression extends implicit-time rejection | 161a03da2cbf7cb6554c5ec0e8f3410567744eb3 | 04f9486cf9bc3f339446823f656252867c452140 |
| tests/fixtures/etfiq_projection_parity.sql | Main regression extends relative-date rejection | a339b305141db9ebe86bce18ca502e6cd18426b2 | d21e9542adcf513a73645297ef9cf89280bce466 |
| tests/fixtures/etfiq_response_evidence.sql | Main regression extends oversized-response rejection | dae64519d4f0d456dcecba5559ff3f0ae2de7d84 | 46397a3d337af56e741bfc9df0c5e19a5a80932e |
| business-radar/silver/etfiq/MIGRATION-EVIDENCE.md | Historical evidence, retain exact old ref | d39e7b736414e09e9bbc004a89afbd41aefb23ef | evidence below |
| business-radar/silver/etfiq/registry-proposal.json | All four proposed IDs already registered on main; archive old proposal | 649d366d1b7d519deac6635a3b60efcceb2798a1 | architecture/processes.json |
| tests/fixtures/etfiq_history_parity_rehearsal.sql | Preserve immutable historical-only harness; needs private retained inputs | f23f9feb31a3079d55460d73c3342799b940badd | evidence below |
| tests/fixtures/etfiq_replay_rehearsal.sql | Historical mock writer, superseded by exact candidate writer/regression; preserve old ref only | 732a38fc071cbd5379c31ee2dc05ceae87e4c962 | P02 writer suites |

Counts: 2 identical, 6 strengthened successors, 4 historic-only
artifacts retained by immutable reference; 12/12 accounted for.
All four original proposal IDs B.ETFIQ.EVIDENCE.001,
B.ETFIQ.COMPUTED.002, S.ETFIQ.PROJECT.001, S.ETFIQ.BIND.002
exist on main as PILOT_NOT_CONNECTED. Not runtime activation.

## Historical evidence preservation

- [Original migration evidence](https://github.com/aras-2003/investment-os-business-radar/blob/38d3c10e2ea8d6b282e9aa6d22e10b734529b943/business-radar/silver/etfiq/MIGRATION-EVIDENCE.md).
- [Original registry proposal](https://github.com/aras-2003/investment-os-business-radar/blob/38d3c10e2ea8d6b282e9aa6d22e10b734529b943/business-radar/silver/etfiq/registry-proposal.json).
- [Historical projection harness](https://github.com/aras-2003/investment-os-business-radar/blob/38d3c10e2ea8d6b282e9aa6d22e10b734529b943/tests/fixtures/etfiq_history_parity_rehearsal.sql).
- [Historical replay mock](https://github.com/aras-2003/investment-os-business-radar/blob/38d3c10e2ea8d6b282e9aa6d22e10b734529b943/tests/fixtures/etfiq_replay_rehearsal.sql).

The old evidence records six retained automated batches, 18 page groups,
245/245 exact projected observations, zero extra/missing, synthetic
response digests only; latest batch 61/61, exact DR04/05 comparison.
It records 83 unresolved occurrences as of the old readback, not a
current backlog count. Do not fabricate original captures or settle
historical gaps on the strength of the rehearsal. Two approved manual
UCITS profiles remain outside automated scope (61/63 automated).
Retained-data inputs were private and are not reproduced here.
The historical replay mock is not a release input; exact candidate
writer, atomic receipts and contention are covered in successor #133.

## Closure and remaining work

Keep #133 as source-local implementation and #148 as P07 common
integration. Close #127 without merging once P07 accepts this mapping;
do not delete its branch or rewrite history. Old proposal and rehearsal
are not new runtime/migration candidates. No closure executed here,
no registry, workflow, runtime or data changes. No tests rerun:
artifact reconciliation only. Current #133 CI 49184962092: five PASS,
sql-static/quality-matrix/summary FAIL. Main admission of remaining
writer/transport/runtime, exact integrated contention, live transport,
durable TEST and protected CD remain separate gates. Independent review
NOT_PERFORMED.
