# P03 — exact SEC index profile qualification

SDLC only, no migration or runtime activation. Reuse the existing bounded
runtime checker and generic exact-artifact PostgreSQL fixture runner.

Two immutable, invoker, zero-I/O transforms are pinned by exact SQL and fixture
SHA-256: B.SEC.INDEX.DECODE.001 (Bronze) and S.SEC.INDEX.PROJECT.001 (Silver).
Both candidates passed isolated hosted synthetic tests and rollback. The latter
consumes the former's decoded shape; the caller must independently bind trusted
capture and scope. No generic callable or new effects admitted.

Functional TEST registration follows separately with append-only ledger and
process contracts; do not merge on synthetic evidence alone. Shared checker
overlap with other streams requires exact-main reconciliation and serial merge.
Local complete checks NOT_EXECUTED; exact candidate CI and self-review required.
Independent review NOT_PERFORMED. No production authorization.
