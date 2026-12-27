# P07 canonical audit and monitor projection admission

Main 0c5bf9cad673d76afb09acbc4f0a6b92d54f5c21: #158 qualification and #159 TEST-only admission merged.
Two prior candidate fixtures are superseded by byte-identical admitted SQL.

- tests/fixtures/p07_etfiq_batch_audit_candidate.sql -> business-radar/control-plane/audit/etfiq_batch_audit_v1.sql (blob 6ae1d7378e6a12045ebf3f47d80b9e9c334d04d0)
- tests/fixtures/p07_etfiq_monitor_evidence_candidate.sql -> business-radar/control-plane/audit/etfiq_monitor_evidence_v1.sql (blob 481e5d9668622e9e0e27c47dc9f32101a6ce0973)

The focused projection fixtures already exist at their canonical paths on
main, unchanged. Load canonical definitions once for new integrated tests.
Historical pinned test runners and evidence continue to reference their
original immutable commits. Seven remaining procedural candidates need
qualification. No hosted installation or live route/production activation
is asserted. Exact-main post-merge CI and new candidate CI remain gates.
Independent review NOT_PERFORMED.
