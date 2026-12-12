# NBP multi-currency and historical backfill v1

Owner scope: USD, EUR, GBP, CHF, JPY and CNY against PLN, at most two years.
Initial range 2024-12-12 to 2026-12-11 inclusive. Keep current USD worker
and existing seven verified canonical observations unchanged until a
separate protected, parity-tested cutover is approved.

## Data flow and budget

- Official API: https://api.nbp.pl/ (Table A bulk dated tables, HTTPS, maximum
  93 days per request). Eight disjoint requests, up to 512 KiB each.
- Independent coverage and value reconciliation: official annual Table A CSV
  archive at https://nbp.pl/statystyka-i-sprawozdawczosc/kursy/archiwum-tabela-a-csv-xls/
  (three calendar-year files). Compare date, currency, table number where
  available, unit conversion and exact decimal value. No weekday filling.
- Bronze: keep exact response bytes, source URI, capture time, SHA256 and
  request identity in approved private capture storage. Shared Bronze schema
  currently does not admit NBP; coordinate a scoped extension rather than
  introducing a source-specific table. No automatic retries or new schedule.
- Silver: select only six currencies; preserve API rates per one unit,
  including JPY, never convert 100-JPY quotations without verifying units.
  Require complete independent publication-date coverage, valid table identity,
  consecutive table numbers within each year and six exact decimal values.
  Fail on missing dates, duplicated currencies or invalid rates.
- Preserve actual retrieval timestamp. Effective date is not an intraday
  publication timestamp. No invented receipts or original vintage assertions.
  Compare existing USD dates exactly; append only missing verified facts,
  stop on conflict. No change to historical Gold archives or scoring.

## Current implementation boundary

Offline request planning and strict deterministic normalization in
scripts/nbp_history_candidate.py, synthetic tests in
tests/test_nbp_history_candidate.py. Expected publication dates are an explicit
input from separately reviewed archive evidence, not proof of completeness
by themselves. Actual CSV parsing/comparison, capture provenance, source
authorization of five additional series, shared Bronze scope, qualified Silver
bulk append and one common live daily adapter remain required. This is not a
production migration or executor, and no provider data is committed publicly.

## Acceptance

1. Actual eight API windows and three annual archive files captured and compared
   privately; count exact publications and six values per date, no unexplained
   gaps or conflicts. Check seven existing USD facts before any append.
2. Actual TEST Bronze and Silver lineage, permissions, rollback, repeat without
   duplicates, storage measurement within existing project cap.
3. Main-only CI/CD scoped release with existing one-click owner approval.
4. Daily continuation through one shared Table A adapter, no additional cron.
   Keep current USD path and Gold consumers stable until verified parity.

## Live public-source qualification

Use the existing DOL diagnostic pattern: a scoped public GitHub Runner job,
read-only token, no database access or secrets. Fetch only the eight fixed API
windows and three official annual CSV files. No redirect, retry, arbitrary URL,
provider payload in logs, artifact upload, source registration or scheduling.
The CSV parser compares independent dates and exact unit-normalized decimal
values. The actual header and transport shape must pass the live probe.
Raw captures are ephemeral in this diagnostic; it does not establish durable
Bronze provenance. Keep any later authoritative capture and evidence private.

Observed 2024 archive structure: 36-column header and 252 dated rows,
plus four nondate rows of width 34 after trimming trailing blank fields.
The parser treats only this distinct bounded nondate shape as metadata outside
the daily block; embedded metadata or malformed dates fail. API/archive exact
publication-date and selected-rate equality is still required. No aggregate
metadata values are treated as daily observations.

## Actual source qualification receipt

Run 49010686925, PR #76 head 2fd1d7b0e8939f48838f2c092deef875404728fe:
3/3 CSV archives and 8/8 API windows returned successfully; 504 daily
publications and 3024 exact selected-currency values matched. The test only
retained sanitized counts, not source bodies. The live diagnostic is now
manual dispatch only to avoid repeat historical requests on unrelated commits.
The parser and live probe are unchanged from the successful run; this final
change corrects the synthetic metadata fixture width and stops automatic
source qualification repeats. No durable Bronze capture or Silver facts yet.

## Shared Bronze scope v4

BR-B-SHARED-04 adds only the eleven exact historical request targets to the
existing relation. Test verifies each URL, media/size/date scope rejection,
prior-profile retention, generated digest, replay and denied client ACL.
This migration does not qualify daily NBP requests or grant write access.

## Protected historical data operation

TEST has 11 retained source captures and 3024 exact historical facts. The
separate NBP_HISTORY protected release reuses the shared Bronze v4 relation
and existing one-click approval, with a fixed manifest digest, immutable
private source revision and exact-main SQL templates. Private Git is read as
data only; reconstruct and reconcile every retained body before SQL. Atomically
append Bronze and Silver, preserve seven existing verified USD observations,
require 3017 new facts and 3024 unique keys. No live receipts or network calls,
no activation of new currency indicators or Gold/PIT. Require exact shared
Bronze catalog, bounded target baseline and capacity, approved evidence and
readback. Abort on drift; never automatically retry an ambiguous outcome.
Rollback is transactional before commit. No automatic deletion after commit.
