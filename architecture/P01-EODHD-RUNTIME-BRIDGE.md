# P01 disabled runtime claim bridge

After successful protected EODHD_STAGE, the next minimal SQL package replaces
only the pinned claim atom with its already qualified plan-v2 successor and
creates the two exact service-role-only RPCs. The existing private schema and
its permissions are prerequisites; no schema/table/column grants are changed.
No protected admission or production execution is provided by this planner.

The planner binds the installed stage receipt, preservation and cron fingerprints
and exact masked-stage/private-schema pins plus four public source/inverse hashes. It takes bounded locks, rejects
P01 data, route authority, existing bridges and schema/role drift before
writing, preserves the seven unchanged stage functions and all other stage
catalog, preserves the dependency inventory and existing private-schema functions,
checks bridge ownership, search path, security modes and ACLs, and restores the
full original stage fingerprint in the inverse rehearsal. Outputs are rollback-only.

Disposable PostgreSQL CI builds a synthetic private schema in its disposable database and clears synthetic
route fixtures only inside a rollback transaction. It executes the forward and
inverse, a denied nonexistent execution under the service-role SQL context,
wrong-stage and schema-ACL denials; independent catalog/data readback must match.
This SQL role diagnostic does not establish a real authenticated gateway claim.
Receipt-guarded protected commit/readback,
protected admission, separate owner authorization and worker deployment remain
future release steps. No source authorization, API traffic or scheduler changes.
