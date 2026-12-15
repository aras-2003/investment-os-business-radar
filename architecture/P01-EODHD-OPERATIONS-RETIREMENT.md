# P01 — operational monitoring and legacy retirement plan

2026-12-13. Source-local read-only operational artifacts. No scheduler,
runtime, database schema, rights or source changes. Retirement NOT_AUTHORIZED.

## Operational monitor

Use the existing delivery/operational review cadence; no new trigger or HTTP
request. Execute eodhd_operational_readback.sql in a read-only transaction
against the private database. Set statement_timeout=15s. Its output is a
small status-only JSON object, not price data. It evaluates exactly eight
approved pilot listings, current source gates and MED04 reader, the actual
exchange calendars, existing read-only GPW plan and local quota status.
A missing/revoked gate remains in the denominator. Current qualification
is evaluated at the current clock, not represented as historical entitlement.

| Data state | Action |
| --- | --- |
| CURRENT | No fetch solely because this monitor ran |
| REFRESH_DUE | Identify missing sessions; use authorized existing route only |
| SOURCE_AUTHORITY_HOLD | Review source approval, identity, currency; no publish |
| CALENDAR_HOLD | Review calendar coverage; no invented sessions |
| PAIR_IDENTITY_HOLD | Reconcile duplicate candidate identities; no selection |
| PAIR_QUALITY_HOLD | Review missing/invalid pair; no scoring or forced write |

The transport state is separate from data state. An existing failed/unverified
hold or pending over ten minutes remains HOLD; pending inside that window is
PENDING. Local quota is an aggregate reservation count, not provider-account
quota evidence. GPW plan remains staged. New route acceptance is explicitly
NOT_ASSESSED_BY_LEGACY_MONITOR; this report cannot qualify a P07 release.
After P07 admission, reconcile this monitor to the single approved retrieval/
result event contract, and retain separate readback of new execution identity,
source authority, data freshness, last durable result and backlog. The
existing exact-event acceptance SQL is the candidate per-execution check.

### Actual readback

At 2026-12-13 18:57 UTC, current 6/8, refresh due 2/8, quality hold 0.
Six ETF listings latest session Dec 11; CLD and DIG latest Dec 9 against
Dec 11 target. Legacy log 12 VERIFIED total, latest Dec 12 05:58 UTC,
zero pending/overdue/holds. GPW CANDIDATE_PLAN_READY, dispatch_enabled false,
proposed four conditional calls. Local UTC day 0/20 reserved; provider account
quota unverified. PROD size 122,050,227 bytes. Read-only transaction PASS.

Hosted TEST with synthetic stubs: normal state 6 current/2 due; degraded
state 1 current/2 due/5 held after five individual faults (revoked authority,
missing pair, absent calendar, duplicate pair identity, wrong currency),
and an overdue pending execution. Individual status, denominator exactly 8,
transport hold and cleanup assertions PASS. No persistent TEST changes.
Regression fixture contains two exact markers: assemble each as
CREATE TEMP TABLE p01_monitor_baseline (or p01_monitor_degraded)
ON COMMIT DROP AS followed by the committed monitor SQL. Replace
investment_os_internal/public/radar_runtime schema qualifiers with unique
disposable schemas, create mapped public schema before fixture, enclose in
BEGIN/ROLLBACK and verify namespace absence. Synthetic fixture is not a
production migration or transport test.

## Actual legacy inventory

Read-only eodhd_legacy_retirement_inventory.sql executed on PROD at
2026-12-13 18:59 UTC. Catalog and function text references are conservative
discovery aids, not a complete dependency graph (dynamic SQL, external RPC
callers, workers and permissions require separate verification).

| Object | Bytes | Routine text matches | Disposition |
| --- | ---: | ---: | --- |
| eodhd_bonus_backfill_v1 | 876,544 | 3 | KEEP original archive / MED05 |
| eodhd_vintage_receipts | 65,536 | 6 | KEEP canonical revisions |
| decision_radar_scoped_raw_facts | 14,540,800 | 127 | KEEP shared canonical storage |
| eodhd_capture_transport_tickets_v1 | 32,768 | 2 | KEEP until retired route and evidence retention review |
| eodhd_etf_refresh_log_v1 | 98,304 | 2 | KEEP audit history |

Zero dependent views found by direct pg_depend/pg_rewrite query for these
relations. That does NOT establish safe deletion. Zero outstanding unclaimed
or claimed-live tickets and zero pending or held legacy log entries at
snapshot only; recheck at release. One active legacy price_sources_tick_v1
cron job and one active br_control_tick_v1 job. No job name/command directly
matching EODHD; the existing price_sources_tick_v1 calls both etfiq_tick_v1
and eodhd_etf_refresh_tick_v1. Therefore disabling the parent job now also
stops ETFIQ; coordinate P01/P02 and P07. P01 draft event/result/writer objects
absent on PROD; object-name presence/absence is not release acceptance.

## Retirement gates and sequence (proposal, no action)

| Gate | Required independent evidence | State |
| --- | --- | --- |
| R01 | P07 shared event identity, exclusive route, scope and rights | OPEN |
| R02 | exact protected main CI, TEST compile, lock contention, fresh source-to-result readback | OPEN |
| R03 | approved coordinated cutover; old dispatch disabled for migrated scope only; no in-flight old ticket/request; new route owns next eligible slot | OPEN |
| R04 | seven consecutive calendar days without errors, every naturally due eligible cycle covered, no duplicate request/reservation, parity and no unauthorized publishing; weekend no-due separately classified | OPEN |
| R05 | P01 AND P02 accepted; full dependency review; explicit parent-job retirement authority | OPEN |
| R06 | independent post-cutover readback and owner-approved retention/cleanup plan | OPEN |

R01/R02 do not authorize any production change. At R03, use protected CD
from exact main SHA to make old and new dispatch mutually exclusive, without
adding a second scheduler or overriding source permissions. Use read-only
parallel comparison, never two active fetching routes. Preserve old evidence,
including all 56 original vintage receipts and 14,122 values, even the
46 receipts/11,604 values without exact original response bodies. No synthetic
lineage or session-key deduplication of revisions. Historical raw body archive
remains needed by MED05; canonical storage is reused by design, not legacy
garbage. Do not remove any data or table in this package.

If the new route fails acceptance, hold dispatch, preserve terminal execution
and result evidence, reconcile quota and actual writes, and restore only the
last accepted route through approved corrective main/CD with confirmed
exclusive routing. Do not repeat ambiguous requests or bypass protected CD.
Do not globally disable price_sources_tick until both dependent sources are
accepted and their alternate ownership is verified. Record exact deployment,
route, event and readback evidence, independent reviewer status and rollback
outcome in the existing operational acceptance register.

## Exact artifact hashes

| File | SHA-256 |
| --- | --- |
| eodhd_operational_readback.sql | a8a8a04a0927e08bd99659c248e209070d12d9081368772531ef79360e191242 |
| eodhd_operational_readback_parity.sql | 374b1ea5cade23f6ccaa4965b57156b65ab0faa4d33cde304efadcce1377e928 |
| eodhd_legacy_retirement_inventory.sql | 5715f8657ed4e68d278ebf7f516909e201bba8428db754e164968aa5f9f8e166 |

No new provider request, quota reservation, scheduler adjustment,
production DDL, legacy deletion or durable TEST change. Current package
remains a draft; shared integration/CI, real concurrency and fresh
protected end-to-end acceptance remain open.
