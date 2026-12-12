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

## Legacy reconciliation — 2026-12-12

Read-only target inspection found an existing static XML ingestion path. The
approved nominal series contracts use the exact public static URL
https://home.treasury.gov/sites/default/files/interest-rates/yield.xml
and the legacy static XML hierarchy QR_BC_CM / LIST_G_WEEK_OF_MONTH /
G_WEEK_OF_MONTH / LIST_G_NEW_DATE / G_NEW_DATE, with BID_CURVE_DATE and
nested maturity values. The monthly Atom endpoint has a different schema and
is not covered by those exact static contracts. Do not silently substitute the
monthly endpoint or write its values under the legacy static variant.

The static path preserves unknown publication timestamps and UNVERIFIED
quality; these are not eligible PIT facts merely because a response was
retrieved. The existing quality range is -20 to 50 percentage points.
The candidate monthly parser must respect this range and not present an empty
or paginated feed as a complete capture.

Policy PR #27 adds the monthly endpoint to the managed egress review scope,
not a storage contract or runtime authorization. Before using it for canonical
storage, qualify the exact monthly source/series and define its own variant,
then verify parity on overlapping dates without altering historical records.
Alternatively migrate the existing static path only after scoped transport
authorization for that exact endpoint. No source switching, data writes,
network calls from TEST, or scheduler changes are implied by this document.

Actual public XML retrieval was unavailable through the web reader for both
variants; no claim of live schema parity. Private catalog and source evidence
remain outside Git. Existing static writer must be reconciled, not duplicated.

## Static source live diagnostic — 2026-12-12

Supersedes earlier source-unavailable diagnostic. The public static URL returned
HTTP 200 and application/xml through an external read-only source retrieval
tool. Its rawHtml representation matched the legacy QR_BC_CM root and all four
nominal maturity paths. The actual TEST PostgreSQL XMLTABLE extracted nine
distinct daily rows, all four maturity values present in each row, and zero
out-of-range values. A diagnostic transaction invoked the existing writer for
all four approved contracts, verified digest and readback, repeated the same
body with zero new inserts, preserved unknown publication time, and intentionally
rolled back. Post-check confirmed no diagnostic run or added observations.
No source values, payload, private target identity or private evidence are
committed. Sequence counters can advance during a rollback.

The retrieved representation is not independently verified wire bytes. This
proves source compatibility and TEST writer behavior, not managed pg_net egress,
production transport provenance or canonical data admission. Do not retain
diagnostic values as source captures. The source probe was manually bounded to
the exact credential-free official URL. No new scheduler or transport was
installed. Managed egress v1.2 merged in PR #31. Synthetic rollback probe is
tracked in tests/fixtures/treasury_static_target_rollback.sql. CI run
48971074097 passed all eight mandatory jobs after the SQL readability fix.

Remaining: private shared queue and indirect path qualification, real bounded
target request/response evidence, integration with the existing occurrence
lifecycle (capture is not a verified business receipt), and exact-main release
authorization. TEST and PROD must remain distinct.
