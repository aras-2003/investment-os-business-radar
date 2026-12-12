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
