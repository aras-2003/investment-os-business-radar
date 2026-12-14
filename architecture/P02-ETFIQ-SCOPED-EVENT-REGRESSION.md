# ETFIQ — scoped event and terminal guard regression

Status: TEST candidate only; not an admitted migration or active route.
Exact candidate commit 19fcc7a56e0abb659106a8b4ef13556c9508beac. Main 294936267ecb72525381e5241700adaec35e1c0b CI 49164309130 8/8 PASS.
Independent review NOT_PERFORMED.

## Material review findings and correction

Previous draft permitted a capture from one ETFIQ page to be attached
to another page's execution. It also permitted a successful terminal
transition without a recorded event. New scoped candidates supersede
the earlier guard and linker for future admission; old drafts remain
only historical fixture evidence and must not be installed together.

- Linker checks exact process identity against canonical capture URL.
- Successful ETFIQ terminal replay requires same result_ref capture,
  recording no later than finished_at and finite real-time ordering.
- Guard rejects SUCCEEDED without matching execution/request/capture
  event and valid event/finish ordering; rejects FAILED with an
  existing success event. Failure must rollback the successful event
  transaction before a separately trusted failure transition.
- EODHD branch retains its prior behavior; it is not exercised or
  authorized by this ETFIQ fixture. No raw-data retention admission.

Exact artifacts:
- `tests/fixtures/etfiq_execution_guard_scoped_candidate.sql`: `d757a0634fd5dc2607d81822969f58f77b10c050573f69f32b584b8cf30e83d8`
- `tests/fixtures/shared_retrieval_event_scoped_link_candidate.sql`: `ba0918a0098b199bf5f5db6de6ee20a09e08a62413f9631247894c70168db703`
- `tests/fixtures/etfiq_execution_terminal_event_parity.sql`: `7927c72cf3a760d2ddcd80a3eac37e5d85fc0f7b757a6f5c4cebfc02b8e4e199`

## Actual hosted TEST

First attempt failed parsing a CASE expression inside PL/pgSQL IF.
Corrected parentheses; reran exact v1/v2/v3 execution and v1/v6
capture, candidate v4 schema, admitted event schema and store/pure
function with new scoped guard/linker/fixture in pg_temp.
PASS: 3 old transport shapes, 4 page identities, independent dates,
7 original negatives plus 5 new negatives (cross-page linkage,
unbound success, wrong capture result_ref, early finish, failure
with existing event); prior mutation/conflicting hash and replay
checks remain. Final counts 8 executions, 1 capture, 2 events,
1 distinct event capture. Independent cleanup readback 0 temp
tables/functions, 0 durable ETFIQ, durable event relation absent.

Remaining: actual trusted dispatch/response correspondence and source
authorization, complete scope/aggregate cap and existing quota,
receipt/finalizer transaction, concurrency, admission of effects,
fresh durable TEST and protected CD. A structurally matching event
is not itself proof of a real HTTP response or complete publication.
No source call, scheduler, Gold, rights or PROD change.
