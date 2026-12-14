# P03 — Bronze decoder and Silver projection candidate

Status: HOSTED_TEST_SYNTHETIC_PASS / ADMISSION_OPEN. No production authorization.

## Scope

- Bronze byte decoder: explicit index date; bounded 1,000–15,000,000 bytes;
  no network, relation lookup, write or implicit clock. Preserve all decoded rows,
  source order, original accession identity and filing date. Do not assign issuer
  eligibility or acceptance time. The caller must bind the exact captured bytes.
- Silver: explicit qualified CIK snapshot and date, retain all 17 legacy forms,
  canonical compact accession, deterministic ordering, reject conflicting/duplicate
  candidate identity and relevant mismatched filing date. Keep the existing late-date
  review policy; no change to legacy methodology. No read, write or network effects.
- Actual scope is provided by the trusted adapter; an arbitrary scope array does not
  authorize publishing. Existing daily index writer, candidate reader and target-date
  selector remain the reuse boundary; no second queue or cursor.

## Exact candidate bytes

| File | SHA-256 |
| --- | --- |
| `business-radar/bronze/sec/decode_daily_index_v1.sql` | `2381f8147c821e318cf9ddfb82b9fed8f99f30bbc60bc5e8cfb8143c58ed95fd` |
| `business-radar/silver/fundamentals/sec_daily_index_project_v1.sql` | `642a0e5f9fbb730d68da4811b08a9e5c614ec17d7bfb4a0c95bc8bc4176d141c` |
| `tests/fixtures/p03_sec_daily_index_decoder.sql` | `8a5b95b1603b3e3fcddafde989f973ac7dde9fedfcfc69019d18376f978f00d6` |
| `tests/fixtures/p03_sec_daily_index_projection.sql` | `225968576305a35c42e5a7bad699894561f65ece3160442195c49d51b85223e1` |

Digests independently calculated in PostgreSQL from read-back Git bytes.

## Actually executed on hosted TEST

1. Exact decoder and fixture installed inside transaction, positive row and CRLF
   parity, DateStyle, 11 negative inputs including malformed dates and invalid UTF8,
   client-role ACL, rollback clean.
2. Exact projection and fixture, composite CIK/accession identity, deterministic
   replay under reversed input/scope, scope exclusion and empty eligible result,
   DateStyle, 10 negative inputs, client-role ACL, rollback clean.
3. Exact current private legacy parser, daily-index recorder, daily candidate reader
   and target-date selector copied in memory with schema-only rebinding to synthetic
   dependencies. Integrated candidate on 19 synthetic rows: 18 in scope, 17 supported
   forms; exact full legacy JSON parity. Writer RECORDED then ALREADY_RECORDED, one
   check, 17 pending detail candidates, zero before cutoff; expected cursor moves
   only after valid complete recording. Conflicting capture and incomplete settlement
   rejected; incomplete settlement leaves target unchanged. Rollback removed both
   candidate functions and isolated schema. Actual private definitions are not
   included in public Git.

## Limits and next gates

Original HTTP response bytes for SEC are not available in checked shared Bronze,
retained matching pg_net responses or SEC-labelled manifest journal. Prior retained
metadata parity is not raw parser parity. Actual SEC response format and runtime
resource usage need qualification with an authorized response; no fetch in this slice.
The isolated writer retains original clock behavior and synthetic relations;
this is not production queue dependency parity, concurrent execution, trusted
request binding, durable activation or release evidence.

Proposed source-local process IDs (not admitted): B.SEC.DECODE.001 and
S.SEC.PROJECT.001. Register exact process/ledger, profiles and fixtures with
mandatory CI; coordinate shared paths before edits. Trusted finalizer must bind
capture, request, occurrence, actual scope snapshot and event, then record and
verify the existing queue within the transaction. Preserve current security and
retry limits. First activation remains separately approved. Independent review
NOT_PERFORMED. No production writes or scheduler changes.

## Admission baseline and next integration boundary

SDLC profile qualification #192 merged through protected main at
`5fdccdcbd6eca7eece7c43e4a9894af7deddd2f3`; exact-main CI 49364216059
8/8 PASS and all three reviewed blobs matched. Functional candidate #190 now
retargets main; a fresh synchronize event is required because the previous
stack base was outside the architecture CI pull-request branch filters.

Read-only dependency reconciliation found that the current execution transport
shape is not a generic SEC single-response route, the capture scope does not
admit a SEC daily index profile, and dated occurrence registration cannot be
assumed for this event-metadata source. Do not masquerade as an existing
Treasury, BLS, NBP, ETFIQ or EODHD process or infer permission from Company Facts.
Reuse the qualified shared retrieval event model, including its distinction
between original HTTP bytes and decoded HTTP text, rather than inventing raw
bytes. The transport boundary and exact retention scope require independent
qualification under the existing policy before a live request or stored body.

Proposed integration order (no installed route): reconcile the bounded source
occurrence and exact request reservation; bind authenticated response bytes
and permitted URL, status, timestamps and digest; decode and project against
the current qualified issuer set; append authorized capture then retrieval
event; invoke the existing daily-index writer in the same transaction, verify
its persisted counts and candidate identity, and only then settle execution.
Failure must not advance the existing target-date selector; replay must not
create a second check or conflate distinct retrieval attempts. Keep metadata
availability separate from filing acceptance time. No synthetic evidence is a
substitute for a real authorized source response. Preserve existing source
budgets, retention constraints and scheduler; coordinate exact shared schema
deltas with P01/P02/P07 before admission. No new transport authority is claimed.
