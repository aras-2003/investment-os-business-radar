# P01 — G3 trusted concurrency runner

Status: IMPLEMENTED_NOT_EXECUTED. No claim of overlapping runtime PASS.

The prior generic-linker runner is superseded. The replacement uses the
exact G3 source-local claim and finalizer with four synthetic IUIT
responses, then Silver in separate transactions. No generic event linker
or direct insert into the capture or event tables. No real provider
requests, production credentials or source authority.

Prerequisite: a fresh local PostgreSQL database named
`br_p01_concurrency_test` on 127.0.0.1, with separately reviewed,
digest-pinned G3 shared v4/v7 baseline, candidate capture scope, shared
event/claim and ETFIQ guard, synthetic vault/net and trusted dependencies,
the nine exact private legacy definitions and trusted Silver dependencies
and source-local functions installed in the same order as the G3 rehearsal.
The old parity fixture must NOT be run before this runner. Private setup
and source data must not be committed to this public repository.
The runner checks empty relations and the synthetic authorization marker;
the operator must verify the exact baseline and function digests.

Run from the repository root:

```sh
PGHOST=127.0.0.1 PGDATABASE=br_p01_concurrency_test bash scripts/p01_eodhd_concurrency.sh
```

Six overlap cases: Bronze same content/different executions, same
execution commit, same execution rollback; Silver same execution commit,
different executions same price pair, same execution rollback. Require
actual `pg_blocking_pids` evidence; serialized calls cannot pass. Final
assertions cover one content, four events and Silver results, two vintage
and projection receipts, exact synthetic facts, eight reserved calls and
chronology. Failed assertions are not swallowed. Dispose the dedicated
database after testing; no cleanup of an existing shared database.

The previous G3 hosted sequential evidence remains valid for its exact
source SHA. Local PostgreSQL and Deno are not available in the current
execution environment; real concurrency and full Deno compilation remain
OPEN. No admission, shared contract, scheduler or production changes.
Independent review NOT_PERFORMED.
