# P03 — response identity rehearsal

Status: HOSTED_TEST_SYNTHETIC_PASS, NOT_ADMITTED. This is a rollback-only
fixture, not a deployable migration, transport adapter, or source grant.

Read-only target reconciliation: existing SEC request log uses unique
request_id and primary key (index_date, attempt_no). The current worker uses
a ten-minute threshold for a missing response, not a hard completion deadline
when a response is already observed. Existing request selection and caps are
unchanged. The existing transport response stores decoded text, not HTTP bytes.

The fixture uses explicit reservation and observation timestamps, the exact
official daily-index URL derived from the target date, exact request identity,
bounded response content, HTTP status, timeout and transport error. It returns
only a classification and successful response digest/length, never a body.
Hash basis is DECODED_HTTP_TEXT_UTF8; no original-byte or source-authenticity claim.
A trusted future adapter must bind the actual locked request and response,
source authority, complete decoder output and current qualified issuer scope.
RESPONSE_READY is not a verified index or authorization to store content.

Hosted TEST executed the exact fixture: 12 classification scenarios, 12
identity/scope/time rejection scenarios, UTF8 byte/digest equality, client ACL
denial, no digest on non-ready outcomes, and rollback removed the schema.
The synthetic cases preserve the existing missing-response threshold and
distinguish a late observed response from an expired absent response.
This does not certify actual SEC network access, original bytes, concurrency,
canonical queue persistence or authorized retention. No provider fetch, shared
registry change, persistent TEST change, new scheduler, or PROD write.

Next: source-specific reservation/occurrence and retention qualification,
trusted transaction and concurrency rehearsal, then exact profile/ledger
admission if warranted. No second queue or substitute financial-fact grant.
Independent review NOT_PERFORMED.

## Split and canonicalization

The response-proof candidate is now a separate pure Bronze SQL atom and fixture,
registered TEST_ONLY against a separately reviewed exact profile. Hosted rollback
retest preserved all 24 cases, verified exact JSON equality across session timezone
and DateStyle, changed-content digest inequality and client ACL. The UTC timestamp
is canonical, not dependent on the session's textual timestamptz rendering.
The candidate remains disconnected. Admission CI and merge are pending.

## Composition and admission baseline

#199 merged through protected main at d3bb7e78641f61eb63616a759c0291069d1e930d;
2/2 reviewed SDLC blobs matched. #197 retargeted to main and retains all
90 previous migration entries and 72 previous process contracts.

Hosted TEST readback found decoder and projection already installed from #190,
immutable, invoker, empty search path. Exact candidate response-proof SQL was
installed inside a rollback-only transaction, then the attached
`tests/fixtures/p03_sec_three_atom_composition.sql` executed successfully:
three input rows, two scoped composite issuer/accession identities, amendment
preserved, exact decoded UTF8 hash and byte count, invariant replay across
TimeZone/DateStyle and reversed scope, malformed tail rejected after READY
transport proof, late-date policy rejected by projection. Candidate function
rolled back; both previously installed functions remained present. This
composition fixture is a hosted execution record, not currently invoked by
existing generic CI. No provider data, network requests or durable writes.

Actual settlement, source authority, original-response/retention qualification,
concurrent request binding and runtime integration remain outside this admission.
