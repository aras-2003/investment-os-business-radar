# P02 isolated canonical concurrency CI rehearsal

DRAFT evidence only. DO NOT MERGE. No change to protected workflow or policy.
Base 3381cc1ec49d9b9869eaba8ba2333c14fa483d9f; draft P02 dbde7c838108fe1bf78983f0be6481f27904f115, draft P07 4947610b5cf56af4f68a56fecd1a1753f8797088.
Reuses owner-tested six-case Docker harness and existing CI PostgreSQL container.
Actual schema v8/v4, 34 canonical artifact hashes, pinned source blobs,
synthetic queue/parser/slot, exact receipt and finalizer candidates.
No external HTTP or hosted DB credentials. Existing smoke tests retained.
Separate real queue/parser/Gold parity already tested on hosted TEST.
Independent review NOT_PERFORMED; local bootstrap NOT_EXECUTED.
