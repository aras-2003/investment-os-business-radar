# Treasury Silver evidence — TEST candidate

Refs #124. The two read-only functions consume an explicit successful Treasury
execution ID and finite as-of. The first binds a verified Bronze body, its
metadata and the completion time; it reuses the existing XML parser and emits
four percent facts for each date. The second calculates 10Y-3M and 10Y-2Y in
percentage points from that same capture, with null for a missing leg.

Neither output asserts publication time, PIT certification, canonical ingest or
new source rights. H.15 ownership and existing UST_10Y_3M writers are unchanged.
The caller selects an execution explicitly; do not silently substitute the
latest capture. Deduplicated bytes may be older than a later successful claim;
availability is bounded by the stored capture and that execution's finish.

Both exact artifacts have registered bounded runtime profiles, no writes or
network, and are rehearsed against the existing completed synthetic Treasury
smoke, then replayed inside a read-only transaction. No generic gate waiver,
workflow, scheduler, public grant or production executor is added. A separate
protected release and hosted target qualification are required before install.
H.15 reconciliation adapter and canonical publication decision are separate.
