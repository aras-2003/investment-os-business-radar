# P01 claim and quota qualification

TEST-only Control Plane orchestration. Reuse shared execution v4, exact claim
function, admitted route and existing private quota/ticket interface. The
current-price draft function retains its identity but belongs under Control
Plane. After quota reservation, recheck actual clock against claim deadline,
ticket lifetime and UTC day before inserting the ticket. Roll back claim and
quota together on any rejection. No new quota ledger or network path in PROD.

Offline CI uses exact digest-bound shared schema, claim and route SQL in a
separate disposable database, with synthetic private quota and ticket tables.
Ten cases: success/replay, wrong token, revoked gate, exhausted quota, wrong
quota date after write, duplicate ticket, expiry during delayed reservation,
already expired execution, wrong UTC slot and quota refusal after write.
Each rejected case verifies claim, quota and ticket cardinality. Client ACL
checked. No live transport or private quota parity claimed. Actual overlap,
actual legacy quota function and full G3 remain separate gates. Independent
review NOT_PERFORMED.
