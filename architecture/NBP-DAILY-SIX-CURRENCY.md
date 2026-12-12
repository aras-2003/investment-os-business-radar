# NBP daily six-currency continuation

Historical production deployment 49018054220 passed. Independent database
readback: 3024 verified distinct date/currency keys, 3017 new facts with both
API and CSV capture lineage, 11 historical captures, five new indicators
disabled. Seven existing USD facts preserved by protected deployment.

## Candidate boundary

One dated Table A response for the expected calendar occurrence; reuse exact
decimal and six-currency validation. Match date, table identity and all six numeric values against the independent
HTML release (convert 100 JPY to 1 JPY). Reuse the current two-request budget:
replace the USD-only API request with one dated Table A API request only after
new scope qualification; do not add a third request. This is a pure offline
candidate, not the runtime adapter. No invented intraday publication times.

## Remaining integration

- Qualify actual HTML/API transport and six-row parity, usage/retention authority and exact
  approved shared Bronze profile (v4 currently admits fixed history URLs only).
- Reuse the common scheduler and finalization contracts; coordinate with merged PR #89 (Treasury-only route today).
  No additional cron; do not change the currently working USD route prematurely.
- Implement bounded transport and atomic six-currency Silver append through
  the common control plane. Compare existing USD without changing its
  provenance; reject conflicts, partial writes and invalid/duplicate currencies.
- Add source approvals and activate five new indicators only in a protected,
  tested release. Separate historical-only, live and PIT/Gold qualification.
- TEST actual source and full lifecycle, replay, rollback, failure audit,
  permission, stale/holiday and calendar cases, USD Gold parity and capacity.
- Main-only protected CD and readback after the first real daily publication.
  No writes to production from this candidate.

The existing history release and scheduler are unchanged.

## Silver transactional candidate

The tracked SQL template and renderer are exercised on a disposable PostgreSQL
database using synthetic captures. The renderer validates both response bodies
and emits their hashes, IDs and timestamps; the SQL rechecks capture identity,
API values, approvals, exact canonical USD and prior fact conflicts. It appends
only the other five currencies and retains both Bronze references. The existing
qualified USD writer must be invoked in the same outer transaction for atomic
six-currency publication; this orchestration is not implemented here.

No new rights, real daily capture admission, live receipt, or Gold/PIT admission.
TEST v4 still rejects the new daily profiles. Runtime activation is prohibited
until the scoped source/retention, Bronze profile and scheduler/receipt gates
are passed. The isolated test is not a real TEST deployment.

## Source terms reviewed 2026-12-12

Official public API documents complete dated tables and HTTPS GET, including
same-day date ranges: https://api.nbp.pl/en.html. NBP website rules §1.6–8
permit noncommercial personal copies with attribution; §5 warns against
excessive automated load:
https://static.nbp.pl/dokumenty/regulaminy/regulamin_nbppl.pdf.
Personal-use source terms are compatible with the proposed bounded paired
request. This is not transport, retention budget, or registry activation proof.
Measure actual HTML bytes and database footprint before durable daily scope;
keep private and never publish raw captures in GitHub.

## Actual TEST rollback rehearsal — 2026-12-12 20:06:43 UTC

Exact daily scope candidate blob baac4050d7bab2fb134ddf10886f012ca21c55cc
and Silver SQL template blob 6882dec8d7de125da170378e3b1f47b810c8d623.
On the existing TEST database, transactionally extended v4, inserted two
synthetic Bronze captures for an unused fixture date, rejected a multi-day
URL, temporarily enabled five indicators and synthetic source approvals,
seeded a synthetic canonical USD row, executed the Silver template twice,
and asserted six rows, five with both capture references, original USD
unchanged, RLS and denied client access. Rolled back the entire transaction.
Readback: 3024 original NBP facts, 11 historical captures, five disabled
indicators, zero temporary source approvals. Ordinary identity sequence
allocations may leave gaps despite rollback; no financial facts or privileges
were committed. No production writes or network calls from TEST.

Separate read-only comparison: all six stored 2026-12-11 values and release
reference 241/A/NBP/2026 matched the official public HTML Table A. This is
value parity, not a byte-level capture of today's HTML transport. The daily
scope candidate is limited to 64 KiB API and 512 KiB HTML; actual payload
size and sustainable retention must be checked before activation. Runtime
routing, real transport and durable incremental DDL/CD remain unadmitted.
