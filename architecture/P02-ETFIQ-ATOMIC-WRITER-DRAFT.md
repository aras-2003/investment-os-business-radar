# P02 ETFIQ atomic Silver writer — TEST candidate

Stacked on #133 / #131. No shared application migration, scheduler, route,
source authorization, Gold methodology or production state was changed.

## Contract

Private writer takes execution identity and the trusted finalizer's exact
dispatch target snapshot, reads the bound retrieval event and existing
Bronze capture, then selects the same exact-vintage occurrence as legacy.
The finalizer still owns proof of the actual request, response, approved
parser, exact process and complete dispatch scope. The writer is not an
authority to use arbitrary caller-provided targets. Before writing, it
locks the provider using the same advisory lock as legacy, locks execution
and affected canonical relations, checks current approved/free/enabled
profile, exact source URL and registered occurrence/date/scope, and
rechecks the due queue for new writes. Expired/terminal new writes fail.
An exact replay may be checked after the occurrence is resolved.

At most 55 bound metrics per page. Set-based insert of absent canonical
facts, then receipts in the same SQL statement/transaction. Existing
value, source, full canonical metadata, availability time and existing
Gold input validity must match; no silent revision or update. New facts
use the event retrieval timestamp, unknown publication remains NULL.
STALE_VINTAGE and PERCENT_NOT_PUBLISHED write failure receipts only,
with expected and observed dates separate. Unobserved dispatched targets
and execution terminal transition remain the responsibility of the
source-specific trusted finalizer, in the same outer transaction.

Receipt prefix AUTO-ETFIQ-PAGE- is proposed, not installed. Notes hold
compact event/capture/request digest and occurrence references, never
group_payload. The writer requires the future source-scoped receipt
trigger to independently bind provenance and verifies its exact output,
status, fact references, timestamp and the unchanged legacy Gold input
predicate. Missing or partial binding aborts the transaction. Existing
legacy trigger will reject this route until P07 admits a distinct scoped
trigger; do not disable or bypass it. Test binder is synthetic only.
The writer does not finalize execution or write durable retrieval events.

## Proposed exact artifacts (not registered or admitted)

| File | SHA256 |
| --- | --- |
| business-radar/silver/etfiq/fact_matches_v1.sql | 45b81d907e756f5cf4e10c5ce97e064b227e1b8f543e25e08da0ff147514e038 |
| business-radar/silver/etfiq/receipt_notes_v1.sql | defe7535fc9442ddeaf588c2fae3db563b226ec49610ef117ad4aafee9a02f74 |
| business-radar/silver/etfiq/verify_receipts_v1.sql | b62dd833c198e1366ef5bb54b6429a5fb6a35712d38f72799fe3b3f0c1a57094 |
| business-radar/silver/etfiq/write_event_v1.sql | 63d5523313c9f95e3d3212f27dd1f0ab7950d948b9a26c9996a87e0080d0d792 |
| tests/fixtures/etfiq_write_event_dependencies.sql | c92838d7fe14c38a06efdd384d2c280b31d12e968ae23bae4f1d5e297b8c3d82 |
| tests/fixtures/etfiq_write_event_parity.sql | 993b0cad668932dd911fbdc074ed5d7808831867616b0a94d49ddf66a17f375c |
| tests/fixtures/etfiq_write_event_failure_parity.sql | bc3e897c7117fba32f45fbe094ac1aa3ba685c8fc56554bca441c88abc5bb5cd |

All four functions are private invokers with revoked API role EXECUTE.
Writer: VOLATILE, no network, up to 55 new observations and 55 receipts,
no canonical update/delete. Verify: STABLE, bounded read-only receipt
and canonical check. Fact comparison and notes: local expression helpers.
P07 to assign process IDs and qualify exact effect/dependency profiles.

## Hosted TEST evidence

Actual PostgreSQL hosted TEST, temporary schema, shared Bronze v1/v5
plus proposed ETFIQ scope, synthetic event/control/queue and receipt
binder fixture. Canonical unique keys, FK and status checks copied
from live catalog. The exact actual deployed legacy
decision_radar_global_input_valid_v1 body was read from PROD and
rebound only to temporary dependencies; Gold was not changed.

Synthetic first write/replay/no-new test: one fact, two receipts, same
first retrieval timestamp; changed value rejected; omitted trigger
binding rejected. Synthetic failure test: revoked profile rejected,
two failed receipts (STALE_VINTAGE and PERCENT_NOT_PUBLISHED), zero
facts, replay zero, API roles revoked. Setup SQL initially lacked a
separator after pg_get_functiondef; fixed. Actual PL/pgSQL provider
variable ambiguity found and fixed; rerun PASS.

Actual retained latest batch: 61 computed metrics from four page groups,
144 historical eligible occurrences, actual approved profile/source URL
and occurrence metadata copied into temporary relations. Synthetic current
transport identities, timestamps and response hashes only. Each page:
inject a receipt failure and verify complete rollback of that page's
facts and receipts, then write, mark fixture queue resolved, exact replay.
Results: 61/61 facts, 61/61 receipts, exact legacy occurrence ID set,
61/61 canonical data and metadata parity excluding legacy capture batch
and method, 61/61 valid by actual Gold input predicate, no missing/extra,
zero duplicate canonical keys, 4/4 rollback, zero replay inserts,
zero receipts with group_payload. Compact notes text 62,757 bytes;
not a physical DB storage measure. No private payload in Git.

Independent readback: zero temporary functions/tables, zero durable
ETFIQ captures/observations, no durable event relation installed.
No actual HTTP response or source request, no concurrent-session proof,
no real admitted trigger/dispatch scope, no permanent TEST or production
write. No full end-to-end or terminal-state certification. Independent
review NOT_PERFORMED.

## Remaining integration

P07 must review and admit shared capture/event scope and request mapping,
then implement source-specific trusted finalizer and receipt binder using
real dispatch and response metadata; prove actual source authorization
and complete per-page due scope, handle unobserved/transport failures
and atomically finalize execution. Coordinate with P01. Admit the writer
and exact artifact dependencies, run full CI and fresh durable TEST,
then protected main-only CD with explicit authorization for first cutover.
