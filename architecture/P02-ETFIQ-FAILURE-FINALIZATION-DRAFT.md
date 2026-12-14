# P02 ETFIQ missing response and terminal failure scope — TEST only

Candidate commit 2b54f3e4e48f960a66f8ff0101dfbd906d5cf044.
Fixture commit 4a3bc6756597082ce4a7ccdb8c1a437046bd6696.
Files: tests/fixtures/etfiq_failure_scope_candidate.sql and
tests/fixtures/etfiq_failure_scope_parity.sql.

## Hosted TEST evidence

Actual PostgreSQL TEST transaction using temporary synthetic dependency
relations and the exact existing scoped preparation candidate (schema
references remapped). No HTTP response rows and no HTTP requests.
The existing adapter returned PENDING before the deadline and
RESPONSE_EXPIRED after it. The fixture then supplied a synthetic
terminal FAILED execution, rather than calling a production finalizer.
The source-local candidate produced one disposition for each of four
original page targets:

| Target | Disposition |
| --- | --- |
| Older due date of same code | DEFERRED_OTHER_VINTAGE |
| Newest eligible date | SELECTED_FAILURE / SOURCE_UNAVAILABLE |
| Already resolved | NOT_CURRENTLY_DUE |
| Disabled indicator | AUTHORIZATION_UNAVAILABLE |

Legacy one-occurrence-per-code selection retained. ADAPTER_REJECTED
maps to INVALID_SCHEMA; RESPONSE_INVALID maps to SOURCE_UNAVAILABLE.
Replay with identical snapshot returned the same output. Existing
retrieval event and out-of-scope occurrence rejected, service_role ACL
PASS. Two hosted runs PASS, including final one with real adapter,
4 original targets, 0 response rows. Independent cleanup readback:
0 test temp tables, 0 temp ETFIQ functions, 0 durable ETFIQ captures.

## Integration blocker — actual PROD catalog read-only

The existing source finalization route
`radar_runtime.finalize_bound_source_run_v1` already separates source
attempts from the global report archive. Reuse that contract; do not
create a parallel queue or invoke record_global_run per page.

However, current ETFIQ page receipts use AUTO-ETFIQ-PAGE-<execution>
and worker_receipt_provenance_v2. Existing bound_completed_dispatch_v1,
require_bound_completed_receipt_v1, record_bound_source_failure_attempt_v1,
and finalize_bound_source_run_v1 resolve the original batch run key,
require the v1 provenance envelope and selected original scope, and
validate the qualified_due_failure_v1 receipt shape. The existing
receipt uniqueness is (run_key, indicator_code, source_provider);
attempt foreign key is (receipt_id, run_key). New page receipts therefore
cannot be finalized by the old contract without a qualified binding.
Do not spoof the old contract, create duplicate receipts, relax checks,
or create artificial global snapshots. The actual existing
BOUND_SOURCE_FAILURE attempt kind permits null archive_run_key;
the source finalization marker is receipt_finalized_at. No new archive
model is needed.

## P07 handoff

The failure-scope helper is a source-local preview only, not a trusted
receipt writer. P07 must bind the actual terminal reason, exact request,
dispatch union, original scope and authorization under the same lock /
transaction. For terminal no-response, persist truthful transport failure
evidence without an invented capture or response hash. The current
receipt binder requires a retrieval event, so a separate admitted
failure branch in the common binding is necessary. For success and
failure, reconcile original scope and preserve deferred vintages
without attempts. Adapt the existing bound source failure and finalizer
to exact v2 page-to-batch evidence or choose batch receipt identity
consistently before runtime admission. Do not mix identities.

The helper uses current authorization, not a historical policy snapshot;
it is valid only inside the trusted finalizer at its selected cutoff.
It relies on the existing immutable dispatch scope guard and trusted
scope union validation. No durable failure receipts, attempts,
batch terminal transition, archive, concurrency or actual queue
integration was exercised. Shared finalizer integration and inverse
full writer regression remain OPEN. No rights, Gold, scheduler,
shared files or PROD changes. Independent review NOT_PERFORMED.

## Reproduce

Begin isolated transaction, load etfiq_prepare_response_dependencies.sql,
then synthetic temporary br_control_execution_v1 columns
(execution_id uuid PRIMARY KEY, transport_kind text, process_id text,
state text, reason text, slot_at timestamptz, requested_at timestamptz,
finished_at timestamptz, etfiq_dispatch_key text, etfiq_scope jsonb,
request_id bigint), and br_bronze_retrieval_event_v1 (execution_id uuid
PRIMARY KEY); both ON COMMIT DROP. Load failure scope candidate and
etfiq_prepare_response_scoped_candidate.sql with schema references
investment_os_internal, radar_runtime, public and net mapped to pg_temp.
Load parity fixture in same transaction. Assert four occurrence rows,
zero HTTP rows; roll back. No live parser is called on these branches.
