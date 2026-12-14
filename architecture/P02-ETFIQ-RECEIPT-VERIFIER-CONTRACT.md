# P02 receipt verifier fail-closed contract

Source predecessor #133 f6d78e3e3d5164e8a750598428f6494e22f6076f. Reproduced actual PostgreSQL acceptance
of duplicate bound target in place of another receipt, NULL bound array,
and NULL event/infinite cutoff despite existing receipt count.
Require finite ordered cutoff, non-null execution, bounded array 1..55
and 256 KiB, unique target code and occurrence identity, valid disposition,
lineage and projection shape before verifying actual receipts.
No change to legitimate writer output, signature, rights or effects.

Hosted rollback PASS_P02_RECEIPT_VERIFIER_CONTRACT: three positive
calls (saved, matched, failed in same set, reordered replay, final readback),
19 rejected calls including malformed input, missing/duplicate scope,
invalid status/lineage, missing projection, future receipt, changed fact,
forged proof and synthetic authorization withdrawal; private ACL PASS.
Exact #163 helper definitions at f1cd1bd54ce42b4420f38d1195a1bb602865bc89 loaded, synthetic minimal
receipt/fact tables and mock global-input predicate. This is a focused
contract test, not actual source authority or integrated writer proof.
Source SHA 5596f1cf7179f8b71bc5e51f1e3d66c4157ae1ddeda8dda783323462f50cbdff
Fixture SHA e526d038045e37e63e49dc7f1f513eb3f98cb9785331ad9c32bd380f73af82ae
Dependencies SHA 647058a37313203d491eb44379ff56ed268bc2655e505318c96ca1affe74a277
First JS generator rejected malformed regex replacement before SQL;
corrected callback and reran exact fixture. No permanent DB changes.
Requalify integrated writer, exact CI and bounded read-only profile
before admission. Independent review NOT_PERFORMED.

## Integrated requalification

Hosted rollback PASS_P02_RECEIPT_VERIFIER_END_TO_END, exact code
fe67d08387a984c6ac94648cae772bd473f79410, main 10a7e8f6901c93c88caf5da4235fca3fbcadd062,
P07 88b1a1aacb5d4cc428c0ace48c446487aaf366a8,
#163 pure helpers 56f0cb125eac41de9608260786220d59acdb4ddc.
The verifier and both helper SHA256s verified before namespace remap.
Six canonical P02 components (including #163 helper variants), six
admitted control read functions from main (scope, transport proof,
failure scope, receipt set, batch audit and monitor evidence), exact P07
remaining candidates and existing tick/worker audit/full health patches
with actual PROD catalog baseline/anchor verification.
Actual parser/queue/slot/validity/attempt/classifiers and Gold specs
from read-only PROD catalog. Synthetic HTTP, temporary dependency
relations and unrelated health mocks; no actual deployed v8 schema,
source traffic, vault or scheduler calls. Prior cutoff suite 6/6:
empty/partial pending, full/FLOW/PRICE/mixed delayed SPY503.
Terminal facts 61/39/28/60, valid bindings 61/61/61/61, Gold, PIT,
audit, health, corrupted proof rejection, rollback and replay PASS.
Mixed DR04 score not asserted. Independent cleanup readback zero
temporary tables/functions and durable ETFIQ captures.
No new contention proof, persistent TEST installation, activation
or PROD changes. Formal bounded verifier admission still open.
