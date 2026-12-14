# P01 — exact Bronze v8 scope qualification (SDLC-only)

Status: proposed TEST-only qualification under federated SDLC v3.0.

Extend the existing exact AST and LOC gate for one cumulative successor,
not a generic EODHD permission. Preserve every v7 predicate byte-for-byte
apart from the header. Add only eight listed LSE/WAR EOD routes, UTC-derived
365-day request windows, finite timestamps, JSON media, parser 1.0.0 and
1 MiB body cap. Process identity B.SHARED.CAPTURE.001, version 8.0.0,
exact artifact path, domain LOC budget 115, zero row writes/network.

Existing gates, historical profiles and protected release authority remain
unchanged. No migration or source admission in this SDLC-only PR. The next
separate functional PR must append the exact v8 migration and registry
snapshot with actual disposable PostgreSQL positive/negative scope tests.
Keep the deployed production-baseline variant separate from cumulative TEST;
private entitlement, per-series retention, immutable execution binding and
protected first cutover remain required. No runtime grant, new provider right,
scheduler change, canonical methodology change or activation.

Public fixtures are synthetic. CI must validate the exact gate and mutation
rejections; no local pglast runtime is available in this authoring environment.
Independent review NOT_PERFORMED; self-review before protected merge.
