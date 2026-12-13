# P01 retained historical replay — admission evidence

Scope: existing MED05 retained HTTP body and MED04 approved raw/adjusted close vintage, never broaden source rights. No live source request or quota reservation. TEST transactions rolled back. No source body or private identifiers in this repository.

## Verified 2026-12-13

- Five retained source windows matched exact authorized instrument, provider symbol, retrieval time, window bounds, and paired receipts (10/10 receipt hashes).
- MED05 reported valid shape, session calendar and source hash for all five. Both receipt readers returned QUALIFIED_VINTAGE at exact paired recorded-at cutoff.
- 1,259 session pairs / 2,518 closing-price values, 100% source-to-projection parity. All rows preserved original HTTP request ID/hash and both vintage hashes/revisions in the isolated TEST projection.
- Temporary unique-key write and replay: zero duplicates, bidirectional exact equality, 1,259 retained rows; no persistent writer tested.
- Tampered payload, wrong normalized digest, shortened calendar and prior-cutoff queries rejected. Rollback clean. Synthetic fixture additionally checks OHLC, volume, calendar, digest and client ACL.
- First independent hosted pilot: 503 session pairs / 1,006 values against scoped verified facts.

## P07 handoff

Proposed additional atomic Silver validation: retained_payload_matches_v1.sql (pure, no relation reads, writes or network calls, max 260 sessions / 1 MiB); fixture tests/fixtures/eodhd_retained_payload_parity.sql. Assign process/migration IDs and reconcile both candidate SQL artifacts to the shared admission registries and profile gates. The validator checks OHLCV integrity only; it does not authorize or publish OHLV. Missing authorization for US and OHLV stays closed.

Integration remains open: trusted caller must bind request ID, exact current gate/candidate approval, instrument UUID/currency, MED05 expected sessions and retained source receipt; shared Bronze capture and canonical Silver persistence need P07 integration and actual TEST dependencies. No scheduler, shared registry, workflow or PROD mutation.
