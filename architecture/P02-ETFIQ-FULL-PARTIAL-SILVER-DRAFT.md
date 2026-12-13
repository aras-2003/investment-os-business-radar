# P02/P07 — full and partial Silver composition
Status: TEST candidate only; not admitted or deployed.
Independent review NOT_PERFORMED.

## Hosted TEST results
Full exact-vintage composition at 408d854a772d870883caf6c608a3e6722ef2dbb8:
61 observations, 61 receipts, 61 RESOLVED in actual queue logic,
4 SUCCEEDED page executions, 4 captures and 4 retrieval events.
Counts by page: sector 55, VOO 3, RSP/IVV 2, SPY 1. Independent
expected dates/values and deployed Gold input predicate matched all 61.
Replay after removing simulated HTTP responses returned same envelopes
and inserted zero facts. Injected fault after Bronze and Silver write
rolled back capture/event/fact/receipt for SPY before successful retry.

Partial composition at 07ac19a4509b15df862f71cde8f0511431e842a7: candidate missing-family binder
derives absent family from validated sector computed envelope (33 PRICE
or 22 FLOW), not from caller error labels; selects latest eligible
target for absent code. Synthetic FLOW failure and older requested SPY
vintage: 38 verified observations, 61 receipts, 38 RESOLVED,
22 FAILED/INVALID_SCHEMA and 1 FAILED/STALE_VINTAGE; no facts for failed
targets, four transport executions SUCCEEDED, replay zero new facts,
injected rollback PASS. SUCCEEDED here means page transport processed,
not all metrics succeeded. Failure attempts and retry scheduling not yet
archived. Opposite missing PRICE family not exercised in this composition.

Both tests ran on hosted TEST using temporary clones of actual execution
and capture relations plus candidate v4/v6 and event schema, actual
deployed parser, queue and Gold predicate definitions rebound to
isolated synthetic data; actual candidate receipt binder, no live
legacy routing change. Synthetic response, not real HTTP. No Gold
methodology change or new provider requests.

## Exact artifact hashes
- `tests/fixtures/etfiq_reserved_silver_full_parity.sql`: `041f22d310ddbcec3217364ffec215c81ce66950b2d2d48fb4a7d114c188accb`
- `tests/fixtures/etfiq_bind_event_missing_family_candidate.sql`: `ee9e2344bafe0ad8162c652b059ec8feba18f6a656c0e643d304885038d709c6`
- `tests/fixtures/etfiq_reserved_silver_partial_parity.sql`: `370bdb0cb0ac4264b4eafb666a34720ac89d1c1f86514623ea13a79405edd437`

Independent cleanup: 0 temporary tables, 0
temporary functions, 0 durable ETFIQ captures,
durable event relation present=false.

## Open gates
Full success was tested against original bind_event; partial candidate
must also receive exact full-regression CI. Multiple vintages per code,
revoked/resolved/non-selected original targets, fully missing response,
actual attempt/archive and batch finalizer, exact route change with P07,
runtime budgets and true concurrency remain open. No durable deployment,
no DR04/05 full output qualification on integrated revision,
no new source rights, scheduler or production changes.
