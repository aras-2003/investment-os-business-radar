# P01 — candidate service claim boundary

Draft only; exact target security approval remains OPEN. Reuse existing
br_worker_private schema and service_role USAGE, create only two exact
functions. Private SECURITY DEFINER checks actual role and JWT role;
public SECURITY INVOKER only accepts service_role. The admitted private
claim atom validates the process, route, one-use token, deadline and quota.
No additional access to tables, vault, generic SQL or arbitrary functions.
No new schema grant. Default EXECUTE revoked; only two function grants.
Target schema ownership, existing ACL, JWT context for legacy and modern
service credentials, exact owner authority and rollback must be verified.
Use existing Treasury pattern but do not modify Treasury. Negative fixture
covers direct owner, invalid JWT, wrong token, other process, expiration,
replay and total two quota calls. Actual execution not yet certified.
No target grants or deployment performed. Independent review NOT_PERFORMED.
