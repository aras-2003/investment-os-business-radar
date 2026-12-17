# P01 — hosted gateway qualification candidate

Scope: **TEST only; synthetic transport; no live provider calls, database RPCs, Vault,
scheduler, production mutation or public disclosure of the private worker.**
The temporary slug is randomized and JWT protection is mandatory.
The existing private TEST-target registry and original Treasury worker sentinel
are reused; no TEST or PROD project identifier is embedded in the repository.

## Exact artifact and qualification

- Existing private v20 source SHA-256: `b30da0cb926a2b5b69004c2215e410126961a3804cba7bc86fdf331b2a24f30a`.
- Exact candidate SHA-256: `b60555a9c7ed3bf6c2d63c9c0384321c3d41ce6467721a499060dd2a09c9de01`.
- Existing helper SHA-256: `9d0382c6f2354a0182401b440d6a7835f80b9ddf15c23c86e59ca2b3902e9369`.
- Fixture runtime SHA-256: `2326c907e966607a8a9ca90faa0f4b990480b0662c1eeaa48b9d937524e60ae6`.

The qualification entrypoint adds precisely one lexical import to the verified
candidate: the fixture-provided Deno facade and fetch implementation. All
candidate environment lookups resolve synthetic values, all fetches resolve
fixtures or fail closed, and only the single fixed synthetic suite can be
requested through the real JWT-protected gateway. The bounded JSON input accepts insignificant whitespace (including pg_net JSONB serialization) but rejects malformed, oversized or extra-field payloads. The candidate itself is not
published in GitHub or substituted for the deployed worker. The fixture returns
only a sanitized summary, not raw receipts or arbitrary provider/DB interactions.

Actual local evidence (2026-12-17): Node 24 exact candidate plus lexical facade,
8/8 positive listings, 9/9 denial cases, 2,018 total synthetic sessions,
original-body SHA/base64 and paired rows matched; no live source or DB requests.
Python 7/7 simulated Management API lifecycle tests passed, including failure
cleanup, unsigned gateway denial, metadata drift and pre-existing-slug rejection.
These are not a hosted Deno/gateway PASS. Private original and candidate are
temporary external working files; never commit them.

## Owner-run, exact TEST environment

Reuse the previously configured TEST-only environment variables:
`BR_PRIVATE_READ_TOKEN`, `BR_TEST_PROJECT_REF`, `BR_TEST_EDGE_ACCESS_TOKEN`.
Set `BR_TEST_ANON_JWT` locally to the **TEST project's legacy anon JWT**, not a
service role JWT, publishable opaque key, production JWT, or management token.
Do not paste any tokens or the private source into chat or public logs.

From the committed P01 branch, with the exact private original single-file
worker source available **outside** the checkout:

```bash
python3 -m scripts.qualify_p01_gateway /private/path/index.ts --preflight
python3 -m scripts.qualify_p01_gateway /private/path/index.ts
```

The runner validates source/helper/harness digests, clean tracked inputs,
private TEST registry and existing TEST worker sentinel before deploying a
random temporary endpoint. It requires the anonymous unsigned request to
return 401 and the signed fixed fixture invocation to return 200 and all
17 expected cases. In a finally block it removes only the positively
identified new function, verifies 404 and rechecks the original sentinel.
If deployment outcome is ambiguous or metadata drifts it never deletes
an unknown identity or auto-retries; inspect the printed temporary slug
and reconcile using the TEST dashboard/Management API. Return only the
sanitized PASS/BLOCKED summary.

This tests the real host and gateway with stubbed dependencies. Live provider
identity, vendor quota, source-retention rights, source payload, actual DB
service-role claim, natural schedule, and protected production release remain
separate gates. The release workflow and current main are unchanged.
