# P02 ETFIQ four-page transport-to-Silver composition — TEST

Exact new fixture: tests/fixtures/etfiq_transport_silver_composition.sql
SHA256 c1c71d283fd24b819b3c4315a2a6aa332a4200a787186531a39536c9d0422975.
Fixture commit 2c5dd0014b627c6e36344f9144394da40c66cf26.

Actual hosted PostgreSQL TEST with temporary copies of shared capture v1/v5
plus proposed ETFIQ scope, shared event candidate, synthetic execution and
existing writer dependency fixtures. The exact deployed legacy price/flow
parser and global-input validity definitions were read from PROD catalog,
rebound to temporary dependencies; no methodology changes. Synthetic HTML,
response/request identities, source and occurrence registry, event and receipt
trigger only. All candidate components from #133 composed together in one
isolated test transaction; no actual vendor requests or permanent writes.

| Page | Parsed | Inserted | Replay inserted |
| --- | ---: | ---: | ---: |
| SECTOR (price + flow) | 55 | 55 | 0 |
| VOO | 3 | 3 | 0 |
| RSP / IVV | 2 | 2 | 0 |
| SPY | 1 | 1 | 0 |
| Total | 61 | 61 | 0 |

All 61 independent synthetic expected codes/dates/values validated; all
61 receipts and unchanged actual legacy global input validity checks PASS.
All four response hashes checked against actual synthetic response text.
Distinct flow vs price dates preserved. Corrupt flow coverage retained
33 price rows and FLOW INVALID_SCHEMA; corrupt price median retained
22 flow rows and PRICE INVALID_SCHEMA. These two partial tests cover
preparation only, not failure-receipt or terminal-state publication.
No repeated group_payload. Previous separate retained-data 245/245 parity,
61/61 real writer rehearsal and 4/4 page rollback evidence unchanged.
The first composed tool invocation exceeded call budget before executing
the final SQL; repeated with equivalent inline synthetic control fixture,
actual SQL PASS. Independent cleanup readback: 0 temp functions/tables,
0 durable ETFIQ captures/observations, no durable event relation installed.

CI #131 8/8 PASS is still the separate pure-function admission candidate.
#133 prior CI 49149817218 5/8 PASS; actual SQL-static logs show unadmitted
SQL artifacts/PLpgSQL profile, quality-matrix and summary fail. No bypass.

## Stop source-local expansion

The remaining work is integration, not additional standalone transforms:
P07 owner approval of profile, common scope/event schema, exact execution
and request identity, deadline policy and affected admission profiles;
actual scoped receipt trigger, original-dispatch reconciliation and
terminal finalizer in the trusted outer transaction; fresh durable TEST
with admitted route and real provider response, concurrency/rollback and
full CI, then protected main-only CD. Do not duplicate P01 event storage,
or introduce an alternative scheduler or unapproved source calls. The
fixture is not runtime admission or a production finalizer.
No shared application migration, Gold, rights, scheduler or PROD changes.
Independent review NOT_PERFORMED.
