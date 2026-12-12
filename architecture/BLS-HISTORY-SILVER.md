# BLS research-only Silver v1

Reuse shared Bronze, no duplicate stored data and no canonical append. The invoker
view exposes exactly the three immutable capture hashes from the admitted batch,
968 numeric monthly facts, standard indicator/date/value/unit fields, capture IDs
and hashes, real retrieval time and null publication time. Known October 2025 CPS
gap is documented in BLS-HISTORICAL-BACKFILL.md; never interpolate. All rows are
research-only, not PIT or canonical. Existing 19 live BLS facts remain untouched.

Create-only protected package BLS_SILVER validates exact private originals using
existing Python normalizer before connecting, checks actual Bronze fingerprints,
compares all view facts and lineage inside the transaction, denies client ACL,
and checks readback again after commit. No scheduler, network source calls,
new table, Gold activation or runtime grant. No automatic replay after ambiguous
outcome. This is a fixed batch research reader, not a live publication pipeline.

Static admission binds the exact reviewed SQL template SHA256 and parses the
rendered view/revoke statement pair. No general view profile or path waiver.

Registered process S.BLS.HISTORY.001 and append-only migration BR-S-BLS-01
bind the exact read-only profile, shared Bronze dependency and SQL fixture.
The profile does not admit any other view or canonical writer.
