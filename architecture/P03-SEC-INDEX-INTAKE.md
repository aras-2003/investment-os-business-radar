# P03 — SEC index intake, candidate scope

Status: IN_PROGRESS, reference-only; no runtime admission or deployment.

## Scope and separation

- Bronze: existing authorized daily-index transport, exact response identity, retrieval
  event and source date. Reuse shared capture and transport contracts; no new scheduler.
- Silver: deterministic issuer/document identity, existing approved CIK scope, form,
  filing date, index date and actual observed time. Keep accession and issuer CIK as
  a composite identity. An accession may relate to more than one issuer.
- Control plane: reuse existing occurrence and document queue, commit the cursor only
  with successful validated settlement. Fail closed on incomplete or conflicting data.
- P04 consumes qualified metadata through a read-only boundary. No Company Facts writes,
  Gold changes, additional provider rights or bulk download of full filings.

## First slice: offline reference

The synthetic reference tests in `tests/test_p03_sec_index_reference.py` define
expected identity, deterministic replay, amendment separation, late filing preservation,
scope and PIT cutoff. They deliberately do not implement transport, persistence,
authoritative issuer mapping, availability timestamps, cursor or trusted lineage.
Filing date is not acceptance time. The earliest verified observed timestamp is
not the same as the provider's acceptance timestamp.

The candidate is not an application process and introduces no migration or runtime
profile. The actual source adapter must be separately admitted under the current
process and migration contract; register exact code and digests before promotion.

## Required gates

1. Read-only reconcile current SEC config, existing metadata, queue, approved source
   scope and retained evidence. Keep private details out of Git.
2. Qualify exact response shape and allowed transport/retention. Reuse retained
   authorized evidence for replay; do not reconstruct original payloads.
3. Prove bidirectional issuer/accession/form/date parity in hosted isolated TEST.
4. Test actual durable replay, amendment, late publication, invalid response, cursor
   rollback and repeated/concurrent execution with exact lineage.
5. Establish source-local admission, scoped protected CD, exact CI and rollback.
   First production cutover requires separate owner approval.

No production write, network fetch, route activation or scheduler change is part of
this reference-only change. Local full-repository checks not yet executed.
