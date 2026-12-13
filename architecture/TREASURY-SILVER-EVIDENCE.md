# Treasury Silver evidence — TEST candidate

Refs #124. The two read-only Silver functions consume one explicit immutable
Bronze capture ID and finite as-of. The first verifies the body, metadata and
recorded time, reuses the existing XML parser, and emits four percent facts
per date. The second calculates 10Y-3M and 10Y-2Y in percentage points from the
same capture, with null for a missing leg.

An independent Control Plane reader binds one successful explicit Treasury
execution to the Silver results. It requires terminal evidence by the cutoff,
checks that capture storage predates completion, and attaches execution lineage.
Silver never reads the Control Plane execution table. Direct capture-only
results explicitly lack execution authority; callers use the bound reader
when completed execution evidence is required.

Neither output asserts publication time, PIT certification, canonical ingest or
new source rights. H.15 ownership and existing UST_10Y_3M writers are unchanged.
Deduplicated bytes may be older than a later successful claim; availability of
the bound evidence is the completed execution time.

All three exact artifacts have registered bounded runtime profiles, no writes
or network, and are rehearsed against the existing completed synthetic Treasury
smoke, then replayed inside a read-only transaction. No generic gate waiver,
workflow, scheduler, public grant or production executor is added. A separate
protected release and hosted target qualification are required before install.
H.15 reconciliation adapter and canonical publication decision are separate.
