# P01 overlap qualification

Current hosted E2E passed with nine real legacy routines and synthetic transport.
The hosted connector capability probe did not demonstrate concurrent lock waits.
This additional CI-only test runs five independent overlapping PostgreSQL
transactions on exact admitted EODHD SQL in a fresh disposable database.
Require actual pg_blocking_pids, expected outcome and final counts.
The private writer is synthetic: cross-execution legacy writer overlap,
full Deno check and live transport remain open. No production authorization.
Independent review NOT_PERFORMED.
