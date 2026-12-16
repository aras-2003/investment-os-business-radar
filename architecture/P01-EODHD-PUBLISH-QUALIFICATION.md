# P01 exact publisher and result admission

Keep event receipt schema and publisher at the Control Plane boundary. Test the
exact two-artifact closure together, after committed Bronze, using the admitted
prepare and verifier. DDL is digest pinned and limited to create table, enable
RLS and revoke. No generic DDL exception.
Test the final result insertion failure, full Silver rollback, retry, same-window
no-change and same-event replay, result constraints and ACL. Synthetic writer and
reader test orchestration, not the actual private canonical methodology.
Actual private dependency parity, cross-window and concurrent publication remain
open. No provider traffic or production activation. Independent review NOT_PERFORMED.
