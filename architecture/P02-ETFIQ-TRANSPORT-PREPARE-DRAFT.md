# P02 ETFIQ existing-transport preparation — TEST candidate

Stacked on #133 / #131. No production writes, source calls, quota use,
scheduler or shared application migration. No source rights expansion.

## Contract

Private invoker accepts only legacy DUE run key and request ID. It locks
the existing REQUESTED dispatch log, verifies its bounded unique request
list (maximum four exact approved pages), original due IDs and time,
then reads the single pg_net response by exact ID. No caller-supplied
HTML, computed rows, retrieval time, or occurrence selection.

The proposed preparation deadline is fail-closed at ten minutes after
dispatch, even when a late response exists; unlike the legacy tick which
may consume late responses, this must be reviewed as a runtime policy.
The pg_net created timestamp is checked for plausibility (not future
and no more than 60 seconds before dispatch), not treated as actual
retrieval evidence. The first observed response time is clock_timestamp
during preparation. It must be stored exactly once in the same trusted
outer transaction as the event; repeated preparation alone is not
idempotent and is not durable evidence.

Current occurrence and source approval, exact provider, URL, expected
date/reference, enabled indicator, free access, due queue, original
dispatch membership and registration/readiness are checked. The returned
target snapshot contains eligible page occurrences only. Revoked or
resolved targets are not silently published. The finalizer must still
reconcile every originally dispatched occurrence, including ineligible
and unobserved scopes, and record appropriate failure/terminal outcome.
No caller-supplied subset becomes dispatch authority.

Calls the existing live price and flow parsers (independent family dates
and failure handling), checks projected rows with the existing qualified
envelope/normalizer, returns only computed rows, response digest and
compact evidence; never returns/stores original HTML. Empty/invalid
response and missing source families fail closed or report partial
errors. This adapter does not store or finalize any execution; shared
execution identity, request exclusivity across routes, actual scoped
receipt trigger and finalizer remain P07 work.

## Exact artifact evidence

| Artifact | SHA256 |
| --- | --- |
| business-radar/bronze/etfiq/prepare_response_v1.sql | 8ff73519b4d802e8f569b6a5438d7d678971182363fc3f54e6b6121429be45b4 |
| tests/fixtures/etfiq_prepare_response_dependencies.sql | 69bc23a0ba8541613a2c69ff5ad4d4d25adfa8c88628a8305a32a440ac6d2536 |
| tests/fixtures/etfiq_prepare_response_parity.sql | 6ccc82b5076e6cbf4614302241121518c970aa27e57cc07cf78528559792f04a |

Actual live legacy parser definitions read from PROD catalog, no
modification, tested with pg_temp rebinding only; SHA256 of exact
pg_get_functiondef before rebinding:
- parse_etfiq_returns_v1: b68b86ab0f5a7f82d50b43edfacb5d6f3101fb266d8dcce62e7a23171104ba05
- parse_etfiq_flows_v1: c83e9b4bad1a2fabf6524563125e309600397f83a74dd09c59adf6aa0179808e

## Hosted TEST result

Actual hosted PostgreSQL, temporary dependencies with actual relevant
dispatch and queue column names, synthetic SPY HTML/response and synthetic
request identity. Both actual legacy parser definitions installed
temporarily; the SPY price parser was executed and cross-checked.
Pending response, valid computed SPY value/hash/target with no raw HTML,
changed chart/table percentage rejected by actual parser, HTTP 503,
revoked profile, response expiry, service_role ACL all PASS.
Self-review found potential ambiguity with the actual queue's overlapping
indicator_code; explicit join and regression updated. Exact tracked
fixture rerun PASS. Strict response lookup rejects duplicate response
identity; null due IDs rejected by budget guard.
Sector/VOO/RSP parser composition and fresh actual HTTP not yet tested
in this adapter. No durable storage or finalization exercised here.
Independent readback: zero temporary functions/tables, zero durable
ETFIQ capture/observation rows. Independent review NOT_PERFORMED.

## Integration gate

Do not deploy this candidate alone. P07 must approve the deadline/time
policy and verify common execution/request mapping, complete dispatch
reconciliation, bounded runtime profile, actual scoped receipt binding
and atomic capture+event+Silver+terminal finalizer. P01/P02 share the
event contract. #131 remains the qualified TEST-only pure-function
candidate. #133 remains admission-blocked; no bypass.
