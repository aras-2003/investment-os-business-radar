# P02 exact event binder qualification

Federated SDLC v3.0. Source from #133 f6d78e3e3d5164e8a750598428f6494e22f6076f, SDLC #166.
Hosted TEST rollback PASS_P02_EVENT_BIND_REAL_SCHEMA on main
9a9c68151f936c5fd663e9d966402304b421772c. Verified all 17 exact ledger
dependencies by SHA256 and loaded in an isolated rollback-only schema,
including actual v7 capture/v4 execution/retrieval/terminal guard.
Synthetic events and authorized target inputs; no provider call.
Full/price-only/flow-only: 59 candidates, 55 dispositions each,
exact 55/33/22, INVALID_SCHEMA 0/22/33. Order invariance, exact vintage
priority, missing-family newest eligible vintage, no false projection,
request/digest lineage, cutoff before event and terminal state,
terminal replay and private ACL PASS. Executions/captures/events 0
after fixture cleanup; independent schema readback zero after rollback.
Source SHA256 ee9e2344bafe0ad8162c652b059ec8feba18f6a656c0e643d304885038d709c6
Fixture SHA256 636d8b16ecc705e23a9bc82159bd74e317730b0f8ff985e1457eb0912c82f89a

Exact source and fixture unchanged from hosted run. Functional CI
must execute actual isolated schema runner and all mandatory gates.
Caller owns target authority, transport and transaction. No new grants,
live data, persistent TEST installation, activation or PROD.
Independent review NOT_PERFORMED.

## Control Plane boundary correction (#177)

The first functional CI passed PostgreSQL but correctly rejected the declared
Silver-to-Control Plane dependencies. The event binder is a Control Plane
validation adapter: it reads execution/retrieval evidence and delegates to
admitted Bronze and Silver functions. Register C.ETFIQ.EVENTBIND.001 under
control-plane/audit. Keep the existing private function name for compatibility
with the tested G2 candidate. SQL and fixture bytes, hashes, dependency list,
ACL and effect budgets are unchanged. No policy exception or new rights.
Fresh exact CI is mandatory after this correction.
