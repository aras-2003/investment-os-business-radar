# Treasury worker claim boundary — proposed security decision

Status: SCOPE APPROVED 2026-12-12 / IMPLEMENTED CANDIDATE / NOT DEPLOYED. The Control Plane is
already installed in TEST. The exact Edge worker source and entrypoint are
versioned platform transport artifacts, not a new data layer or a scheduler.
They use only the fixed project-local claim RPC and fixed credential-free
Treasury GET. No third-party package; no retries, arbitrary URL or logs
containing credentials/payloads. Total worker deadline 18 seconds, claim
deadline 3 seconds, source deadline 15 seconds, XML bound 64 KiB.

## Proposed narrow bridge

Use a dedicated non-exposed schema for the privileged implementation, with
a fixed Treasury process ID and current approved route check. It consumes only
a matching pending execution's unexpired one-time claim through the installed
Control Plane atom. No caller-supplied process, arbitrary SQL, data access,
publication, or source URL. Return one boolean only. Expose a single public
SECURITY INVOKER wrapper `br_worker_claim_treasury_v1(uuid,text)`, revoke
PUBLIC/anon/authenticated and explicitly grant EXECUTE only to service_role.
The private implementation has an empty search_path, exact reviewed privileges
and checks the verified server-side caller; never expose its schema through
the Data API. The dedicated schema USAGE and exact function EXECUTE must be
the only new privileges for service_role. Do not grant the service role
USAGE on investment_os_internal, SELECT/UPDATE on the execution register,
Bronze, Vault or arbitrary internal RPCs. Existing server-only Edge service
credential is used only for the project-local claim request, never queued or
sent to Treasury. Exact ownership and ACL must be reviewed before activation.
This is a deliberate security boundary change, not a workaround for permission
denial. The owner approved this exact limited scope on 2026-12-12. Installation
remains blocked until target boundary qualification. The versioned private
implementation is SECURITY DEFINER, owned by the migration owner; its fixed
body checks the effective role and server JWT role, current source approval,
and delegates one atomic claim. The public wrapper is SECURITY INVOKER.
No broader table or internal schema privileges are added.

## TEST activation blocker

Read-only audit found existing SQL USAGE/SELECT/INSERT/UPDATE and POST
privileges on pg_net schema, queue and response for anon, authenticated,
service_role and authenticator. This is not proof of internet reachability,
but the queue/response integrity boundary is not qualified. Do not enqueue
live claims until effective exposed schemas and indirect access are reviewed.
No shared pg_net privilege changes are authorized by the narrow bridge scope.

## Admission sequence

1. Approve exact bridge scope and review effective exposed schemas, role paths,
   indirect calls, and shared pg_net queue/response integrity against managed
   egress requirements. The one-time token alone is not caller authentication.
2. Version and test bridge and exact ACL; deny wrong role, process, expiry,
   revoked authority, repeated claim; prove no broader privileges.
3. Deploy exact worker to TEST with gateway JWT verification enabled; provision
   a disabled, target-bound private route with verified project public anon JWT.
   Enable only after approved boundary review; perform one real dispatch,
   committed claim and finalization; repeat/replay must not duplicate capture.
4. Disable test route and verify response cleanup and evidence. Only then
   consider shared scheduling and protected package promotion.

No production, runtime grant, live request, private configuration, schedule or
change to H.15 is authorized by this PR. No new secrets or paid infrastructure
are required for the proposed worker; existing server credential must remain
server-only. If the private RPC boundary cannot be proven, stop rather than
grant broader access. First production cutover requires separate exact-main
approval and protected CD.

## Protected disabled installation

TREASURY_BRIDGE admits only the pinned existing SQL artifact. The exact
transaction requires the inactive scheduler, no route or execution rows,
current core/Bronze/legacy fingerprints and no client data or control
function access. Existing service-role internal schema USAGE on PROD is
preserved, not added by this release. Rollback rehearsal, negative claim
under service_role, exact narrow ACL checks and committed readback are
mandatory. Existing bridge or catalog drift fails closed. Fresh actual
Data API exposure evidence is required before promotion; the private
schema and Vault must not be exposed. No new scheduler or route, no
external HTTP calls, no secret writes, no activation. Existing legacy
grants are not changed. Activation remains a separate release.

## Disabled route provisioning

TREASURY_ROUTE creates one Vault configuration, never enables it. Reuse the
existing project-local anon gateway JWT already held in Vault for DOL. The
protected transaction validates role=anon, exact project reference and expiry;
no key bytes or decoded payload are returned or logged. The existing DOL key
and all other Vault records remain unchanged. The copied token is not a
runtime reference to DOL configuration. The route uses the TEST due-hour
placeholder 0 UTC while disabled; activation must explicitly set the intended
production cadence (current Treasury dispatch supports one daily UTC slot).
Require exact protected CI, rollback rehearsal and post-readback, one inactive
scheduler and zero executions, with core/Bronze/legacy fingerprints. Do not
activate until shared tick v3 and coordinated schedule policy are qualified.
