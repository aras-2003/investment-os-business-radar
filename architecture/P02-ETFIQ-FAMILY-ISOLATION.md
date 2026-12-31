# ETFIQ adapter family isolation — draft v3

Refs #218 and #301. This is a non-admitted source candidate, not an
authorization to replace any deployed function.

## Defect and correction

The combined projection rejects a sector response if one parsed family
violates the existing qualification contract, even when the other family
is valid. The candidate validates each parsed family with the same
existing projection before assembling the envelope. A rejected PRICE
family is cleared explicitly; rejected FLOW is not appended. The final
combined projection, exact-date binding, trust, receipt and attempt
contracts are unchanged. No threshold, schedule, quota or role changes.

The exact reversible delta is in
`tests/fixtures/p02_family_isolation_candidate.json`. Unit tests pin the
base and successor digests and verify the inverse transformation.
Existing migration bytes and admission remain unchanged.

## Hosted TEST evidence

The admitted v2 route was composed on temporary relations with the exact
currently reviewed production parser functions remapped to the temporary
namespace. All HTML, request identities, dates and observations were
synthetic. There was no provider request or durable DDL.

- Fresh four-page batch: 61 verified facts, 61 saved receipts, four
  successful executions; terminal replay unchanged; local route 3.505 s.
- Stale FLOW, valid PRICE (PRICE age 5 days; FLOW age 11 days; gap 6 days):
  predecessor raises the projection rejection; candidate saves 39 exact
  PRICE facts and records 22 failed FLOW receipts and attempts. No FLOW
  published, terminal replay unchanged; local route 2.754 s.
- The test deliberately raised a success sentinel to abort the transaction.
  Independent readback is mandatory after each rehearsal.

These are synthetic runtime measurements, not live scheduler/HTTP SLO.
Missing-family failures use the existing INVALID_SCHEMA receipt
classification. A distinct stale-family failure classification, if needed,
requires separate identified contract work. Independent review NOT_PERFORMED.

## Gates still open

Register a versioned process/migration and exact runtime profile only
after independent static and CI qualification, add the reproducible
full-family runtime fixture, verify queue eligibility semantics, and
prepare a private forward/inverse package. Do not reinstall v1 or activate
production. No change of release gate or methodology is authorized.

## Repeatable CI qualification

The supplemental route runner verifies the candidate manifest and both
synthetic fixture digests; it executes fresh and stale scenarios in
separate savepoints using the same admitted v2 route setup. Parser
doubles deterministically emit fixed families and are not production
parser evidence. The two synthetic scenarios passed the isolated hosted
TEST rehearsal (success sentinel after both rollbacks). This retains
the previous 214-target regression and does not register v3.

## Reverse family qualification

The same exact candidate also has a third synthetic CI scenario. Sector
PRICE rows have a fund count of two (below the existing minimum of three),
while the original dates and FLOW rows are valid. Expected result:
28 verified facts (22 FLOW and six non-sector PRICE), 33 explicitly
failed sector PRICE targets, four successful transport executions, no
rejected PRICE facts, and terminal replay parity. The fixture asserts
these bounds without weakening projection or changing the candidate digest.
Actual PostgreSQL evidence is required before registration.

## TEST-only registration

BR-C-ETFIQ-PREPARE-03 registers the exact previously reviewed candidate
as C.ETFIQ.PREPARE.001 v3.0.0, preserving all predecessor entries and
the six-artifact deadline admission closure. The original patch manifest
is immutable historical candidate evidence. The registered SQL bytes
must match its rendered reversible delta with one exact line wrap
for the 120-character source limit, and the new exact profile digest.
The PostgreSQL runner explicitly executes the three family cases on
that registered artifact, separately preserving the v2 214-target
regression. The static gate applies the same 150 formatted LOC and
nesting limit as the v2 preparation function. No production release
authority, runtime activation, new permissions or schedule is admitted.
Production requires actual parser/queue parity and protected CD.
