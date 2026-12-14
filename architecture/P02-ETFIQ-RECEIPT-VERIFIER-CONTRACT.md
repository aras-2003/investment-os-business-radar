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
