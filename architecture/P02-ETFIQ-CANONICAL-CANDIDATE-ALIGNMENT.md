# P02 canonical application candidate alignment

Exact input P02 3d9b0701873e22a44954c1f0b7eda52aeffc593f, main af2a3f2666888323b52d88fe7bf7286f9f479e2f, P07 795f21cb02db61e1d8a498e82f46ef3f99a66bb1.
Superseded #127 closed without merge by P07 after 12/12 reconciliation.
P07 removed four duplicate validator fixtures; new rehearsals use main.

P02's six not-yet-admitted application sources include two older
definitions superseded by exact scoped/partial-family candidate functions
used in the integrated cutoff regression. Align canonical application
paths to the already-tested bytes, not a new algorithm:

| Application path | Old blob | Aligned blob |
| --- | --- | --- |
| business-radar/bronze/etfiq/prepare_response_v1.sql | 5a0307930d90dc87a01877b816c35e1cedec2f9e | 19255f921e8e589f3f418ae08ab40055372f6946 |
| business-radar/silver/etfiq/bind_event_v1.sql | 86fa02d210d7e42412f95dd599b80bfa64a74dad | f69c688d43244089384115993d537f5ad8fba8c2 |

Prepare response: refresh the clock after reading response and recheck
expiry; retain exact dispatch/authorization constraints.
Event binder: missing sector price/flow family gets explicit
INVALID_SCHEMA disposition with no projection; deterministic one target
per missing code, trusted capture lineage. No new behavior relative
to the tested composition.

The exact same candidate bytes passed hosted isolated P02 cutoff
end-to-end 6/6 at 3d9b0701873e22a44954c1f0b7eda52aeffc593f, P07 358dd97a4a9e4484fcfe7a9f5fc364425e256832.
Source paths have not previously been qualified by the repository
admission gates; byte identity is not a new CI or deployment claim.
Rehearse from canonical paths, never load both definitions. Preserve
the two transitional fixture copies for existing P07 harness callers
until P07 explicitly reconciles them; remove copies only in coordinated
follow-up. Historical drafts remain immutable by prior SHA, not current
release inputs. No shared path, registry, workflow or runtime changes.

Remaining six-source admission scope: prepare_response, bind_event,
fact_matches, receipt_notes, verify_receipts, write_event. The first is
a locked response adapter (explicit trusted clock and bounded reads);
binder/verify are read-only proof functions; fact_matches/receipt_notes
are pure helpers (review timestamp parsing and typed contract);
writer requires exact bounded multi-row append/receipt effects, locks,
and verification with trusted scoped receipt trigger. Do not apply
the existing three-row append profile by analogy; P07 must qualify
the exact 55-per-page observation and receipt bound and the effects.
No new profile or gate changes here.

Existing integrated concurrency proof remains pinned to earlier code.
Fresh exact CI and P07 coordinated runtime qualification required;
no new live request, database installation, rights, scheduler, Gold
methodology or PROD changes. Independent review NOT_PERFORMED.
