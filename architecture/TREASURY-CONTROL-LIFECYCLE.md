# Treasury independent control lifecycle

Treasury is not an alternative writer for H.15 and never resolves H.15 occurrences.
It is an independent Bronze control capture. The hosted TEST diagnostic has proven
the actual source transport, parser and capture; no automatic worker is active.

The completion candidate binds exactly one fixed-source control attempt per UTC
day to one unique pg_net request ID. Dispatch must reserve that slot and enqueue
the fixed Edge call in one database transaction. A later tick finalizes the
existing request before any new dispatch. It never accepts a caller's response
bytes, URL, timestamps or success claim. Only the exact registered response
is read; its HTTP result, time bounds, SHA-256, byte length and parser are
validated. A response expiry or invalid input produces a terminal failure.
A successful capture and the terminal attempt update share a transaction;
identical content links to the original capture. Terminal replay is read-only.
The transient response expires under existing pg_net retention; no global
response deletion or extra scheduler is introduced.

The disposable fixture qualifies the completion transaction and restricted
ACL using the real registered parser and both shared capture schema versions.
No runtime grant, new source registration, production change or H.15 update.
The fixture is not a deployable profile. Do not copy the synthetic response
table into a real environment.

Remaining activation decision: approve a scoped internal control dispatcher
and finalizer in the existing worker schedule, with an exact one-use durable
Edge claim (not the expired diagnostic token or per-isolate guard). The
dispatcher must prove its approved source contract, attempt reservation,
atomic enqueue, private response/claim boundary and no reusable privileged
credential in the queue. TEST has no existing cron or macro claim RPC; do
not install the entire legacy subsystem or weaken ACL to manufacture parity.
First production cutover must use protected main and package CD.
