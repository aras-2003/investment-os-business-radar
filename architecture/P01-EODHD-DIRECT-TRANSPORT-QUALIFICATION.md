# P01 — direct receipt transport, qualification only

The scheduler remains unchanged. This candidate separates the wake signal from
the worker's privileged same-project RPC traffic. A queued wake carries only
the exact execution ID and one-use claim ticket. It has no provider or privileged
database key. The ticket is not assumed secret from the managed request queue;
a replay can at most race to claim an already authorized execution. SQL guards
permit one reservation, and no caller-provided instrument, URL or plan is trusted.
The worker uses only its existing server credential; gateway JWT verification
must remain enabled. The old operation is denied by the candidate.

The original claim, paired series, quota and calendar checks are unchanged.
Original bytes and receipt are submitted directly to an exact service-role-only
RPC. The private direct finalizer retains route, time, content, decode, event and
terminal guards. No queued result is evidence. The worker's outer HTTP response
is status-only; no raw receipt, URL, source key, or body is returned. The private
expiry path may only expire an uncompleted execution, not promote a queue response.
No automatic provider retry is introduced. If direct submission is uncertain,
the scheduler must reconcile execution state, not rerun the provider.

## Actual qualification (2026-12-18)

- Exact installed predecessor and helper are digest-pinned; derived worker
  SHA256 `e4d8e8511b03b60e2bcc03c99490ae00bad0f9c6a9ed8268ddbdbc54d91f6dbf`.
- Deno strict check PASS on the private derivative. Synthetic worker execution:
  9 positive, 14 negative, zero live provider/database requests. Positive tests
  cover all eight prior route identities without expanding production scope;
  caller-supplied credentials are ignored, never forwarded. Direct RPC mock
  validates both original bytes and claim binding, and outer response is checked
  for non-disclosure.
- Hosted TEST PostgreSQL: synthetic dependency closure in five fresh namespaces,
  both rehearsals rolled back. Ten existing receipt variants plus forged queue
  response, wrong ticket, expiry, JWT context, ACL and conflicting replay checks
  PASS. Independent cleanup readback: zero residual namespaces; prior pilot
  execution and capture unchanged, no new quota reservation.
- Direct SQL candidate SHA256
  `bee0a8707eacd98ec7abf5c6431e9b81ab0b13032c8ac5c748a679ecaaa691f5`.
- These are derived candidate generators, not registered migrations. Hosted
  rehearsal uses synthetic dependencies, not persistent application installation.
  No positive live HTTP or new provider call. No Silver publication in this
  qualification, no change to cron, route configuration or PROD.
- Not yet ready for admission: canonical SQL formatting and per-function LOC
  qualification/refactor, exact registry/profile admission, TEST gateway and
  Silver parity, dispatcher/tick integration and protected deployment are pending.
  Independent review NOT_PERFORMED.

Reproduce worker with the exact private predecessor (never publish it):
`node scripts/p01_direct_transport_candidate.mjs PRIVATE_BASE PRIVATE_NEW_OUT`
and `node scripts/p01_qualify_direct_transport.mjs PRIVATE_BASE`.
Generate the synthetic rollback-only SQL with
`python -m scripts.p01_direct_receipt_rehearsal p01d_c9d1b804`.
Never execute the synthetic fixture in PROD or register it as a migration.
