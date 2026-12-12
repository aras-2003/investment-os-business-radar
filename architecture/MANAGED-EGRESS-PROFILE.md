# Managed PostgreSQL egress boundary — proposed qualification

Status: PROPOSED / NOT ADMITTED. The existing strict ACL probe and release
policy remain unchanged. This alternative cannot authorize any deployment.

## Platform constraint

Supabase documents that managed pg_net grants cannot be customized per project:
https://supabase.com/kb/troubleshooting/revoking-access-to-pg_net-objects-has-no-effect-0bbc16

Do not attempt role escalation or modifications to platform event triggers.
Preserve existing workers. A private schema alone is not proof of isolation.

## Conditional boundary

For public credential-free source requests, qualify the existing transport
under explicitly approved compensating controls instead of assuming that
platform-managed grants can be removed.

1. Obtain effective Data API exposed schemas from the Management API
   GET /v1/projects/{ref}/postgrest (db_schema), or the project Dashboard.
   Keep the evidence private; exclude all transport schemas.
2. Review every login role and credential holder. API client roles must not
   have LOGIN, writable schemas, or a path to administrative roles.
3. Review all reachable RPC/indirect calls, including SECURITY DEFINER, dynamic
   SQL, views/triggers, Edge consumers, and the trusted server-side role.
4. Review request headers, URL parameters, body and responses. Do not send
   reusable secrets through a queue visible to database login roles. Any
   one-time technical ticket requires a separate scope, expiry, atomic claim,
   replay and residual-risk review. Empty queue is not proof of safety.
5. Verify worker access and regression on TEST, and recheck after platform
   updates or changes to API exposure, role grants or transport code.

The read-only catalog probe discovers transport schemas, login roles, client
role paths and schema creation privileges. It does not itself read actual API
configuration or establish the safety of indirect routines. The Python check
combines that catalog result with separately reviewed private evidence. Missing
evidence is UNVERIFIED; known violations are BLOCKED; the strongest result is
READY_FOR_OWNER_REVIEW, never release authorization. Its inputs are evidence
records, not cryptographic proof. Review evidence identity, timestamps and
target/commit binding separately; do not use manually supplied PASS fields as
production release evidence.

## Operational use

Run tests/fixtures/managed_egress_catalog.sql read-only against the reviewed
private target. The output catalog can be combined with evidence.api_config
(source MANAGEMENT_API or DASHBOARD, exposed_schemas list, evidence_ref),
evidence.reviewed_login_roles and evidence.reviews. Each review requires a
status and private evidence reference. Run scripts/check_managed_egress.py
using a private JSON document on stdin with top-level catalog and evidence.
Never store actual target catalog/evidence, tokens or secrets in this public
repository. CI uses synthetic records only.

Only the owner can approve replacing the strict grant-denial requirement with
a scoped managed boundary after verified evidence and risk review. Approval
for NBP would not automatically admit other transport families. If the boundary
cannot be established, qualify transport outside the database without dropping
working extensions or adding schedules/costs without authorization.
