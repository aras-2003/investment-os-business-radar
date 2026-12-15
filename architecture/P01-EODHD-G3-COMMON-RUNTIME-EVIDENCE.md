# P01/G3 — common runtime chronology and scoped capture rehearsal

Status: HOSTED_ISOLATED_TEST_PASS / NOT_ADMITTED / NOT_ROUTED.
Exact tested source and fixtures: 2eb546313f47c15fa069fb813f5f000048c16278. Shared baseline 8273b85df1bf56aac5010c360743bde58603c40d.
P07 G3 decision: source-local preparation GO; shared schema, registry,
profiles, routing and CD remain with P07. No additional source rights.

## Changes and exact source scope

Finalizer inserts event BEFORE terminal success atomically; replay verifies
capture.recorded_at <= event.recorded_at <= execution.finished_at.
Silver prepare and acceptance use the same chronology and a finite cutoff;
derive expected window from execution slot and require actual retrieval UTC
day equality, exact approved process/listing and canonical URL. Recheck
current route, retention approval and paired series. No generic linker.
No change to the existing publication writer: it invokes the revised prepare.

Test-only scope candidate preserves the entire exact cumulative v7 predicate
verbatim and adds one narrow EODHD_CURRENT_EOD_V1 disjunct: eight exact
LSE/WAR listings, URL bound to retrieval UTC date and exact 365-day window,
JSON media/parser identity, finite timestamps and 1 MiB maximum. No real
retention permission or shared schema migration is implied. P07 must
review final design (including DateStyle-independent URL checks) and
admit shared cumulative scope explicitly.

## Actual hosted TEST

1. Isolated schema with exact v1 capture DDL plus cumulative v7 scope.
   Intermediate v2–v6 migrations checked to affect only replaced scope.
   Nine existing profile samples inserted before candidate, preserved
   byte-for-byte; baseline refused EODHD. Exact existing v7 predicate
   preserved by construction, including two DOL-history PDF hash/length
   tuples (actual original PDFs were not reinserted in this rehearsal).
   Eight approved listing URL shapes accepted; eight unauthorized or
   malformed scope cases rejected (US, XPL, wrong window, extra query,
   media, parser, empty body, oversized body). This tests storage scope
   only, not qualification of synthetic prices. Rollback clean.
2. Actual v1–v4 execution DDL, actual v1/v7 capture, registered shared
   event, ETFIQ terminal guard and shared claim, plus narrow TEST scope.
   Nine deployed legacy SQL definitions remapped to four private
   disposable schemas, synthetic IUIT vault/response/price dependencies.
   Bronze: 2 successful, 7 rejected, 1 quota refused; 1 content, 2 events;
   wrong token/replay/pending/forced post-capture failure/PIT order PASS.
3. Separate committed TEST transaction: Silver 504 facts, 2 vintages,
   2 results, replay 0; original retrieval/availability retained.
   Wrong process, revoked route, pre-terminal cutoff, infinity, wrong
   selected pair rejected. Exact-event readback 2 positive / 4 negative
   PASS (wrong process/digest, early/infinite cutoff). No clock adjustment.
4. Four disposable namespaces removed; independent residual count 0.
   No live provider requests, actual quota reservations, shared database
   changes or PROD effects. Earlier tool-call budget interruption left
   zero namespaces; split setup, Bronze and Silver into separate calls.
   Initial formatting check rejected long line before commit; corrected.

## Superseded evidence and remaining gates

Previous generic-linker fixture/seed/concurrency runner and capture-only
drafts use synthetic process IDs and/or old chronology. They are historical
regression evidence, not release inputs for this G3 candidate; do not
claim those old runners pass against revised prepare. Reconcile or retire
them and run actual overlapping concurrency against the trusted route
before admission. Full Deno/real trusted transport, raw-retention authority
per series, exact admitted process IDs, common terminal guard for EODHD,
effect profiles, full CI and protected CD remain open. No source rights
were granted. Independent review NOT_PERFORMED.

## Exact artifact SHA-256

- `business-radar/bronze/market-data/eodhd/finalize_receipt_v1.sql`: `76089946158dd920e7a41438d3ab2d3b6190f681dc702bee311214ffceff536a`
- `business-radar/silver/market-data/eodhd/prepare_event_v1.sql`: `7c3b20a99304d11f2f760552eb5d6dde52c61e15b00cbcca7ec96fb2882f32aa`
- `tests/fixtures/eodhd_event_acceptance.sql`: `52773aa53698497a5624d564230b4c4534d3fe4c4382c0e0ed3dc985329e15bc`
- `tests/fixtures/eodhd_trusted_finalizer_parity.sql`: `b7acb6f9943f4d2d9eeab4a839b6e66c8c220dff5632928293bee37125ad3b95`
- `tests/fixtures/eodhd_trusted_silver_parity.sql`: `7ee4f1c99971cbb8efde209f593566eadef8f0341515d8ff022e349bca63df90`
- `tests/fixtures/eodhd_trusted_finalizer_dependencies.sql`: `52fd29c2d88df3e972e3edc162291e4bbe3549816df3003b36b6d4ad4b958791`
- `tests/fixtures/eodhd_candidate_capture_scope_v7.sql`: `efbdc038c8ea1a2e88b9f044b480df96a69f8180e2f20eab36e27fe152263071`
