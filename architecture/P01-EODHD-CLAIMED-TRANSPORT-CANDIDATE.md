# P01 — private claimed transport candidate

Baseline v20 package and source, current main codec and all eight patch anchors
verified in memory. Previous candidate had no caller passing a trusted claim.
The new source candidate accepts a service-authenticated claimed_capture
operation with only execution_id and claim_token. The proposed narrow RPC
must return the one-use DB claim from the exact atomic claim and quota function.
The worker derives the ticker from that claim, reads the current plan and
passes only its approved raw/adjusted pair to existing probe qualification.
No double reservation, no caller-supplied plan/ticker, no legacy write fallback.
Existing routes are unchanged. This is a draft source patch, not an installed
bridge, Deno-qualified worker, or transport authorization. The private
database bridge, deployment/egress, runtime invocation and source retention
approval require exact separate qualification. No production authorization.
Independent review NOT_PERFORMED.
