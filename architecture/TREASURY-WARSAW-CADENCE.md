# Treasury Warsaw cadence — qualification, not runtime activation

Refs #98 and #112. Existing shared scheduler stays at its five-minute tick.
Treasury v1 is still daily UTC; this change adds regression evidence only.
It does not replace the dispatcher, admit a package or authorize production
execution. Reuse the already deployed `public.decision_radar_warsaw_slot_v1`
dependency, rather than implement another time-zone conversion.

The target recurring policy is 08:00 and 20:00 Europe/Warsaw with distinct
UTC timestamptz slot identities, including 11/13-hour DST intervals. A
conservative proposed catch-up policy is latest due slot within the current
Warsaw calendar day only (no overnight or multi-day replay). If delayed past
20:00, do not replay the morning occurrence. A terminal failed attempt uses
its slot; finalize a pending execution before any new reservation. Count
all attempts in the current Warsaw date, including old-format smoke rows,
against a two-attempt daily ceiling. An unchanged snapshot or weekend
retrieval is not evidence of fresh source publication.

Preserve prior UTC-midnight ledger identities, timestamps and terminal states.
For cutover compatibility use the actual requested_at to identify the
corresponding Warsaw occurrence of an old-format attempt. Do not rewrite
historical execution identities. The existing unique process/slot constraint
continues to reject duplicate canonical reservations.

The SQL fixture uses a disposable copy of the existing slot dependency and
the real isolated ledger/planner. It exercises the 2026–2027 calendar
boundaries, DST, prior-format reservation, morning/evening identities,
duplicate rejection and pending-first planning. Its transaction rolls back
all synthetic rows and makes no network requests. Actual hosted helper
parity was checked read-only separately; private target evidence is not
included in this public repository.

Remaining: approve precise catch-up policy in the runtime integration,
qualify a versioned Treasury dispatcher under the existing process/migration
contracts, test all effects under isolated and hosted TEST boundaries,
complete separately protected production smoke and immutable approval,
then activate via the shared scheduler. No new cron job, source rights,
credential changes, canonical publication or production writes in this PR.
