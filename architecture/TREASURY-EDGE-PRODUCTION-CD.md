# Treasury protected Edge transport qualification

Refs #98. Reuse the qualified DOL Management API transport with a second
fixed, explicitly allowlisted source profile. Treasury is two pinned public
TypeScript files, with no dependency or import map. Candidate identity is
the SHA256 of a canonical sorted source-name and content-digest manifest.
The actual hosted TEST files have exact byte parity and JWT verification.
No production package admission or new workflow in this qualification PR.

Qualify the exact two-file multipart profile through the actual Management
API on TEST. Owner uses existing separate TEST-scoped credential, with
BR_PRIVATE_READ_TOKEN, BR_TEST_PROJECT_REF and BR_TEST_EDGE_ACCESS_TOKEN
in the local environment. Keep TEST route disabled, scheduler inactive,
no pending claims or concurrent activation during qualification. Temporary
slug is not a registered Control Plane route. Only an unauthenticated
request is sent; no source fetch, claim or data write. Existing worker is
checked before/after. A private record binds the exact target and artifact.
From the reviewed checkout run:

    python3 -m scripts.qualify_treasury_edge_api

Report the JSON result only. Never share credentials. Reconcile a failed
temporary deployment before retry. Production release will separately
require exact-main CI, fresh private evidence, the same source manifest
digest and successful actual Treasury API qualification, protected owner
approval, inactive shared scheduler, no route/bridge or executions.
No secret, route, bridge, scheduler or production changes here.

## Read-only failure diagnostics

After a failed attempt, independently inspect temporary worker presence. Run
`python3 -m scripts.qualify_treasury_edge_api --preflight` before retrying.
This checks local source hashes, private target identity, existing worker
metadata and absence of temporary slug using GET only. Missing environment
variable names and redacted stage/HTTP status are safe to report; never
print tokens, URLs containing credentials, response bodies or raw exceptions.

## Protected transport admission

Actual owner-run Treasury Management API TEST qualification PASS, including
POST 201, JWT/401, cleanup and original worker unchanged. Independently
verified via project inventory and read-only database checks; private evidence
retained. The TREASURY_EDGE package uses the same protected production token
and workflow. Require current exact main, qualified manifest and fresh private
evidence; recheck target identity, absent bridge/route, zero execution rows and
exact inactive scheduler before and after deployment. No activation or secret
writes. Existing worker blocks first deployment; reconcile ambiguous outcomes
rather than retry. No independent review performed by this author.
