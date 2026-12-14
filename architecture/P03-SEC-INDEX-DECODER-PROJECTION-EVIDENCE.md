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

Proposed source-local process IDs (not admitted): B.SEC.INDEX.DECODE.001 and
S.SEC.INDEX.PROJECT.001. Register exact process/ledger, profiles and fixtures with
mandatory CI; coordinate shared paths before edits. Trusted finalizer must bind
capture, request, occurrence, actual scope snapshot and event, then record and
verify the existing queue within the transaction. Preserve current security and
retry limits. First activation remains separately approved. Independent review
NOT_PERFORMED. No production writes or scheduler changes.
