# Treasury / H.15 reconciliation — TEST candidate

Refs #124. One private Silver reader compares an explicit immutable capture to
eligible stored H.15 values. The as-of is explicit: retrieval must be at or
before it; a known publication timestamp must also be eligible. Unknown
publication remains unknown; this is not certified PIT. The comparison may
be repeated with a later as-of without altering the Treasury capture.

Match on observation date, exact indicator and maturity, verified H.15 provider,
and the current PERCENT source contract. Rank by retrieval timestamp then
revision. Preserve all tied latest IDs; unequal tied values are CONFLICT, never
silently selected by ID. Missing values and contract mismatch remain distinct.
Signed difference is Treasury minus H.15 in basis points. Aggregate coverage
does not treat missing or conflicting rows as matches.

The two legacy market tables are explicit transitional read dependencies;
the registered dependency is the qualified Treasury Silver facts function.
No mutation, new fetch, new schedule, source ownership change or Gold
publication. Current legacy contracts and retained vintages are not proven
immutable: results are deterministic for the same stored inputs, not a
guarantee of historical PIT reconstruction. The isolated fixture tests exact,
missing, conflicting and revised values, future retrieval/publication, wrong
provider/maturity/quality, contract mismatch, replay and ACL.
Protected production admission and consumer integration remain separate.
