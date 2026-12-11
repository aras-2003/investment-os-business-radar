# Private deployment reconciliation

Status: bootstrap mechanism, not production release approval.

The expected manifest must come from **a clean, isolated reconstruction of the reviewed
repository revision**. The observed manifest must come from an authorized read-only
connection to the actual deployment. Do not generate both sides from production;
that would prove nothing about repository parity. Use the same exact PostgreSQL version,
schema scope and export settings. Record the repository commit, migration set, environment,
timestamp and authorization privately alongside both manifests.

The SQL export captures application SQL/PL/pgSQL function identities, overloads,
languages and SHA-256 of exact PostgreSQL-generated definitions. It excludes extensions.
It does not export function text, rows or secrets, but identities and hashes are private.
Exact definition comparison intentionally catches formatting changes as well as behavior
changes. It does not prove semantic equivalence, ownership, permissions or table parity.

Run from a private checkout with approved local connection configuration and file paths:

```sh
umask 077
psql "service=approved_expected" -X -qAt -v ON_ERROR_STOP=1 \
    -v schemas='["example"]' -f scripts/export_function_manifest.sql \
    > /authorized/private/expected.json

psql "service=approved_observed" -X -qAt -v ON_ERROR_STOP=1 \
    -v schemas='["example"]' -f scripts/export_function_manifest.sql \
    > /authorized/private/observed.json

python3 scripts/check_function_drift.py \
    --expected /authorized/private/expected.json \
    --observed /authorized/private/observed.json
```

Replace the example schema list with the reviewed complete scope on both connections.
The comparison fails closed on empty, invalid or duplicate records; missing, additional,
changed or overloaded functions; server version or schema scope mismatches. Output is
aggregate counts only. No public runner receives a database credential or manifest.

Next required gates: actual reconstruction from migrations, exact function comparison,
catalog checks for relations, constraints, indexes, views, ACL/RLS, triggers, extensions,
Edge and runtime configuration, then private metric inventory reconciliation and actual
test evidence. A matching earlier production fingerprint proves only stability within
that measured scope; not GitHub parity or absence of all drift.
