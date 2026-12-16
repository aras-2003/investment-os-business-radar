# P01 — exact scoped claim plan successor

TEST-only successor of BR-C-EODHD-CLAIM-01. The historical ledger and source
remain immutable. The private atom is replaced in place only after exact
predecessor verification; existing service bridge definitions and ACL are
unchanged. No additional grant or source activation. The exact four-file
closure admits source, synthetic CI dependency, regression and predecessor
rollback together; partial or modified closure fails closed. Hosted isolated
rehearsal passed eight routes, eight replay denials and five negative cases
with actual installed legacy plan/quota and shared claim definitions.
Dedicated CI runs the old claim regression on the successor and verifies
the predecessor definition, owner, ACL and search_path after rollback.
No production authorization; independent review NOT_PERFORMED.
