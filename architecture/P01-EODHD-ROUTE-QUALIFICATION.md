# P01 exact approved-route qualification

TEST-only candidate. Eight existing route identities only; lookup of private approval,
retention evidence, current ingestion plan and exact paired free approved series.
No writes, network, grants, production activation or new listing. The synthetic
fixture models only the interface to the existing private ingestion-plan function;
it is not that function's production definition or a permission grant.

The exact SQL digest and synthetic fixture/test digests are pinned in the
bounded runtime profile. The existing PostgreSQL runner creates a separate
disposable database, verifies both fixture hashes, installs the exact source
and runs eight route positives, unknown/null/case-mismatch rejection, thirteen
independent authority/plan/gate mutations with rollback and client ACL checks.
The existing static procedural and LOC gates remain mandatory. Relation-read
budget is a provisional qualification ceiling; actual private dependency
cardinality and cost must be validated before runtime admission. No production
or private-data evidence is asserted. Independent review NOT_PERFORMED.
