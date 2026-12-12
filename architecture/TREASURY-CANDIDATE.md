# US Treasury Bronze — source admission candidate v0.1

Status: CANDIDATE / OFFLINE ONLY. No new transport authority, runtime process,
migration ledger entry, schedule, production access or deployment.

## Scope and source contract

Official specification:
https://home.treasury.gov/treasury-daily-interest-rate-xml-feed

Nominal Daily Treasury Par Yield Curve Rates only. Source documentation defines
a GET endpoint returning XML, with a year or month filter; all-history requests
are paginated. Prefer one bounded month request per ordinary due occurrence and
a separately approved bounded year/month backfill. Do not fetch all history on
each run. First target maturities: 3 months, 2 years, 10 years, 30 years.
Yield units are percentage points, not decimal fractions.

Public request shape:
GET https://home.treasury.gov/resource-center/data-chart-center/interest-rates/pages/xml?data=daily_treasury_yield_curve&field_tdr_date_value_month=YYYYMM

The documentation was inspected; actual XML response and field mapping have not
been verified in the target environment. Confirm source rights per series in
the private registry, schema/namespace, missing/null semantics, date and
publication semantics, and response size before admitting an adapter.
No live response or private configuration in this public repository.

## Thin vertical slice

1. B.TREASURY.REQUEST (proposed): explicit month -> fixed request intent; pure,
   no network, credentials, or caller-supplied host. Offline fixture tests only.
2. B.TREASURY.CAPTURE (proposed): reuse the shared authorized transport, queue,
   durable capture and receipt contracts after exact source admission. Separate
   observed HTTP success from successful validated capture. No second scheduler.
3. S.TREASURY.FACTS (proposed): parse typed daily observations; preserve source
   capture ID, observation date, availability/capture timestamp, parser version,
   maturity and percentage unit. Missing values are explicit; reject malformed
   or contradictory duplicate keys. Exact replay is idempotent, corrections
   preserve vintage. Never infer publication time from the observation date.
4. Silver derived spreads: 10Y minus 3M, 10Y minus 2Y, same observation date and
   eligible vintage; missing leg -> unknown. Gold reads qualified outputs only.

Process IDs above are proposals, not additions to the canonical registry.
Reconcile existing implementations and private metric IDs before admission.

## Acceptance and rollout

| Gate | Required evidence | Status |
| --- | --- | --- |
| Source contract | Official month filter and nominal dataset | DOCUMENTED |
| Offline request candidate | Synthetic month scope, fixed host/path, reject future | NOT_RUN |
| Source rights and transport | Private series approval, exact host/path/method, timeout/size, no redirects outside boundary | UNVERIFIED |
| Parser | Actual schema verified privately, synthetic valid/null/malformed/duplicate cases | NOT_RUN |
| Shared lifecycle | Queue and writer reuse, retry/rollback/idempotency and no overlap with NBP/BLS | BLOCKED_DEPENDENCY |
| TEST | Bounded live capture, receipt, canonical readback, freshness and PIT | NOT_RUN |
| Main | Scoped PR, CI, self-review of exact SHA, immutable evidence | NOT_RUN |
| PROD | Exact main SHA, private parity/rollback, owner approval and executable release gates | BLOCKED |

Keep provider-specific code under business-radar/bronze once admitted, with
registered migrations and tests; no edits to historical migrations. Keep
transport policy/allowlist admission in a separate reviewed SDLC PR. Retain
only authorized incremental observations/evidence within the existing storage
budget; measure before setting limits. Reuse shared scheduler/queue/writer;
coordinate with NBP and BLS rather than fork them.

Skills Factory discovery performed: no matching software/data-ingestion
implementation workflow in the exposed catalog; repository AGENTS.md and
release policy govern this candidate. No independent review or runtime test
is claimed.
