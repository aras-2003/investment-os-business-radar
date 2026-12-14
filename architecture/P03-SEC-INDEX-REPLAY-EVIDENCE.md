# P03 — retained metadata projection qualification

Status: PARTIAL. Hosted isolated PostgreSQL read-only query PASS; actual runtime
adapter, original response decoding, durable queue/cursor and admission OPEN.

## Contract correction

Use the existing qualified SEC scope function, not an additional issuer registry.
The scoped legacy index checks store compact 18-digit accessions; open discovery
records store dashed accessions. Normalize both to compact text, retain leading zeros
and use (CIK, accession) as the document identity. Instrument-level association
remains separate. Validate date ordering using America/New_York, not session time.
The initial P03 form subset must not silently remove other existing legacy forms
or disable their consumers. Their parity is a separate cutover requirement.

## Test method and limitations

Select complete nonempty retained index checks, extract only scoped metadata and
observation timestamps, and transfer the bounded sample to the authorized TEST
connection in memory. No production values or identifiers are published here.
The current qualified issuer set is a test snapshot, not historical authorization.

An independent in-memory identity projection was compared against a PostgreSQL
CTE using bidirectional EXCEPT ALL. Replay uses duplicate input, and the negative
cutoff precedes the earliest retained observation. No persistent relation or
function is created. This is projection evidence, not an original HTTP payload
reconstruction or a durable runtime acceptance.

| Check | Result |
| --- | --- |
| Nonempty retained scoped candidates | Available |
| Required P03 form subset | Available |
| Bidirectional identity/form/date/time parity | PASS, zero differences |
| Duplicate replay | PASS, zero differences |
| Cutoff before earliest observation | PASS, zero output |
| Conflicting identity in sample | None |
| Durable queue/cursor, actual response lineage | NOT_EXECUTED |

## Next gates

- Recover actual retained HTTP evidence where available; do not infer original bytes.
- Preserve the broader existing form scope at cutover; qualify bounded transport
  separately, including prior HTTP failures and the approved egress boundary.
- Implement admitted source-local decoder and queue adapter, with actual dependency
  parity and conflict, rollback, amendment and concurrency tests.
- No new rights, scheduler, production change or provider fetch in this slice.
- Independent review NOT_PERFORMED.
