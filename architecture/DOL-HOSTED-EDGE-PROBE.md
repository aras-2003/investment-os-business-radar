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

## Qualification result (2026-12-12)

Actual hosted TEST: HTTP 200 / PASS, two official copies of one historical
release, exact pair/reference parity; 2133 ms total elapsed wall time.
Archive 670061 bytes; numbered PDF 482052 bytes. Temporary secret removed;
same versioned code redeployed with expired configuration; unauthenticated
probe rejected HTTP 401. No production data or schedules changed.
The observed wall time includes network I/O; no CPU/memory guarantee for
future releases. Full production trust binding is not qualified.

## Shared Bronze scope

Store only the numbered PDF (not both mirror bodies), maximum 1 MiB per
capture; the existing 64 KiB Treasury constraint is unchanged. The shared
relation retains generated digest, duplicate prevention, timestamps and
existing RLS/ACL. A rollback-only test on actual TEST passed, preserving
the original constraint and zero captures. The scope change is versioned
as BR-B-SHARED-02, a successor to BR-B-SHARED-01; no runtime rights.

One weekly PDF at the observed size is about 25 MB/year of logical raw bytes;
the maximum is about 55 MB/year before PostgreSQL storage overhead and
additional corrections. Before activating production capture, enforce
a reviewed retention/budget policy (proposed 13 weeks, about 14 MB at max
size), retain canonical observations and source hashes, and fail closed
on the source size limit. No retention deletion or scheduler is implemented.
