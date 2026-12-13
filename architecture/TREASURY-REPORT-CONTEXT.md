# Treasury report context — source-local follow-up

Integrated TEST admission candidate together with Treasury Gold after #131 merged.
Full isolated CI and exact review remain required.
The control-plane reader binds a completed eligible execution to the immutable
report cutoff. Gold remains independent of the control plane. Select latest
completion (stable execution ID tie-break), require claimed successful Treasury
execution and slot/completion no later than cutoff. No eligible execution returns
an explicit gap; invalid selected evidence raises rather than hiding a defect by
falling back. Nested quality and freshness classifications are preserved.

This is not a new report producer. After coordinated admission, the existing
report-generation path should call this reader once with its recorded as-of,
persist the additive context in the new natural archive, and expose that stored
field in delivery. Do not recalculate old archives, call using the delivery clock,
create another scheduler, or modify MSS, strict or source rights. A capture
available in live diagnostics is not evidence that an earlier report had it.

Hosted TEST used exact candidate SQL, existing retained successful execution
and actual Silver dependency tables in an isolated rollback. Cutoff one
microsecond before completion -> no eligible capture; at completion -> exact
execution and capture; timezone replay, stale, null rejection and ACL PASS.
Rollback confirmed no transient functions and original capture preserved.
H15 actual configuration is absent in TEST; no positive cross-provider parity
claimed by this test. Synthetic isolated CI is wired through the existing Treasury runner.
