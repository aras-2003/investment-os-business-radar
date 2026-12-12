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
