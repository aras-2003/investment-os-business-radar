# Private inventory reconciliation

Never export an actual investment portfolio or proprietary source configuration into this public repository. Keep exact private metric IDs and contracts in an authorized environment. The private catalog is authoritative for the active indicator set, while sanitized code becomes authoritative for implementation.

The reconciler compares complete sets rather than counts, detects duplicates, missing/extra records and incomplete contracts, and logs only aggregate counts. It does not execute or verify algorithms. Run in an authorized private checkout:

```sh
python3 scripts/check_metric_inventory.py --inventory /authorized/inventory.json --contracts /authorized/contracts.json
```

Inventory format: {"indicator_codes": ["SYNTHETIC_A"]}. Contract format: {"metrics": [...]} with the fields in scripts/check_metric_inventory.py. The synthetic tests are examples, not current model definitions.

A passing reconciliation is necessary, not sufficient, for release. Actual per-metric formula and input qualification evidence, versioned reference outputs, PIT, replay, lineage, negative cases and performance still require executable tests and authoritative verification. No manual PASS field can unlock the production release.

## Bounded PostgreSQL catalog drift v1

The read-only repeatable-read exporter records exact schema scope, server version,
object identity and hashes of selected definitions and direct ACL entries.
It compares schema, relation (tables, partitions, views, materialized views,
foreign tables, sequences), columns, indexes, table constraints, RLS policy and
enable/force flags, user triggers, routines and sequence configuration.
ACL changes are reported separately for schema, relation, column and routine.
No table contents, sequence current values or raw definitions are exported.
Private identities and hashes are still sensitive; never upload the manifests.

Run with an authorized private, read-only connection and local output:

```sh
umask 077
psql -X -qAt -v ON_ERROR_STOP=1 -v 'schemas=["example"]' \
  -f scripts/export_schema_manifest.sql > /authorized/observed.json
python3 scripts/check_schema_drift.py \
  --expected /authorized/expected.json --observed /authorized/observed.json
```

Exit 0 = exact bounded match; 1 = drift; 2 = invalid/incomplete manifest.
Expected must be generated from the approved version, not copied from current prod.
Use the same PostgreSQL version and schema scope. Missing schemas fail closed.
CI uses synthetic DDL only and tests each monitored category via real mutations.
The export is a psql template, deliberately excluded from function-body static
checks and instead executed by the isolated database integration job.

Not yet covered: role membership and effective privileges, default ACLs, database
settings, extensions, types/domains, foreign server configuration, sequence
ownership, tablespaces, internal triggers, event triggers, replication/publications,
Edge Functions, cron, external services and runtime data. Direct ACL equality does
not prove least privilege. Catalog v1 is not full Supabase or production parity.
No production connection or deployment is enabled by this tool.
