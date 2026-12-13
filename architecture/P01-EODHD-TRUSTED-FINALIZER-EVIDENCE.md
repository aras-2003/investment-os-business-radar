# P01 — trusted EODHD Bronze finalizer candidate

Status: HOSTED_ISOLATED_TEST_PASS / NOT_ADMITTED / NOT_ROUTED
Date: 2026-12-14 CET. Exact tested source commit: 09d8ca11109a0a226d05ec4f5184ccb337cb0b94.
Shared baseline: main 8273b85df1bf56aac5010c360743bde58603c40d.

## Scope and trust boundary

Owner GO: source-local EODHD finalizer can proceed independently of ETFIQ
batch settlement. P07 owns registration, deployment, common routing,
privileged entrypoint/worker trust and production authorization. No new
scheduler, quota counter, source rights, shared schema or live data effects.

- approved_route_v1: proposes eight exact per-listing process IDs (not
  allocated/admitted). Existing ticker aliases EMIM/EIMI and SWDA/IWDA
  retained. Exact source authority, identity, currency, zero-cost gates,
  eligible paired series and a separately approved private retention
  configuration are required. No US, volume-only or unapproved scope.
  Synthetic retention evidence in fixture is NOT actual approval.
- claim_and_reserve_v1: locks shared execution, consumes existing one-use
  claim, calls existing quota reservation for exactly two provider requests,
  and inserts an already-claimed private legacy ticket in the same
  subtransaction. No second quota ledger. P07 must review this use of
  existing ticket semantics, cleanup window, ACL, lock order and lifecycle;
  missing evidence fails closed. Worker must not reserve again.
- finalize_receipt_v1: accepts ONLY execution_id, reads the exact reserved
  net response, verifies process/ticker/symbol/currency/UTC window, source URL,
  deadline, claim and reservation, media/status, base64 size and canonical
  encoding, independently recomputed SHA-256, exact decoded close pair.
  Append one deduplicated capture and one shared retrieval event with
  ORIGINAL_HTTP_BYTES, terminal state atomically. No generic caller-supplied
  event linker in this path. Successful terminal replay reads durable
  evidence without the transient response and does not assert freshness.
- Existing draft generic record_retrieval adapter is historical candidate,
  not a release input for this route. P07 must exclude or explicitly retire
  that alternative on admission. No changes to shared files in this PR.

## Evidence

Actual hosted TEST with unique schema mapping inside BEGIN/ROLLBACK:
exact three deployed legacy SQL definitions (calendar, plan, quota),
registered shared claim and retrieval-event schema, exact P01 decoder;
synthetic vault, execution/capture/ticket tables, pg_net response and prices.
Only IUIT positive transport case; absent GPW approval and US route rejected.
Actual ten execution variants: two success, seven rejected responses,
one quota refusal. Repeated claim and pending response assertions PASS.
Two successes use one body, two events; same content replay after response
deletion does not create data or advance original availability. Rejection:
wrong process, valid-shaped wrong digest, missing pair, revoked retention,
missing ticket, wrong URL and forced event constraint failure on a distinct
body. New capture and SUCCEEDED status both rolled back on that failure;
terminal FAILED/ADAPTER_REJECTED persisted only within fixture. No residual
extra capture/event. Existing quota reservation and duplicate claim,
wrong token, quota exhaustion rollback, ACL and chronology assertions PASS.
Chronology: capture recorded_at <= execution finished_at <= event recorded_at.
All disposable namespaces absent after rollback.

Earlier attempts: corrected fixture CASE syntax and line length; full
same-message Silver prepare failed because statement_timestamp remained
the batch start, earlier than the new event. No timestamp manipulation to
force pass. Separate-statement/transaction Silver composition remains
UNVERIFIED; chronology predicates themselves passed. Initial attempt to
create an unreferenced Git commit unavailable (connector does not expose
base tree); exact draft artifacts committed TEST_PENDING then tested.
No branch outside P01 changed. Independent review NOT_PERFORMED.

## Exact artifact hashes

| File | SHA-256 |
| --- | --- |
| approved_route_v1.sql | 232329ca4b764201059d1f4a4f235d698477323da5f4ca25d17d1818b209ca56 |
| claim_and_reserve_v1.sql | e20db52642c8fd30858359532dd1dd65a132ac31e9674f937fb2e8988f9892b5 |
| finalize_receipt_v1.sql | e4b95b95aa7fd0e4ed35d09beeb9d54fb3f17bce490108dc00c6ef44e67af177 |
| eodhd_trusted_finalizer_dependencies.sql | 39c31e32d94773dcd30e726d38446c54a4760439e512ae0963e638ba824dccac |
| eodhd_trusted_finalizer_parity.sql | 3e2c45675bd54505abfd0f205cc1a58f03cc1397710b00da9f286a8b837637e6 |

## Required P07 decisions and acceptance

Exact process IDs and controlled dispatch to independently authenticated
worker, source URL/retention evidence and cumulative capture scope, actual
restricted claim entrypoint, no double reservation, exact receipt producer
on private response channel, raw body storage/response retention approval,
effect profiles and measured formatted LOC, compatibility with full shared
execution constraints and terminal guard, independent review status.
Verify clock and terminal ordering with shared guard; if required, use one
terminal timestamp for both event and execution in the same transaction.
Separate statement Silver composition; full existing price qualification,
trusted live transport and Deno build, overlapping concurrency, actual
TEST/full CI, exact main and protected CD with separate owner approval.
No actual HTTP, quota reservations, persistent TEST or PROD changes.
