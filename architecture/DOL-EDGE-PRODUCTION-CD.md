# DOL Edge protected transport release

DOL_EDGE stages the signed PDF transport independently from SQL activation
using the existing protected package workflow and production approval.
The exact signed TEST source bundle is pinned by public code; the project URL
and HMAC audience are generated from approved private evidence. No private
repository checkout, arbitrary filenames, new scheduler, SQL activation,
secret provisioning or data publication. The transport does not write DB data.

The protected job needs BR_PROD_EDGE_ACCESS_TOKEN, scoped to the production
project's Edge Functions read/write permissions, plus existing DB identity
and private Git credentials. It must not be a project service-role key.
The Supabase Management API deployment method must first be tested on TEST
using a separate authorized credential, then reviewed in private evidence.
No evidence is synthesized by the executor. The draft must not be merged
before this qualification. The deployed slug must not already exist; an
ambiguous write requires reconciliation, never automatic retry.

The first deployment verifies returned and read-back function identity,
JWT enforcement, and an unsigned HTTP 401. Activation is a separate release
and requires the three Vault entries, matching Edge signing secret, signed
gateway test, full calendar quality gate resolution and DOL SQL qualification.

## Mandatory actual Management API TEST qualification

Use the scoped PAT type documented at
https://supabase.com/docs/guides/platform/personal-access-tokens (public alpha;
if unavailable, do not substitute a full-account PAT without explicit review).
Choose the TEST project and Edge Functions Read/Write only. Do not send the
token in chat, add it to Git, or pass it as a command argument.

From the reviewed draft checkout, with BR_PRIVATE_READ_TOKEN already set,
BR_DOL_EDGE_PRIVATE_SHA equal to the current private main, BR_TEST_PROJECT_REF
equal to the exact signed TEST project, and BR_TEST_EDGE_ACCESS_TOKEN in the
local process environment, run:

    python3 -m scripts.qualify_dol_edge_api

The command deploys only the distinct temporary slug with disabled runtime,
checks the same POST/GET/JWT/401 path as production, deletes that specific
worker, and checks 404. The TEST project is enforced by the pinned evidence.
The existing TEST worker is never overwritten; no source is fetched or DB
written. Report the JSON result only, never the token. On partial failure,
reconcile the temporary slug before a new test. Production still requires a
separate scoped credential in the existing protected production environment.
