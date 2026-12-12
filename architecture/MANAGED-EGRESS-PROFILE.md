# Managed Egress Profile v1.2 — conditional public-source qualification

Status: OWNER-APPROVED POLICY SCOPE / TARGET NOT YET QUALIFIED.
The alternative evidence route is limited to NBP_FX, BLS_EMP, US_TREASURY and
US_TREASURY_STATIC, with fixed
credential-free public endpoints. All other families retain the strict gate.
This does not admit an application migration, authorize HTTP requests or approve
a production deployment. The exact-main release policy remains unchanged.

## Platform constraint

Supabase documents that managed pg_net grants cannot be customized per project:
https://supabase.com/kb/troubleshooting/revoking-access-to-pg_net-objects-has-no-effect-0bbc16

Do not attempt role escalation or modifications to platform event triggers.
Preserve existing workers. A private schema alone is not proof of isolation.

## Conditional boundary

For the approved public credential-free source families, qualify the existing transport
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

## Scoped evidence route

The owner approved conditional qualification for NBP_FX and BLS_EMP, and on
2026-12-12 approved the narrow US Treasury extension (issue #26).
The existing NBP and BLS exact request sets are unchanged. US_TREASURY permits
exactly one GET request per evidence record, with this canonical URL:

```text
https://home.treasury.gov/resource-center/data-chart-center/interest-rates/pages/xml?data=daily_treasury_yield_curve&field_tdr_date_value_month=YYYYMM
```

The month must be a valid calendar month from January 1990 through the current
UTC month. Reject other datasets, hosts, paths, methods, additional or reordered
parameters, fragments, multiple requests and future months. No credentials,
request body, arbitrary redirects or expanded quota. Redirect and header
controls must be demonstrated by the actual transport, not inferred from the
URL checker. Month-specific source rights, payload shape/size, due occurrence
and retry limits remain separate gates. The checker retains the same profile
identifier for compatibility; old family checks are unchanged.

The owner also approved the separate exact static nominal feed on 2026-12-12
to preserve the existing four approved nominal series and legacy parser.
US_TREASURY_STATIC permits only one credential-free GET:

```text
https://home.treasury.gov/sites/default/files/interest-rates/yield.xml
```

The static family is separate from the monthly family for evidence binding.
No query parameters, fragments, other paths, real-yield XML, TIC or mixed
static/monthly requests. Existing storage contracts, PIT quality and vintage
rules remain unchanged. The monthly family is reserved for separately
qualified backfill; this policy does not grant monthly storage rights.
Actual transport controls and target evidence are still mandatory.

Review headers, query parameters, BLS body fields and exact source approval
separately. Review shared queue/response traffic across all workers: a
credential-free request alone does not establish that other requests in the
queue are safe.
Preserve the strict ACL probe as a diagnostic and mandatory gate for all other
families.

Use the existing catalog and review evidence, then run:

```sh
python3 -m scripts.check_managed_egress_scope \
  --family NBP_FX --target-ref "$PRIVATE_PROJECT_REF" --commit "$REVIEWED_SHA" \
  < "$PRIVATE_EVIDENCE_FILE"
```

The evidence object adds profile `managed_egress_public_v1`, source_group,
target_ref, commit_sha, reviewed_at (offset-aware ISO timestamp), and requests
(a list of exact method/URL objects). The private review must include effective
Data API schemas and any role-level overrides, GraphQL/indirect paths, and
server-side credentials. Evidence expires after 24 hours or any material drift.
The checker rejects cross-family, cross-target, cross-commit, expired and
unexpected endpoint evidence. READY_FOR_SCOPED_REVIEW is a review result, not
an authorization, signed attestation or production gate PASS. The unscoped
legacy evaluator is diagnostic only and cannot qualify a target.

Before enabling pg_net on TEST, confirm effective API exposure and review
credential holders and indirect paths. After installation, verify dependency
and worker regression; the scope checker remains UNVERIFIED until all checks
are satisfied. Do not copy real evidence to GitHub. If the boundary cannot be
established, qualify transport outside the database without adding schedules
or costs or dropping working extensions. Exact-main production approval remains
separate.
