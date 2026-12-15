# Transport and constrained capture evidence gates

## Scope and policy

These gates operate read-only on a private target database. Public CI uses only
synthetic state in an isolated container without networking. Do not commit target
ACL inventory, credentials, source payloads, private records or audit results.
No application migration, network request, grant change or retention change is
authorized by this code.

### Transport

The transport probe checks all four API/session roles, including their reachable
SET ROLE identities, against schema grants, routines, table and column grants
and sequence privileges in the net schema. It also checks routine EXECUTE
grants on the optional synchronous http extension when installed. PostgreSQL
effective privileges include PUBLIC and inherited role grants. The strict
baseline denies all these rights to those roles. Conditional evidence is allowed
only for explicitly enumerated scopes in [Managed Egress Profile](MANAGED-EGRESS-PROFILE.md),
including the owner-approved, three-issuer SEC_COMPANYFACTS_PILOT and separate
SEC_DAILY_INDEX qualification scopes.
The strict probe remains mandatory outside those scopes and diagnostic within them.
The scoped route requires verified private evidence; approval
of the policy alone cannot turn a BLOCKED or UNVERIFIED target into PASS.

The worker minimum check establishes the presence of basic postgres permissions
and expected queue/response/sequence objects. It is not proof of worker operation
or exact platform dependency parity. Missing roles or objects yield UNVERIFIED;
excess grants or missing worker privileges yield BLOCKED. A missing optional
http extension is not a failure of the NBP pg_net scope. A PASS does not prove
REST/GraphQL exposure, absence of indirect SECURITY DEFINER paths, complete
egress restriction or future extension grant drift. Verify effective API schema
configuration, role ownership, platform-managed grants, all worker dependencies,
and natural-run evidence privately before release. Never test a permission by
actually dispatching an external request. Only the object owner or authorized
grantor may change provider-managed ACLs. Recheck after extension upgrades.

### NBP constrained capture

For the currently authorized published numeric USD mid, retain existing attempt
identity, request IDs/roles, timestamps, HTTP status, compatible fingerprints,
numeric value, date, release reference, attribution and dual-source evidence
metadata. Do not store full HTML/API bodies or expand source rights by assumption.
The audit checks complete successful rows, with exact allowed JSON keys, positive
numeric value, valid date, exact source URLs and capture-method identity. A failed
or pending attempt is not a successful capture. An empty successful scope is
UNVERIFIED. Extra keys, missing evidence or invalid metadata block the check.

Hashes and a retained parsed fact do not permit re-parsing historical source
responses; raw parser replay is always NOT_PROVEN by this gate. Recalculation
from qualified retained values is different from raw parser replay. Capture
authorization, parser version provenance, source comparison and receipt linkage
must still be verified separately. No persistent data copying.

## Acceptance

- CI checks known restricted ACL, six grant-drift mutations including column
  grants, PUBLIC and SET ROLE, and missing dependency failure.
- CI checks complete capture, empty scope, fourteen invalid evidence mutations
  and restored baseline; raw parser replay remains NOT_PROVEN.
- Private target probes use the exact reviewed SQL and read-only transaction;
  no public runner connects to target databases. Capture audit reports counts
  only; actual results and platform authorization blockers stay private.
- These checks supplement existing mandatory CI and release gates; they do not
  admit a transport application migration or change the release policy.

Probe files are in tests/fixtures/transport_acl_probe.sql and
tests/fixtures/nbp_capture_evidence_probe.sql. Run them only against the reviewed
scope using an authorized read-only connection; check status and retain the
exact commit, target identity, timestamp and results in private release evidence.
