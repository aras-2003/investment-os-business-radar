# P07 G2 — event-bound audit projection and settlement regression

TEST-only draft. Exact tested head 562deb965baec5b9f0f84cb01f5c6a9436c1d2c9; main 8273b85df1bf56aac5010c360743bde58603c40d.
Reused exact proposed #153 failure-scope validator: explicit finite cutoff,
no internal clock; whole five-scenario regression PASS at 8556fc932ac7743a2481a961b417f080622b9a4b.
Actual deployed parser, queue, slot, global validity and archive identity
definitions read from PROD catalog and rebound to temporary TEST dependencies.
Synthetic transport and occurrences; no live source traffic or persistent writes.

Added 61-line batch audit projection (SHA256
c048deb570787134308da090195175d5e349adb0329915ee0ded58effa54a815).
Fixture SHA256 688fe2b44f50640193924718e5435e78999496558f558030142298d6501d8566.
PASS_P07_EVENT_BOUND_AUDIT_PROJECTION: 5/5, each 61 original dispositions.
Verified 61/61 receipts and bindings; partial 61/61, 38 saved/23 failed;
expired 61/61, 61 failed; mixed 61/61, 60 saved/1 failed; skipped 0
receipts and bindings, 61 dispositions. Successful cases derive actual
source vintage from bound receipt/occurrence, failed/skipped have null
data date. Zero archives; forged disposition ID and preterminal cutoff
rejected, private ACL, rollback. No legacy parsed payload duplication.
The result is internal evidence, not independent source authentication.

Current audit/health consumers still use legacy batch receipt key and
parsed payload. Do not mark the actual monitoring integration complete.
Future route must choose legacy vs event-bound audit based on exact
execution identity, preserve legacy batches, count actual page receipts,
report evidence gaps without silently hiding invalid rows, exclude
already finalized event-bound batches from legacy archive path.
No new scheduler, authority, rights, deployed functions or PROD change.
Independent review NOT_PERFORMED.
