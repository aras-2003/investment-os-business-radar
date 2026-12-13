# NBP daily operational cutover — acceptance gates

The disabled NBP daily core is deployed on TEST and PROD. The first operational
cutover is a separate protected release, not a direct SQL production change.

## Scope of source authority

- Personal, noncommercial use only, attribute Narodowy Bank Polski and link
  https://www.nbp.pl; never republish raw responses.
- Official Table A date-specific API and official Table A HTML only.
- Private decoded original bodies (64 KiB JSON, 512 KiB HTML per capture),
  only on successful six-currency parity. No retention of failed bodies
  beyond the platform's existing transient transport handling.
- One pair per Warsaw slot, maximum two pairs/day across the legacy/new
  cutover. No simultaneous TEST and PROD live fetches.
- Use the existing canonical publication calendar and latest matching table;
  do not backdate observed or publication timestamps.
- Existing historical providers remain NEEDS_VALIDATION; add separate
  daily provider only for five siblings and preserve the USD provider identity.
- Official terms: https://static.nbp.pl/dokumenty/regulaminy/regulamin_nbppl.pdf
  paragraphs 1.6–8 and 5.1; API documentation https://api.nbp.pl/en.html.
  These permit personal noncommercial copies and require attribution and
  avoidance of excessive load. Exact owner approval and private managed
  egress review still required.

## Observed prerequisites, 12 December 2026 UTC

- Production disabled core CD 49037131388 PASS; installed target verified.
- Existing USD legacy cron active; shared cron inactive; zero pending work
  and zero due/retry/review-due NBP occurrences. Five sibling indicators
  disabled and no new provider or route configuration. Next registered
  occurrence: 14 December 2026 at 20:00 Europe/Warsaw.
- Treasury route disabled. No other source may be implicitly enabled.
- Both legacy and new paths must share existing advisory lock and request
  allowance. Switch atomically, not by running both schedulers.
- Production runtime_health_v1 still maps NBP exclusively to its legacy
  cron and legacy fetch log. record_report_slot_v1 counts pending legacy
  fetches but not shared execution rows. Both functions are absent on hosted
  TEST. These are affected dependencies: qualify the narrow compatibility
  change using isolated fixtures and exact target definitions; do not copy
  unrelated private runtime bodies into public GitHub. Preserve all other
  source mappings, grants, report schedule and single canonical archive.
- Shared cron replaces the old five-minute NBP job, not an added recurring
  job. Existing cron history has no verified retention job. Measure storage
  growth under the existing capacity guard; no deletions authorized here.

## Acceptance and sequence

1. Qualify managed egress with the separate NBP_FX_DAILY scope and exact
   target/commit evidence; the old NBP_FX URL allowlist remains unchanged.
2. Rehearse source registry/configuration plus switch on TEST in a rollback
   transaction, with no network. Prove report and health compatibility
   (pending-first archive, active shared job, shared success/failure status).
3. Admit a protected activation package on exact main with separate owner
   approval. Guard exact installed core, existing legacy and shared jobs,
   empty pending queues, no active other shared route, no unresolved due
   NBP occurrences and capacity. Register five source rows, enable five
   indicators, append the explicit USD scope marker, create approved private
   route and switch the two existing job flags in one transaction. Do not
   modify existing historical rows or unrelated jobs. Verify first in
   ROLLBACK and then after COMMIT; no manual production workaround.
4. First genuine publication: one bounded HTTP pair, six verified facts,
   six bound receipts, exact two Bronze captures, resolved USD occurrence,
   zero duplicate archive, report visibility and no pending work.
5. On defect, disable new dispatch, drain pending work, and use an approved
   corrective release to restore legacy schedule. Preserve captured data and
   receipts. Never run both active paths. Do not blindly retry after an
   ambiguous outcome.

Status: **ACTIVATION BLOCKED pending monitoring/archival compatibility and
protected activation qualification.** No production mutations by this PR.

## Hosted TEST preparation rehearsal

The rollback-only fixture scripts/templates/nbp_daily_activation_prepare.sql.in
runs against the installed core and actual source/cron/Vault catalogs. It stages
five synthetic daily providers and the USD marker, checks blocked dispatch with
the route disabled, then enables the existing TEST cron and route inside the
transaction and invokes the tick only while no NBP occurrence is due. No network
or new data. The test is not a production switch: TEST has no legacy NBP cron.
The caller must wrap the fixture in BEGIN/ROLLBACK and verify independent
readback. Sequence gaps from rolled-back source candidate IDs are harmless.

## Monitoring compatibility candidate

The pure builder scripts/nbp_activation_monitoring.py changes three exact
anchors in the privately reviewed existing definitions, not the rest of the
legacy code. NBP health selects the shared cron only for the enabled,
approved pair route when the legacy cron is not active; shared direct-pair
execution state and last data date feed existing health fields. The canonical
report's pending count includes shared REQUESTED executions. It retains its
existing archive schedule and logic. Missing or duplicate anchors and replay
are rejected. On 12 December 2026 UTC, read-only inspection of both actual
production definitions confirmed each anchor matched once and reversing the
three substitutions reproduces the exact original bytes. The function bodies
remain private. This proves scope, not runtime parity; the protected activation
release must bind both original and target hashes, preserve function ACL/owner,
verify runtime behavior and perform a rollback rehearsal. Hosted TEST lacks
these two canonical functions and cannot certify their end-to-end behavior.

## Protected daily activation package

On 13 December 2026 UTC, the atomic activation body was rehearsed on hosted
TEST using a transaction-local synthetic legacy cron and simplified monitoring
functions matching the reviewed anchors. The actual core catalog matched the
previous disabled-core TEST fingerprint. The switch, idle tick, monitoring
readback, ACL checks, and preservation checks completed without error. An
independent post-rollback read found 3,024 facts, one enabled legacy indicator,
zero new providers/routes/pending HTTP or shared executions, no fixture jobs or
functions, and the shared cron disabled. This is a synthetic dependency rehearsal,
not execution of the complete private canonical reporting function.

`NBP_DAILY_ACTIVATION` is separate from `NBP_DAILY_CORE` and the old `NBP`
worker cutover. CI retains a deterministic rollback-only rehearsal. The protected
executor binds exact-main CI, the generated forward digest and rehearsal digest,
reviewed current target/core and monitoring hashes, private source/egress evidence,
and same-run owner approval. It rechecks live managed egress and runs the full
production rollback rehearsal before committing the exact forward transaction.
It does not run a real HTTP capture as part of activation. First real ingestion
and canonical report end-to-end acceptance remain separate operational gates.

The NBP admission was reconciled with current main, retaining the new Treasury
bridge, route and shared tick release packages. Production must still match the
reviewed inactive shared scheduler baseline; no simultaneous cutover is permitted.
