# Hosted DOL Edge TEST probe

This is a non-production diagnostic entrypoint only. It imports the exact
merged Deno parser and pinned lock. Deployment may target TEST exclusively
and must keep gateway JWT verification on. The private generated
`probe_config.ts` contains an ephemeral token digest, expiry, exact TEST
project URL, dated reference scope and independently confirmed public values.
No actual target URL, token, token digest, or observations are committed.

Use one fixed historical release and two expected dates, two bounded official
PDF GETs, no redirects and no arbitrary input URL. Both copies must match
the reference pair. Report only status, byte counts, digests and elapsed
wall time in private TEST evidence. No write to canonical observations,
no schedule, no production deployment. Expiry disables the function.
Remove the temporary TEST token after the invocation. Do not retain PDFs.
A failure does not authorize disabling JWT, expanding egress or retrying
indefinitely. This test is a prerequisite for shared Bronze DOL admission,
not a new production pipeline.
