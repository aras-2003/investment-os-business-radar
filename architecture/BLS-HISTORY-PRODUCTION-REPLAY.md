# Protected BLS historical Bronze replay

Separate BLS_HISTORY package, not the live BLS worker. Exactly three
immutable private Git response bodies; public spec contains only integrity
metadata and request timing. Protected executor validates actual source
manifest, byte counts, SHA256, exact request windows and strict offline
normalization (968 observations, one documented gap) before database
connection. SQL is generated from validated bytes, not private SQL/code.
Transaction locks the shared table, checks exact installed v4 catalog and
ACL, inserts only with content deduplication, and verifies all three
original captures and original retrieved_at timestamps before commit.
Readback repeats identity verification. Replay preserves existing capture
IDs and recorded_at; unexpected rows or metadata drift fail closed.

No BLS requests, new scheduler, new table, canonical facts, Silver
persistence, PIT or Gold. No automatic retry of ambiguous outcomes.
Only existing protected exact-main CD and owner approval may execute.
Private envelope path: releases/evidence/bls_history/current.json.
