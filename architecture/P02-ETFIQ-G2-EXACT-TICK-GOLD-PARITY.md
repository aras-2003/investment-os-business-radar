# P02 G2 — exact existing tick to Gold and audit parity

Hosted isolated TEST PASS_P02_EXACT_TICK_GOLD_PARITY.
P02 input 9f0bfb1fa157af7cb4be60b7c6bd98c2ecec07de, P07 exact 550e9c156880c3815e1fe98552ae23bd4d38531e.
Existing PROD tick read-only catalog SHA256
08348cf868d5cc65cd8eac65fb7e4a6632e85ee0c2965604bc5d40f0b92d7174.
Both P07 literal patch anchors unique, exact unremapped patched SHA256
ae466cdcd94ab411225dd988f7870bde8f5a2249dc24ded4c3d76315742e2115
independently verified by read-only SQL on catalog text.
Remapped isolated test definition digest (before trailing semicolon)
4e17a51505dd57401eec8358f8017075806cb2f8e98e5f907681dd8cf9a30a3c.

| Scenario | Facts | Receipts | Attempts | DR04 | DR05 |
| --- | ---: | ---: | ---: | --- | --- |
| Full | 61 | 61 | 0 | FULL 83.125 | FULL 52.5 |
| Missing FLOW | 39 | 61 | 22 | FULL 83.125 | DATA_GAP |
| Missing PRICE | 28 | 61 | 33 | DATA_GAP | DATA_GAP |

All three used the actual existing patched tick (pending branch) rather
than calling the page/batch finalizer directly. Four reserved pages,
initial empty pending, injected transaction rollback, terminal
settlement, route replay after synthetic HTTP deletion. Every case
61/61 audit bindings, four events, zero global archives. Unchanged
DR04 v0.3 / DR05 v0.2 metrics, scores, lineage, PIT, operational
rotation and audit failure/forgery/cutoff/ACL assertions PASS.
No new defect found. No actual provider requests.

Reproduce the P02 audit-to-Gold isolation harness, append the exact P07
batch route function and the existing PROD tick read from catalog.
Check baseline digest, apply the two exact anchors from
architecture/P07-ETFIQ-TICK-PATCH-DRAFT.json; rebind namespaces only
to pg_temp and isolate advisory lock keys. Add to temp etfiq_fetch_log
archived_at, archive_attempts default 0, archive_error, parsed,
target_date; add results jsonb to empty temp global runs.
Local HTTP, legacy archive and legacy attempt routines fail closed
if called. No actual legacy dispatch or archive execution in this
P02 test. Use exact P07 audit parity, P02 prior Gold and audit-to-Gold
assertions after each new tick fixture. Each fixture derives from
P07 batch route parity with all four synthetic responses present
at completion, and one independently invalid family as appropriate.
Separate savepoints and outer rollback. Actual deployed parser, queue,
slot, global validity, attempt identity and Gold definitions/specs
read-only from PROD; unrelated scoped branches stubbed.
Do not publish full private catalog definitions.

Cleanup independent readback: 0 temp tables, functions, durable ETFIQ
captures. P07 head subsequently advanced to 69542e2; this evidence
is pinned to tested 550e9c1, not automatic successor qualification.
Prior actual contention evidence remains pinned to earlier candidates.
No durable TEST, live transport, scheduler execution, production
audit/health consumer admission or protected deployment.
No shared runtime, registry, workflow, rights, scheduler or PROD change.
Independent review NOT_PERFORMED.
