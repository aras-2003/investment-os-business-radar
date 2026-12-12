# Shared Bronze production candidate

Create-only protected package BRONZE: exact shared capture table migrations
BR-B-SHARED-01..03, in order, as verified in existing exact-main CI bundle.
No scheduler, provider traffic, new role, runtime grant or historical data
operation. The target must have the private schema owned by postgres and
the table must be absent. The forward transaction checks catalog fingerprint
against separately reviewed actual TEST evidence, RLS/client ACL and zero
rows before commit; readback repeats the catalog fingerprint. Drift fails
closed. If an outcome is ambiguous, reconcile before any retry.

The package is a scoped candidate, not owner approval or private evidence.
Use the same production environment, current main CI, same-run verify and
owner approval. Private registry path: releases/evidence/bronze/current.json.
A later source-scope version, if admitted independently, is a separate
reviewed package revision; this candidate deliberately installs v1-v3 only.
Data replay remains separate and uses original private capture bytes.
No automated rollback drops the table; use a reviewed corrective migration
only after dependency and data-retention review.
