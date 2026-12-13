# P07 G2 — trusted ETFIQ reservation capture proof

Status: DRAFT TEST candidate, not an admitted runtime or a deployed route.
Owner approval for #144–147 is recorded; this new effect qualification is separate.
Main 8273b85df1bf56aac5010c360743bde58603c40d; source-local P02 #133 pinned 03ab7a2039c201f2a375654932e1a5508e610882.
Independent review NOT_PERFORMED.

The candidate derives the event only from the actual response selected by the
existing locked dispatch reservation and request ID, exact page process/URL,
current authority, validated parser output and computed response digest.
No generic caller-supplied linker; no second event relation, new requests or
raw HTML persistence. Source-local adapter and reservation reused from #133.
Existing capture deduplication remains independent of event identity.

Hosted TEST isolated temp-schema rehearsal on candidate 2fd27c47d1d3459b6e4d9053132d0800dcd67d8e:
existing deployed parser definitions read from PROD catalog and rebound to
temporary dependencies; synthetic four-page responses and occurrence registry,
exact cumulative Bronze v7, execution v1–v4 and terminal guard.
Capture source 98 raw LOC SHA256
00b91a30e8b2e2e53e450dcdd5f7fb6dc2a33ca7e1cf1e8a0a5755e9637275e2.
Fixture SHA256
288493cd26564b85bf701267e383e87f4dbe1ab2acbd42a19e0d6008c56f1140.
Result PASS_P07_TRUSTED_ETFIQ_CAPTURE_NO_GENERIC_LINKER: four captures,
four events, 61 profiles parsed, exact synthetic response hashes, pending,
HTTP error, revoked authority, rollback, replay without retained HTTP response,
wrong hash basis rejected, truncated reservation rejected, private ACL.
All changes rolled back. No live HTTP or actual queue transport, durable
publication, terminal accounting, production or scheduler change.

Initial test assembly exceeded tool call limit; second attempt lacked a
semicolon between catalog-extracted definitions. Corrected assembly and
repeated successfully, no persistent changes. No private parser code copied
into public repo.

Next: exact admission of reservation and prepare/capture dependency closure,
receipt/attempt batch finalizer and page-by-page disposition reconciliation,
true concurrency, fresh TEST and protected CD. No generic event API.
