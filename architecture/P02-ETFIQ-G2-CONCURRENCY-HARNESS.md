# P02 integrated G2 contention harness

TEST-only independent local qualification, no routing or shared edits.
Harness commit 79538b21f24e5f1ef6406c7143a406d7f6b97a98.
Pinned application candidates: P02 6551508e9354c496ecb2f223586f91794ff8a1fc,
P07 #148 f7d629323d69fa69960a9770387851502c5ff968.
The previous standalone writer probe passed on the owner's workstation;
this separate test targets the new integrated page and batch finalizers.

## Reproduce

From the existing repository, update the P02 branch and fetch the P07 ref.
Use the already downloaded PostgreSQL 17 image and Docker Desktop.

```bash
git fetch origin
git switch p02/etfiq-durable-capture
git pull --ff-only
bash tests/fixtures/run_etfiq_g2_concurrency_local.sh
```

Runner prints the pinned candidate SHAs and installed image digest.
No network in the container, no host ports, no project credentials.
Each case has a fresh disposable database, synthetic VOO 200 and SPY 503
responses. Exact P02/P07 functions are loaded via git show, including
reservation, scoped prepare, trusted capture, terminal guard, writer,
receipt binders, batch scope/proof, transport failure and attempt settlement.
Minimal queue/parser/slot/Gold predicate are test doubles, not deployed code.

Six independent actual-overlap cases (require Docker execution):
- page/page, A COMMIT or ROLLBACK;
- batch/batch, A COMMIT or ROLLBACK;
- page/batch, A COMMIT or ROLLBACK (pending batch must not finalize
  after page rollback; retry then completes).

Observe A holding the transaction and B waiting on the advisory lock.
Check exact outcomes and final 3 observations, 4 receipts, one bound
source failure attempt, one capture/event, two terminal executions,
four original target dispositions and zero archives or duplicate keys.
Batch replay must preserve all counts.

## Actual verification

PASS_P02_G2_CONCURRENCY_FIXTURE_SEQUENTIAL on hosted PostgreSQL TEST.
Exact synthetic dependencies, fixtures and pinned candidate functions
rebound to pg_temp; isolated advisory lock namespaces; rollback-only.
SPY failure finalization, page savepoint rollback, pending batch after
rollback, page recovery/replay, batch savepoint rollback, batch recovery
and replay all passed. Result: 3 facts, 4 receipts, 1 attempt, 1 event,
PARTIAL batch; count/identity/digest/zero archive assertions PASS.
Independent cleanup readback: 0 temp tables, 0 temp functions,
0 durable ETFIQ captures. No persistent writes.

Two-session Docker runner NOT_EXECUTED in this environment (no local
Docker/PostgreSQL binaries). Do not count the six actual-overlap cases
as PASS until owner workstation/CI output confirms them.
CI 49179326735 in progress at readback; not admitted.
Actual deployed queue/parser/Gold parity separately proven in the
previous G2 regression using real definitions on synthetic data.
Full production-like transport, admitted runtime and concurrency,
shared receipt trigger exclusion, exact-main CI, protected CD and
natural acceptance remain separate gates. No PROD, scheduler, Gold,
rights, shared registry, workflow or runtime changes.
Independent review NOT_PERFORMED.
