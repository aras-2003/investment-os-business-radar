# P02 ETFIQ shared capture persistence — integration draft

Scope: non-activating TEST candidate stacked on PR #131 (exact qualified parent
4d81a088f69fc57de7e7fe7c06062145c51f16e2; CI 49147073946 8/8 PASS).
No common registry, schema, runtime, scheduler, privileges or source rights
have been changed. P07 owns serialization and admission. No production writes.

## Exact source scope addition (proposal only)

In the latest cumulative shared capture scope, preserve all existing branches
and append this one predicate, after P07 reconciles other source additions:

```sql
OR (
    source_profile = 'ETFIQ_COMPUTED_PAGE_V1'
    AND source_url IN (
        'https://etfiq.com/markets/sectors/',
        'https://etfiq.com/markets/',
        'https://etfiq.com/funds/rsp/technical/',
        'https://etfiq.com/funds/spy/technical/'
    )
    AND media_type = 'application/vnd.br.etfiq-computed+json'
    AND parser_version = '1.0.0'
    AND octet_length(body) BETWEEN 1 AND 65536
)
```

This is not source authority; the existing 61 free automated computed
profiles and two manual-only UCITS profiles are unchanged. Never store
raw HTML, underlying prices, AUM, shares or dollar flows. Validate
the exact computed envelope using the existing licensed-field allowlist.
The custom media type identifies internal derived JSON, not the HTTP media.
The field body_retained=false refers to the original HTTP body.

## Storage and retrieval event contract

- Shared capture body = canonical PostgreSQL JSONB UTF8 serialization of
  validated envelope **without** response_sha256 and response_hash_basis.
  Existing unique (source_profile, body_sha256) is the dedupe key.
- Validate exact content, URL, media, version and digest after insert or match.
  No update, no replacement of the original retrieval/recorded timestamp.
  An older event arriving after the first capture fails closed; no fabricated
  availability time or historical rewrite.
- The finalizer must persist event identity, request_id, capture_id,
  response_sha256, response_hash_basis, actual retrieved_at,
  actual recorded_at and exact dispatch scope; event must be independently
  bound to the committed request/approved parser, not supplied by an API caller.
  Reuse common event contract with P01; do not introduce a duplicate event table.
- Reader checks capture record availability and explicit event cutoff, digest,
  exact serialized body and allowed envelope. Reconstitutes response digest from
  trusted event metadata; then invoke Silver bind on that envelope. The reader
  cannot establish that caller-supplied response hash or retrieval time are true.
- Store and event linkage must run within the trusted finalizer transaction.
  A result from store alone does not establish a completed retrieval event.
  Canonical Silver and receipts must separately verify exact occurrence,
  currently approved scope, source dates and successful terminal state.

## Exact proposed processes (IDs subject to P07 assignment)

| Process | Source | SHA256 |
| --- | --- | --- |
| B.ETFIQ.STORE.003 | business-radar/bronze/etfiq/store_computed_v1.sql | cd85f24034c25233ddd067260761d325f544a42a370bf37c5af8d26c1e102fbb |
| B.ETFIQ.READ.004 | business-radar/bronze/etfiq/read_computed_v1.sql | b82be32b8721fb180c5902a5336f1b5e3a1c001c4fa87b72c5ee7513befbb507 |

Store: VOLATILE private invoker, explicit retrieval timestamp, clock only
for recording/checks; max one capture insert (or match), one lookup,
zero network calls. Dependency B.ETFIQ.COMPUTED.002 and shared capture
schema admitted to the exact new scope. Output compact capture identity,
body and projection digest plus response hash and event/capture timestamps.
Read: STABLE private invoker, one capture lookup, zero writes/network,
explicit event and as-of; same dependency and source scope. Both revoke
PUBLIC, anon, authenticated and service_role. Do not deploy until the
bounded effect/read profile, shared schema and trusted runtime are qualified.

Fixture tests/fixtures/etfiq_durable_capture_parity.sql:
SHA256 0525c71162758020c6367758fb72a3e31a8f21b921a117882cd7b2102bcc4f2c.
Exact schema v1 plus cumulative v5 and the proposed predicate above, in
pg_temp with ON COMMIT DROP, then install #131 computed_capture and these
two candidates in pg_temp. Actual hosted TEST synthetic fixture PASS:
one capture (544 bytes), two distinct response hashes and event times,
same-content replay, unchanged original retrieval, exact reconstruction,
out-of-order event rejection, invalid hash/raw field, future/invalid
cutoff rejection, rollback and ACL. No actual durable event in this test.

## Actual retained-data rehearsal

Hosted TEST temporary copy of shared Bronze with proposed scope. Six
legacy successful/partial automated computed batches, 18 page groups
in chronological retrieval order; insert then replay every group, read
back the capture using synthetic event digest and real retained retrieval
timestamp, rerun the exact qualified Silver projector.

- 245/245 canonical observations exactly equal to legacy, no missing/extra.
- 18 content rows, 18 synthetic event references, all 18 linked by digest
  and capture identity. Zero duplicate capture keys; every replay inserted 0.
- 93,035 bytes of canonical content bytes, response digest not present
  in any stored body. This is logical payload size, not actual DB size saving.
- Original HTTP responses expired: event response hashes were synthetic.
  Retrieval evidence and event relation in this rehearsal are NOT real
  durable provenance. Capture rows recorded at test time; no historical
  PIT certification. Read-only PROD retrieval, no HTTP calls.
- All rehearsal writes temporary and discarded; no permanent installation.
  No concurrent-session proof, durable event/receipt route or actual source
  capture yet. Independent review NOT_PERFORMED.

The remaining dependency is a reviewed P07 shared event schema/route and
receipt binder. Existing legacy AUTO-ETFIQ receipt trigger requires full
group_payload; cannot remove that check without a separately admitted
trusted path. Do not change Gold or the existing route in this patch.
