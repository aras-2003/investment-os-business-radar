# P01 — trusted Bronze → Silver composition and private worker receipt

Status: HOSTED_ISOLATED_TEST_PASS / WORKER_CODEC_TEST_PASS / NOT_ADMITTED.
Date: 2026-12-14 CET. Previous finalizer candidate: 70ff43456978483d96ce102db5a5a9badc45d31d.
This checkpoint is source-local only; P07 continues shared integration.

## Separate-transaction composition

Exact finalizer and existing Silver functions at 70ff434, shared registered
claim and retrieval event from main 8273b85df1bf56aac5010c360743bde58603c40d,
nine actual deployed legacy SQL definitions (calendar, distribution check,
project receipt, vintage ingest, plan, capture ingest, vintage reader,
gate trigger and quota reserve) installed into isolated TEST namespaces.
Synthetic IUIT authorization, anchors and transport. No real network.
The existing ten-variant Bronze fixture ran in a committed transaction in
four unique private disposable schemas, then the Silver regression ran in
a separate actual database transaction. No event time was changed.
Both transactions committed only synthetic fixture data in the isolated
schemas; finally all four schemas were dropped and absence confirmed.
No lasting TEST changes and no PROD changes.

- Bronze: 2 successful, 7 rejected, 1 quota refused.
- Silver: 504 facts (252 sessions x raw and adjusted), 2 vintage receipts,
  2 projection receipts, 2 Silver results, 1 content / 2 retrieval events.
- First result VERIFIED_WRITTEN, second VERIFIED_NO_CHANGE; identical
  original retrieval and availability dates preserved. Replays zero writes.
- Earlier-than-event as-of and wrong selected pair rejected; no data
  from failed Bronze attempts was published. Canonical values 11 exactly.
- Actual statement_timestamp after committed event, without clock override.
- First Code Mode call exhausted tool-call budget after the successful
  test and cleanup; exact fixture SHA verified before subsequent commit.

Fixtures: eodhd_trusted_silver_dependencies.sql SHA-256
e5409a2ea4c4ef4d6bd15e82efb57f66923d880024a189a7319e5ea74f218e6e;
eodhd_trusted_silver_parity.sql SHA-256
a3d97060f1dcd07924f63f8a2d6a91730da5d5cc4aafcecf236a455eb2c5a219.
Committed at e4774d4b204e13e414ebf5c41c9f1acc8dbd60b4.

## Worker response contract

Superseded the old synchronous callback that expected a Silver proof
before the worker returned. That would be circular with the pg_net
response-reading finalizer. The new offline patch candidate instead
produces BR_EODHD_CLAIMED_RECEIPT_V1 from the private trusted claim and
existing identity/qualification pipeline. Current public Deno.serve
entrypoints do not pass the claim; no route added. Existing legacy
routes unchanged. This shape check is not authorization. P07 must bind
the claim to the exact admitted private DB entrypoint, authenticated
worker/response channel and process IDs, without double quota reservation.
Raw original decoded HTTP entity bytes in canonical bounded base64
only in that private response; no raw bytes returned on existing routes.
No fallback to old ingestion in the claimed path. SQL finalizer
independently checks digest, response identity, dates, selection and
actual retention authority. Silver runs after Bronze transaction.

Exact baseline deployed worker v20 and bundle digest unchanged; all
replacement anchors unique. Offline candidate applied in memory; no
private worker source committed. 23 synthetic tests of exact JS codec
functions executed in the Code Mode V8 isolate, including seven claim
field failures, date window, wrong currency, bad body size/hash/media
status, missing pair, nonfinite value, relative time, padding, exact
base64 and full 1 MiB bound. Test vector bytes are synthetic; SQL
independent digest/decoder remains authoritative. No full worker Deno
check or HTTP integration run. Existing patch script can apply revised
manifest/helper offline; not re-executed this turn.

- Worker source baseline SHA-256 b30da0cb926a2b5b69004c2215e410126961a3804cba7bc86fdf331b2a24f30a
- Helper SHA-256 9d0382c6f2354a0182401b440d6a7835f80b9ddf15c23c86e59ca2b3902e9369
- Candidate source SHA-256 c0722600aeefadf820850500459b53b272797fccfb2deee023aeb5b67cf3c4ab
- Worker manifest at d357844b128a33c0601328ea0ebbe5055f8d6840

## Remaining gates

P07 exact process IDs, approved raw retention and transport lifecycle,
scope/terminal guard, privileged claim entrypoint, independent review,
admitted effect profiles, real Deno build and trusted fresh transport,
actual overlapping concurrency, full CI and protected CD. No scheduler
change, live provider request, additional quota reservation or PROD
activation. Source-local tests are not integrated runtime admission.
Independent review NOT_PERFORMED.
