# P02 ETFIQ family/vintage binding regression — TEST only

Candidate base: 0535e7a97ec2b4d38ab67693e80b254a08d2008a.
Test fixture commit: 0b3ad3c7ac691151a429b584c650da840f2c761f.
Fixture: `tests/fixtures/etfiq_family_vintage_binding_parity.sql`.

Actual hosted TEST PostgreSQL, isolated transaction, synthetic minimal
execution/capture/event relations. Five existing functions from exact
candidate base, no semantic edits (schema references mapped to pg_temp).
First invocation failed due to unparenthesized CASE in test assertion;
corrected fixture executed successfully. Result: PASS, 3 captures, 3 events.
Independent separate readback: 0 temporary test tables, 0 temporary ETFIQ
functions, 0 durable ETFIQ captures.

| Scenario | Original targets | Selected | Exact | Invalid schema | Not selected |
| --- | ---: | ---: | ---: | ---: | ---: |
| FULL | 59 | 55 | 55 | 0 | 4 |
| PRICE_ONLY | 59 | 55 | 33 | 22 | 4 |
| FLOW_ONLY | 59 | 55 | 22 | 33 | 4 |

An exact matching date wins over newer and older due dates. If the
entire family is missing, its newest eligible target is selected for
INVALID_SCHEMA, with null observed date and null projection. Both
families, event capture lineage and reversed target order exercised.
Four unselected targets per scenario are not terminal outcomes; trusted
finalizer must reconcile them separately. No fact/receipt write, dispatch,
archive, real provider transport, or actual queue in this regression.
The earlier 61-code writer composition remains a separate proof; full
writer regression against the updated binder remains open.

## Reproduce

In an isolated session, open a transaction and create these synthetic
dependencies (never install on production):

```sql
BEGIN;
CREATE TEMP TABLE br_bronze_capture_v1 (
    capture_id uuid PRIMARY KEY, source_profile text, source_url text,
    retrieved_at timestamptz, recorded_at timestamptz, media_type text,
    parser_version text, body bytea, body_sha256 text
) ON COMMIT DROP;
CREATE TEMP TABLE br_control_execution_v1 (
    execution_id uuid PRIMARY KEY, request_id bigint, transport_kind text,
    state text, requested_at timestamptz, expires_at timestamptz,
    reason text, finished_at timestamptz
) ON COMMIT DROP;
CREATE TEMP TABLE br_bronze_retrieval_event_v1 (
    execution_id uuid PRIMARY KEY, capture_id uuid, control_request_id bigint,
    response_sha256 text, response_hash_basis text,
    retrieved_at timestamptz, recorded_at timestamptz
) ON COMMIT DROP;
```

Load the following exact SQL files, in order, replacing
`investment_os_internal.` with `pg_temp.` in each file and the fixture:
- business-radar/bronze/etfiq/computed_capture_v1.sql
- business-radar/silver/etfiq/project_v1.sql
- business-radar/silver/etfiq/bind_capture_v1.sql
- business-radar/bronze/etfiq/read_computed_v1.sql
- tests/fixtures/etfiq_bind_event_missing_family_candidate.sql
- tests/fixtures/etfiq_family_vintage_binding_parity.sql

Assert 3 synthetic capture and event rows; roll back the transaction.
The fixture is a hosted regression candidate, not an admitted CI migration.
CI 49168159082 queued at initial readback; no CI PASS asserted.
No shared files, rights, scheduler, Gold or PROD changes.
Independent review NOT_PERFORMED.
