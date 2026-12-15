# P01 — deterministic historical validation regression

2026-12-13. Candidate only, no source rights or production changes.
The existing pure profiles do not qualify the actual EODHD decoder and
table-returning close-pair projection without reviewed support for needed
byte/date/array operations and bounded exceptions. No static gate edit.
Do not treat a functional TEST as profile admission.

Previous close-pair and retained-body validators permitted implicit
date parsing and numeric strings. The close-pair atom now requires
explicit ISO dates, offset-bearing receipt timestamps, finite cutoff,
positive integer receipt metadata and typed JSON numeric prices; session
settings UTC/ISO YMD are fixed internally. Retained-body validation
requires typed numeric OHLCV and absolute ISO dates; malformed input
returns false. Both preserve existing positive bounds and source scope.
Expected calendar remains independently supplied by MED04/MED05.

Hosted TEST:
- Revised synthetic close-pair and retained-body regressions PASS.
  Rejection covers relative dates, invalid dates, infinite cutoff,
  missing timezone offset, numeric strings, invalid JSON and NaN.
  Typed projection invariant under differing session settings.
- Five actual already-retained approved source bodies and exact paired
  reader receipts, 1259 session pairs / 2518 close values. All five body
  hashes and normalized receipt hashes verified by revised validators.
  Bidirectional EXCEPT ALL of typed outputs under UTC/ISO YMD versus
  America/New_York/SQL DMY: zero differences. No new source retrieval.
- Existing full retained reader synthetic regression with revised
  dependencies PASS. All three isolated transactions rolled back,
  namespace absence confirmed. No new durable TEST data.
- First construction failed local line-length validation before SQL;
  corrected literal replacement, verified final exact digests.
- The actual-source test compares the revised validator outputs across
  session settings, not a new independent full historical writer
  acceptance; previous canonical parity evidence remains historical.

Exact SHA-256:
- `business-radar/silver/market-data/eodhd/close_pair_v1.sql`: `2fe0c8c1027b93d1ceb3449195b316f832d26c4faf4e4922e3c33cbc981624aa`
- `business-radar/silver/market-data/eodhd/retained_payload_matches_v1.sql`: `8c4934f93f4452ab7aa107e9aa75c9396288ebc578c9e6543bb752afef97b00c`
- `tests/fixtures/eodhd_close_pair_parity.sql`: `54fcd0b4c2e00a887e885b93cb077521f01a0d140bcf475620e83b71f47f5482`
- `tests/fixtures/eodhd_retained_payload_parity.sql`: `a678fd0a068d4159169aecef1888408c58883be638856c9b89fd2a5f1387c359`

No shared registry, workflow, runtime or scheduler change. Existing
P07 shared linker and effect profiles, actual transport acceptance,
concurrency, Deno build and protected CD remain open. No merge authorized.
