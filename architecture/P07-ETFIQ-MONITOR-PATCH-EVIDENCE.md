# P07 G2 — existing receipt audit and health projection rehearsal

TEST-only draft, not installed. Exact candidate aab7797e800a4c47f42e472110696ed629474e49,
main d9ecae544afc496b8770a94ebf93446e617a9291.
P07-ETFIQ-MONITOR-PATCH-DRAFT.json pins actual PROD catalog definitions:
worker_receipt_audit_v1 SHA256
e9e39a2a8aceb0a28767224cb0b86f7a40d4f2cb78156c0e2ccd799010bdd687;
runtime_health_v1 SHA256
bcc86b3f4f182e2ef03b29f3952a67699e2908b1c01735d85ee7c85fcb34aee0.
Each literal anchor checked unique. Patched definition SHA256:
audit 9f8f4aaca4bb221421eaa9fef9fa890314192f4f6223bed7cc0ad202ae9a5e11;
health d028fe1ae3b71960aef1566f52632c7d5a29d3ca328beb97775e2b20eb2ab3c6.
No private full catalog definitions copied to the public repository.

PASS_P07_MONITOR_PATCH in isolated hosted TEST rollback:
actual patched full worker audit, actual ETFIQ UNION arm extracted from
the patched health definition, actual parser/queue/slot/global validity/
attempt identity definitions rebound to temporary dependencies; synthetic
HTTP and legacy evidence. Mixed batch route: 61 page receipts, all bound,
60 facts, one failed receipt/attempt. One synthetic v1 legacy H15 receipt
and legacy smoke date retained. Full audit 62 receipts/62 valid bindings,
two worker runs, one source finalized and zero finalization gaps. Legacy
archive pending remains visible (1). Corrupt disposition: EVIDENCE_GAP,
61 receipts still counted, zero valid bindings, one finalization gap;
health EVIDENCE_GAP and null date. Synthetic orphan receipt: all 62
receipts counted, 61 valid bindings, EVIDENCE_GAP. Private ACL verified.
No additional source archive, schedule, permission or persistent writes.

Boundary: full runtime_health_v1 across all sources NOT_EXECUTED; only
its exact ETFIQ fetch arm was executed, and the proposed DEGRADED case
must be tested in full consumer integration. Pending projection needs
separate audit consumer parity, actual legacy receipt trigger exclusion,
durable route installation, live HTTP and concurrency. The monitor
returns EVIDENCE_GAP on proof exceptions rather than hiding rows; no
generic authorization or exception waiver. No production authorization.
Independent review NOT_PERFORMED.
