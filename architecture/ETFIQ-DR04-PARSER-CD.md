# P02 DR04 parser repair

The fund page publication stamp is distinct from market observation vintage.
The repair verifies independently matching chart and visible market dates,
including relative-strength comparison vintage for RSP. Sector and VOO
arithmetic stays unchanged. No new method or source right is introduced.

Hosted TEST: four actual retained inputs, 39/39 price rows, 36 unchanged.
The three missing rows restore the score calculation from 60% to 100%.
Negative guards, equal-date regression, forward/inverse and postgres-only
ACL passed. The exact production writer ran in an isolated TEST transaction,
with a synthetic dispatch fixture and actual input evidence; 3/3 automatic
receipts bound, 3/3 resolved, repeat zero inserts, rollback cleanup passed.
This does not certify publication or the natural cycle in PROD.

The private manifest binds the exact parser forward, inverse and evidence.
The existing protected production environment remains mandatory. The
executor rechecks public and private main, performs locked catalog-only
forward/inverse rehearsal, validates original catalog, then commits only
the two function definitions and restricted ACL. Independent readback
checks shared dependencies, scheduler and exact function identities.
Any drift or busy source fails closed. Ambiguous commit is never retried.
Neither replay nor activation is admitted by this package. The natural
cycle must subsequently prove 61/61 as applicable, DR04 FULL and DR05
unchanged. Historical failed receipts are not modified.
