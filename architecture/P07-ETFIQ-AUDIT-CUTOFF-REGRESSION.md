# P07 audit cutoff regression — TEST only

Base candidate 50b138bd292d3c0b605dbe1e79fa27684feaea7a, main
 af2a3f2666888323b52d88fe7bf7286f9f479e2f.
Prior candidate incorrectly returned PENDING before dispatch and exposed later
page terminal state in the scope counts at an earlier explicit cutoff.
Reproduced both findings in isolated hosted TEST with synthetic upstream shapes.

The candidate rejects before-dispatch, nonfinite dispatch, and any page
request or terminal timestamp later than cutoff (nonfinite terminal rejected).
No new writes, network effects, grants, routes or production changes.

Focused regression: load p07_etfiq_batch_audit_cutoff_dependencies.sql, the
exact admitted etfiq_batch_scope_v1.sql from main, the corrected audit
candidate, and p07_etfiq_batch_audit_cutoff_parity.sql, in that order. Rebind
both schema qualifiers to a fresh private disposable namespace, one transaction,
rollback. The receipt helper is mocked; terminal settlement is not certified.
Hosted PostgreSQL TEST: PASS_P07_AUDIT_CUTOFF_7_CHECKS; two exact positive
boundaries, four rejection cases (pre-dispatch, future terminal page, null,
infinity), private ACL; disposable namespace absent after rollback.
The earlier event-bound full parity evidence remains historical, not proof
of the changed digest. Existing parity fixture's early cutoff now explicitly
uses dispatch minus one microsecond and expects ETFIQ_AUDIT_CUTOFF.
Full terminal/health/tick and DR04/05 regressions on exact new candidate,
qualification profile and full CI remain open. No independent review.
