# P01 — caller-bound claim (offline)

## Scope

Prior hosted TEST pilot completed two approved IUIT requests, Bronze and Silver
(506 facts, zero replay writes) and parity. It qualified a temporary variant,
not the exact #256 candidate. The temporary slug and route were removed.
Do not repeat the live provider pilot for this authorization correction.

The original candidate compared the inbound key to worker environment defaults.
The observed gateway accepted the TEST JWT but the handler rejected it. The
overlay forwards the caller's exact JWT to the fixed, same-project REST claim
RPC. The SQL public and private wrappers require service_role and the private
wrapper also requires the verified JWT role. No local JWT decoding confers
authority; malformed or mixed credentials fail closed. No worker credential
substitution, fallback, retry or redirect. The claim still binds execution,
token, route, quota and expiry before provider access.

This is not a production release. The prior #256 manifest and qualification
remain unmodified. The new overlay uses the exact candidate digest and helper
digest; a changed base or ambiguous patch anchor is rejected.

## Offline rehearsal

From a private v20 baseline, outside this public repository:

```sh
node scripts/p01_apply_eodhd_worker_patch.mjs PRIVATE_INDEX_TS NEW_PRIVATE_BASE
node scripts/p01_qualify_claim_auth.mjs NEW_PRIVATE_BASE NEW_PRIVATE_OUTPUT
```

The latter requires Node with TypeScript stripping and runs fixed synthetic data
with lexical fixture-only fetch and an empty child process environment.
It emits an aggregate report and writes only the source and helper outside
the repository. The fixture models (does not cryptographically verify) REST
authorization. Recorded exact-source results: 9 positive, 14 denial and 4
legacy request cases; zero real provider or database requests. The eight
approved listing fixtures remain in scope; this does not extend source
authorization. No actual provider response or secrets are committed.

## Review and unresolved gates

- SELF_REVIEW; independent review NOT_PERFORMED.
- Pre-authentication parsing is byte-bounded at 1024 UTF-8 bytes; legacy
  authorization checks and allowed operations are preserved, with stricter
  rejection of oversized multibyte input. Only legacy JWT format is supported
  on the new claimed route, not modern opaque secret keys.
- Actual hosted JWT gateway + REST ACL behavior using the new exact candidate,
  without a real EODHD request, and full Deno qualification remain open.
- No grant, scheduler, route, environment, production package or gate changed.
  Separate exact-artifact approval is required before production admission.

## 17 December: actual TEST qualification and inherited type debt

The original caller-auth candidate passed the JWT-verified hosted diagnostic
wrapper. A request without JWT was rejected by the platform (401). A matching
legacy anon JWT was rejected by the REST claim RPC (401); a matching TEST
service-role JWT reached the RPC (200), which rejected the fixed nonexistent
execution; the candidate rejected the claim (409). No actual provider requests
or control execution changes. The diagnostic was made inert immediately after
the test; physical deletion is tracked in the PR discussion.

Deno 2.9.9 reported the same 28 strict errors on v20, #256 and the original
caller-auth candidate (23 TS7006, 4 TS2339, 1 TS7053). The separate type-only
overlay annotates the inherited code without changing runtime JavaScript.
It is bound to the exact caller-auth source and unchanged helper.

```sh
node scripts/p01_check_claim_types.mjs PRIVATE_AUTH_CANDIDATE NEW_PRIVATE_TYPED_OUTPUT DENO_BINARY
```

Actual strict offline Deno check passed on the typed source, and Node 24.24.0
type erasure in transform mode yielded identical JavaScript. Repeated fixed
fixture suite: 9 positives, 14 denials, 4 legacy cases, zero live provider or
database requests. Exact typed hosted execution is NOT_PERFORMED; equivalence
does not replace exact-artifact admission.

Supabase's TEST dashboard announces retirement of legacy API keys in early
2027. Do not treat this legacy-JWT qualification as a durable production
solution. The next scoped security decision is the modern secret-key caller
contract, preserving the fixed same-project REST RPC, SQL ACL and JWT role
check, one-use execution binding and quota reservation. Qualify actual
platform behavior with verification enabled first; any change to security
settings or credential grants requires separate owner authorization.

## Modern caller authentication candidate

The typed candidate's exact digest is the base of a separate modern-key
overlay. Existing legacy JWT behavior is retained. A modern secret key is
accepted syntactically only in `apikey` with no Authorization header and
forwarded unchanged to the fixed, same-project REST claim RPC. The key prefix
does not authenticate a caller; only a successfully authorized database
claim can start the provider path. No new grants, key creation, credential
retention, fallback/default-key substitution or security setting changes.
Publishable keys, opaque bearer tokens, mixed and malformed headers fail closed.

```sh
node scripts/p01_qualify_modern_caller.mjs PRIVATE_TYPED_CANDIDATE NEW_PRIVATE_OUTPUT DENO_BINARY
```

Actual offline strict Deno check and fixed suite: 17 positive (8 modern
approved listings), 23 negative, 4 legacy; zero real provider/DB requests.
Hosted modern secret-key compatibility with verification enabled is not yet
qualified. Test only a fixed nonexistent claim, force denied response, and
allow no provider egress; independently confirm the existing SQL service-role
and verified-JWT-role checks remain effective. If the hosted gateway does not
accept this credential model, do not disable its check under this mandate.
