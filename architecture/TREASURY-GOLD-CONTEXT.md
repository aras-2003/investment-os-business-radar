# Treasury curve context — P07 admission proposal

Source-local candidate for DR01. Reuses admitted Silver spreads and H15
comparison; no raw/provider bypass and no Control Plane dependency.
Latest observation only, no silent fallback to an older corroborated date.
For each spread separately retain both leg classifications and H15 observation
IDs. Missing H15 is pending, contradictory/invalid input is a quality gap.
A five UTC-calendar-day context gate reuses the existing 10Y-3M freshness
threshold and applies the same diagnostic horizon to 10Y-2Y. This is not
a change to strict MSS methodology. Stale values remain dated evidence only.

Current stored H15 inputs are not certified historical PIT. No canonical
publication, score, weights, MSS writes (#861), automated signal, scheduler,
new grants, or source rights. No dependency on execution ledger; the consumer
must bind the successful execution separately. Gold does not recalculate spreads.

P07 owns shared registry/CI admission while #131 is active. The adjacent
proposal is not an admitted process or migration. Integration requires P07
review, exact profile/ledger admission and running the synthetic fixture
after the protected H15 rehearsal in disposable PostgreSQL (four configured
H15 series, zero observations), in a transaction rolled back afterward.
Hosted TEST exact Gold SQL on retained capture with actual legacy tables
passed 2/2 spread parity, lineage/replay/ACL; missing H15 contracts correctly
marked quality gap. Additional hosted transaction with temp synthetic H15
tables and a dependency schema remap passed pending, exact, conflict isolation,
timezone replay and stale. All four transient functions absent after rollback.
No production DDL. Actual hosted results retained privately.

Freshness follows the existing strict reader's UTC calendar date; the
threshold boundary is tested at 5 days 23:59 UTC and 6 days 00:00 UTC.
The diagnostic does not replace the strict component.
