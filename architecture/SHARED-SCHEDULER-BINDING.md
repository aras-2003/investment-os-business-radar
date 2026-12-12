# Shared scheduler managed infrastructure candidate v1

The shared application entrypoint is C.SHARED.TICK.001. This platform
binding is not another data-processing unit or per-source schedule.
`scripts/shared_scheduler_candidate.py` contains exact SQL candidates:
managed pg_cron extension install, one initially disabled binding, and
a short non-network TEST-only scheduler smoke start/stop.

Register only with an admitted tick and postgres owner/database. Check
existing jobs and serialize managed registration through the shared advisory
lock. Do not overwrite named jobs. Managed postgres cannot take an explicit
lock on cron.job; use the supported cron API rather than grant new rights.
Because cron.schedule is an upsert, require exclusive trusted administration
(no concurrent out-of-band cron job mutations) during registration, in
addition to the cooperative lock and exact pre/post identity checks.
No direct cron catalog writes, grant to API roles, new source rights,
route activation, or changes to legacy jobs. The canonical binding is
business-radar-control-plane, every five minutes. Initial state inactive.

TEST qualification: verify target project, extension available and no
existing cron schema, apply EXTENSION only there, inspect installed
version, worker availability, effective ACL and zero jobs. Use actual
registration, verify exact inactive job and no queue changes. Smoke may
temporarily run this same job every ten seconds with the private route
disabled and no pending execution; independently verify a successful
cron run and restore inactive canonical cadence immediately. Stop must
be attempted even if smoke fails; leave route disabled. No polling
by a persistent new job. Do not treat cron success alone as a source
capture or canonical publication.

Production activation remains a separate protected release, after
target security review, immutable approval and runtime parity. Do not
drop pg_cron for rollback: disabling this exact job preserves execution
evidence and all existing schedules. Do not enable a recurring schedule
until shared log retention/capacity is reviewed. At five-minute cadence
there are up to 288 job run log records per day before retention.

References: https://supabase.com/docs/guides/cron/install and
https://supabase.com/docs/guides/cron/quickstart.

## Protected inactive registration candidate

The SHARED_SCHEDULER package binds the exact already qualified registration SQL
with guarded core, Bronze and legacy job catalog fingerprints. It installs no
extension and requires the existing reviewed pg_cron version. The target must
have no route, no worker bridge, no execution rows and no existing shared job.
The protected job rehearses the full transaction with ROLLBACK before committing;
rechecks main between rehearsal and write; independently reads back the inactive
binding and unchanged legacy catalog. A sequence gap after rollback is harmless.
No activation, cleanup job, role grants, source rights or Edge configuration.
Exclusive trusted cron administration is a required private review condition;
existing legacy jobs can continue executing. A material catalog change blocks
registration. Actual target evidence and owner approval remain required.
