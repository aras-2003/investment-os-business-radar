# P01 — G3 trusted concurrency runner

Status: IMPLEMENTED_NOT_EXECUTED. No claim of overlapping runtime PASS.

The prior generic-linker runner is superseded. The replacement uses the
exact G3 source-local claim and finalizer with four synthetic IUIT
responses, then Silver in separate transactions. No generic event linker
or direct insert into the capture or event tables. No real provider
requests, production credentials or source authority.

Prerequisite: a fresh local PostgreSQL database named
`br_p01_concurrency_test` on 127.0.0.1, with separately reviewed,
digest-pinned G3 shared execution v4 and cumulative capture v8 baseline,
shared retrieval event/claim, ETFIQ and EODHD terminal guards, canonical
Bronze decoder, synthetic vault/net and trusted dependencies,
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

## Static verification of the committed runner

Exact runner Git blob `2866f7d6494f1005b58a96e25005609f9621479d` was
copied to the local execution environment and independently matched using
git hash-object. Bash syntax check PASS; remote host rejected; wrong
database rejected. These are three shell-level checks, not SQL execution
or overlapping runtime evidence. Actual PostgreSQL execution OPEN.

## Offline Deno gate — corrected for the observed v20 bundle

Read-only inspection of the deployed worker returned exactly one file,
index.ts, no import map, no deno.json or deno.lock. The previous runner
would have refused this real baseline. Independent in-memory SHA-256
calculation (known-vector self-test PASS) verified the registered baseline,
helper and candidate digests and all seven unique patch anchors.
No static/dynamic imports, require calls or reference directives were found
in the baseline; the candidate adds only the local digest-bound helper.
The helper has no imports. No private source or payload was published.

The revised runner accepts only the exact single-file private v20 bundle.
The existing applicator validates exact source/helper/candidate hashes.
Deno check uses --all, --no-config, --no-lock, --no-npm, --no-remote and
--cached-only; no external dependency resolution, no invented lockfile.
The official Deno check reference confirms these options. A changed
bundle or future dependency graph requires separate qualification.

```sh
BR_EODHD_DENO_VERSION=<reviewed-version> \
bash scripts/p01_check_eodhd_deno.sh /private/worker-bundle
```

Actual Deno execution remains OPEN: no Deno runtime in this environment
and no network installation available. This is not transport proof.
The latest completed CI 49181059650 was 5/8; shared admission remains
with P07. Hosted isolated concurrency setup was blocked before execution
by the tool safety boundary; read-only residual namespace count 0.
No source requests, PROD changes, shared runtime or policy changes.
Independent review NOT_PERFORMED.

## Canonical baseline reconciliation — 2026-12-15

Exact protected main `3c5a5ea67690a7ba8eba9665bb7ffc028adefcb3`, CI
`49420195423` 8/8 PASS, contains all three EODHD prerequisite migrations:
`BR-B-SHARED-08`, `BR-C-EODHD-GUARD-01`, `BR-B-EODHD-DECODE-01`.
Follow the append-only dependency ledger in order and use the exact SQL bytes
pinned by the G3 admission manifest. Capture v7 remains a prerequisite of v8,
not the final constraint. The old candidate capture-scope fixture is historical
only and must not be executed as an additional migration. Its SQL predicate
matches canonical v8 when comments are excluded.

Install shared execution and retrieval schemas and their prerequisites before
the registered terminal guards; install the canonical Bronze decoder before
both Bronze finalization and Silver preparation. Use separately reviewed
private legacy definitions and synthetic dependencies. Do not copy production
data, use credentials or substitute stubs for private algorithm parity.

The P01 draft was reconciled with current main without modifying any main file:
745 existing blobs/modes preserved, 70 source-local files added, two overlaps
identical. This is repository and baseline evidence, not execution evidence.
The changed G3 finalizer, Silver preparation, cross-window replay and six
actual overlap cases still require execution against the exact revised baseline.
No live source requests, PROD changes or activation.
