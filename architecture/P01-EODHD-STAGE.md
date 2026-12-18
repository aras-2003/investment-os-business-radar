# EODHD_STAGE — inactive SQL staging candidate

Status: rollback-only rehearsal planner; not registered with production CD.

The stage composes the nine exact TEST_ONLY migrations pinned in
`P01-EODHD-STAGE-SOURCES.json` in ledger dependency order. It verifies five
direct shared prerequisite source identities but never applies them. There
are eight functions, one result table (RLS enabled), and one scoped trigger.
The existing TEST-only public/private claim bridge and claim-plan overlay are
excluded. No source authorization, worker, dispatch, scheduler, provider call,
quota reservation or publication is performed.

Run from the candidate checkout:

```sh
python3 -m scripts.eodhd_stage_release --commit "$(git rev-parse HEAD)"
python3 -m scripts.eodhd_stage_release --commit "$(git rev-parse HEAD)" --sql
```

The latter prints a bounded transaction ending in ROLLBACK, not an executable
release package. Never send this to PROD. The planner verifies source bytes
from the immutable local Git object, not the working tree; the manifest and
each ledger identity must agree. The transaction rejects pre-existing stage
identities, checks core relations, and verifies function security, table RLS
and privileges, trigger, empty result table, and the complete cron catalog
hash. It does not invoke business functions. Existing legacy dispatch is
out of scope and must remain unchanged.

Before protected CD registration: establish exact deployed dependency
fingerprints (including Bronze scope v8, shared execution/retrieval, ETFIQ
guard and legacy EODHD relations/functions); rehearse against a disposable
TEST baseline without the nine identities; assert no objects remain and
no other catalog/data changes after rollback; qualify a pinned corrective
artifact and verify exact-main CI, private evidence and owner authorization.
Relation presence is not dependency parity. Hosted TEST already contains
the P01 objects, so do not drop them to make this rehearsal pass. No
production credential, endpoint or runtime is needed by the planner.

This is intentionally not an activation or a deployable package.
