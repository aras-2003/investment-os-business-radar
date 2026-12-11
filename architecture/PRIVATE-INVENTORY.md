# Private inventory reconciliation

Never export an actual investment portfolio or proprietary source configuration into this public repository. Keep exact private metric IDs and contracts in an authorized environment. The private catalog is authoritative for the active indicator set, while sanitized code becomes authoritative for implementation.

The reconciler compares complete sets rather than counts, detects duplicates, missing/extra records and incomplete contracts, and logs only aggregate counts. It does not execute or verify algorithms. Run in an authorized private checkout:

```sh
python3 scripts/check_metric_inventory.py --inventory /authorized/inventory.json --contracts /authorized/contracts.json
```

Inventory format: {"indicator_codes": ["SYNTHETIC_A"]}. Contract format: {"metrics": [...]} with the fields in scripts/check_metric_inventory.py. The synthetic tests are examples, not current model definitions.

A passing reconciliation is necessary, not sufficient, for release. Actual per-metric formula and input qualification evidence, versioned reference outputs, PIT, replay, lineage, negative cases and performance still require executable tests and authoritative verification. No manual PASS field can unlock the production release.
