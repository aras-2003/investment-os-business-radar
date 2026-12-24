# ETFIQ recovery: protected rollback-only real-job rehearsal

The new package `ETFIQ_RECOVERY_REHEARSAL` is a qualification package, not an
installation or activation package. It uses the existing production environment
gate, exact-main CI, immutable private artifact digest, same-run owner approval
and exact private main verification. It requires the existing DB and private
read credentials only. It never commits a database transaction.

The first transaction applies and verifies the candidate, rehearses the inverse
and rolls back. The next transaction applies the candidate and runs the actual
shared legacy price job with real canonical inputs, only under exact shared
baseline, scope, lock, EODHD idle-window and pending-request guards. The actual
job must complete in less than 115 seconds (120-second shared job budget),
create one archive with 18 metrics/10 models and 61 attempts, and make no
additional HTTP requests. It rolls back even on failure. Separate read-only
sessions verify the original baseline after each operation. No automatic retry.

Hosted TEST: exact source dispatcher with shape-identical synthetic aggregation
inputs and an empty EODHD log fixture returned success with 61 attempts, 18
metrics/10 models and zero HTTP; all fixtures were rolled back. This is not a
real production timing witness. Production preconditions were read-only checked.
The rehearsal result is the missing real full-job witness; a separate reviewed
candidate, source-profile qualification, CI, and exact owner approval remain
mandatory for installation. No scheduler, rights, EODHD routes or methodology
changes. Public code contains no production payloads or credentials.

The rehearsal candidate specializes the helper to ETFIQ global occurrences;
non-ETFIQ and special price cases use the unchanged canonical writer branch.
Canonical formatting measures 132 lines for the helper; inherited writer debt
(original 214, revised 223 formatted body lines) remains explicitly recorded
for separate installation-source profile review.
