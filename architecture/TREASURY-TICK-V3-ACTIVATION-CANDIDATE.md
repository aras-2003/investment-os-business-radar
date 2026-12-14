# Treasury caller activation — bounded draft transaction

P05 registers the exact one-call successor already qualified in #155 under
federated SDLC. The separate exact profile PR #161 precedes this functional
TEST-only admission. No production executor or package registration.

The forward transaction checks the original tick, installed v3 and capture
adapter, source approval and enabled Warsaw cadence, event schema fingerprint,
original capture evidence, single existing scheduler, all four scheduler/route
advisory locks and empty execution/HTTP queues. It replaces only the existing
tick function and verifies the exact successor before commit. No dispatch,
network, route mutation, cron change, historical event backfill or report change.
Readback is read-only and allows natural post-activation events.

The existing disposable Treasury core runner exercises the draft renderer after
the inactive v3 installation: reject nonempty queue and wrong event fingerprint,
rollback and original tick readback, commit/readback, replay denial, unchanged
ledger/queue/capture/HTTP/cron counts. The queue is a disposable double. No real
HTTP or live combined route qualification is claimed. The additional corrective
transaction rehearses reversal after commit, checks the exact active caller and
restores the original caller only. A synthetic event sentinel verifies retained
event contents, ledger and counts; it is not evidence of a real retrieval.
Reverse replay and forward reactivation with existing events are rejected.
The draft digest binds both directions and both readbacks. Reversal stops new
v3 events; any subsequent reactivation needs separate qualification.
P05 owns protected CD preparation and actual target rollback; coordinate real
shared conflicts via #96. Separate owner approval and natural receipt verification
are mandatory. No production executor or authorization is added.
