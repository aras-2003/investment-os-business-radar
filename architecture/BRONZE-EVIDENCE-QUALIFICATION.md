# Shared Bronze capture — qualification candidate v1

Status: offline qualification only. No application profile, schema deployment,
runtime credentials, source contract or production authorization is added.

## Minimum viable contract

One shared append-only content-addressed capture table in a private schema,
not one table per provider. The first scoped profile is the nominal Treasury
static XML. Only the exact official credential-free endpoint, approved XML
media types, parser version 1.0.0, and a 64 KiB raw response limit are admitted
by the fixture. The approved runtime must verify the source rights separately,
perform one bounded direct HTTPS request with redirects denied, and invoke the
registered parser before persisting a validated capture.

Store exact response bytes, database-generated SHA-256, source identity,
retrieval time, server-recorded time and first parser version. Unique
(source_profile, body_sha256) prevents storing identical content twice.
The trusted writer uses INSERT ON CONFLICT DO NOTHING and a separate readback
by the same key; subsequent attempts retain their individual time and outcome
in the existing orchestration log rather than duplicating raw bytes.
New content creates a new immutable capture. Never turn retrieval time into
publication time. This table is Bronze evidence, not a verified Silver fact.

The isolated role is SELECT/column-scoped INSERT only; no UPDATE or DELETE.
API client roles receive neither schema nor table access. RLS is enabled.
The database-generated capture ID, recorded_at and digest cannot be supplied
through the writer's insert privileges. The fixture role is synthetic and
must not be deployed. A trusted caller and durable dispatch/attempt binding
remain required; the table alone cannot prove that the provider was contacted.

## Budget and retention

Treasury diagnostic response is approximately 15 KB; at one unique capture per
250 business days the uncompressed payload order of magnitude is 3.75 MB/year,
excluding database/index overhead. At the hard 64 KiB cap and 250 unique
captures the payload ceiling is about 16.4 MB/year. These are estimates, not
retained-size measurements or a retention authorization. Reuse existing daily
orchestration; no separate schedule, extra retry or unbounded backfill.
Future sources require source-specific limits, actual storage measurements,
rights and retention decisions. Do not silently delete evidence to fit quota.

## Qualification

The existing isolated PostgreSQL job installs the exact synthetic schema,
then checks digest, first-observed preservation, deduplication, changed body,
transaction rollback, source/URL/media/version/size/time rejection, and role
privileges. No network, credentials, actual payload or production values.
A later separate reviewed admission must establish the actual schema migration,
trusted worker, dispatch/response binding and private target parity. No change
to the existing canonical append profile or eight required CI gates.

Existing provider-specific research, macro and manifest tables have different
bounded contracts. Do not expand or repurpose them for Treasury. The first
production release requires exact-main artifact approval and protected CD.
