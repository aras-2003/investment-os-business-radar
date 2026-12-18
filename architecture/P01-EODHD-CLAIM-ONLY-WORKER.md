# P01 — isolated claim-only worker candidate

Status: offline candidate, not admitted for deployment.

Retain the existing legacy preflight worker unchanged. The candidate is a
digest-bound restriction of the previously qualified modern caller artifact.
Only the exact claimed_capture dispatch is reachable; malformed and legacy
requests are rejected without invoking authentication, quota or provider
endpoints. The claim RPC, credential forwarding, exact pair validation,
quota reservation contract and original-byte receipt are unchanged.

Run the offline qualification against the private modern candidate and pinned
Node 24.24.0 / Deno 2.9.9:

`node scripts/p01_qualify_claim_only_worker.mjs PRIVATE_MODERN_CANDIDATE NEW_OUTPUT DENO_BINARY`

Candidate SHA256:
`a6ae95d4f081775006da3e6329feb5f3e255c1ad629df731c7e6dd305c853a6d`.

Actual local qualification: Deno strict check, 17 synthetic positive cases,
23 synthetic negative cases, 13 denied legacy/malformed cases; zero live
provider or database requests. No private source, endpoint or credentials
are tracked publicly.

Next gate: isolated hosted TEST with real authenticated denial and a
positive synthetic claim under controlled fixtures; no provider call without
separate verified budget and approval. Use a dedicated slug, retain JWT
verification and establish cleanup before deployment. No production worker
admission, route or scheduler change is authorized by this artifact.
