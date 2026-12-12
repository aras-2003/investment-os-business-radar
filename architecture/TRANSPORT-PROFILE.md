# bounded_transport_v1 — TEST qualification contract

Status: **synthetic qualification only; application admission remains blocked**.
Owner authorized qualification for TEST, not production release or expansion of
source rights. This separate SDLC change does not add a production process,
migration, credentials, extension, cron, payload storage or external call.

## Contract and boundary

| Dimension | Required rule |
| --- | --- |
| Purpose | Dispatch one previously authorized, paired request attempt |
| Inputs | Explicit as-of, source approval, occurrence, slot, mode and quota |
| Outputs | Typed intent/outcome, distinct request IDs, durable attempt identity |
| Dependencies | Existing decision atom, worker lock, approved transport and log |
| Effects | At most two fixed GET enqueue operations and one attempt log per admitted invocation |
| Transaction | Reserve, enqueue both, bind IDs and log atomically; rollback all on failure |
| Replay | Re-read durable state after an unknown commit; never blindly enqueue again |
| Concurrency | One worker lock per source family; enforce uniqueness at persistence |
| Security | Invoker, explicit search path, API roles denied; no caller-supplied arbitrary URL |
| Budget | Bounded calls, no broad scan, no new scheduler or automatic extra retry |
| Lineage | Source profile/version, slot, occurrence, request IDs, response roles and capture evidence |

For NBP preserve the existing two fixed authorized targets, 15,000 ms timeouts,
Warsaw date, occurrence selection, prior pending/finalization, and approval/smoke/
slot/cap/due order. The existing one-time smoke precedes the daily cap; changing
that behavior is a separate policy decision. A committed request is not a
successful capture. No response bytes or private configuration in public CI.

## Executable qualification

The offline fixture uses logged synthetic tables with no HTTP extension, and
the real, previously qualified dispatch atom. It checks transactional behavior,
not actual pg_net transport equivalence. The runner must fail if any assertion
fails, and all existing eight CI jobs remain mandatory. No change to release
policy, migration ledger or application source allowlist.

| Scenario | Required evidence |
| --- | --- |
| Approval and due | No queued rows for blocked/not-due attempts |
| First dispatch | Exactly two distinct request IDs, bound to the correct roles and slot in one attempt |
| Duplicate slot | No additional rows, including replay after commit |
| Failure of second operation | First queue operation rolled back; no attempt persisted |
| Failure of final log write | Both queue operations rolled back; no orphan request |
| Explicit rollback | No persisted attempt or queue rows |
| Retry | Same slot may succeed after proven rollback |
| Daily cap | Ordinary due requests stop at two; preserve smoke precedence |
| Concurrent calls | Second session sees BUSY while the first holds the lock |
| ACL and RLS | API roles cannot access the mock state |
| Cleanup | Disposable container; no persistent fixtures on staging or prod |

## Admission gate for real adapters

The fixture is not a qualified application runtime profile. The process validator
still rejects every non-pure profile. Before admitting the actual NBP adapter,
require a separate scoped PR with an exact function signature and dependency/
effect allowlist, canonical PL/pgSQL, static nesting and dynamic-SQL checks,
same behavioral tests against the actual candidate, transaction and failure
proof with the approved transport dependency, and TEST environment parity.
No general exception for PL/pgSQL or network calls.

The current TEST database does not have pg_net or the legacy NBP log. Do not
silently create production-shaped dependencies or enable external networking.
pg_net queues on transaction commit and uses transient response storage;
mocked database transactions do not prove external delivery, crash durability,
exactly-once network behavior or replay after response expiry. Assess authorized
retention and capacity separately before connecting the worker.

Production remains blocked under RELEASE-POLICY.md. An actual production
promotion needs the full source-family cutover, rollback and owner approval
for exact protected main SHA and artifact.

## NBP candidate

See [NBP-ADAPTER-CANDIDATE.md](NBP-ADAPTER-CANDIDATE.md) for the next scoped
fixture and acceptance gate. This is not application admission or production approval.

## Evidence gates

See [TRANSPORT-EVIDENCE-GATES.md](TRANSPORT-EVIDENCE-GATES.md) for private
read-only ACL and constrained capture checks. Passing synthetic CI is not
proof of production access isolation or replay; actual target results remain
private, and a BLOCKED or UNVERIFIED target cannot be admitted.
