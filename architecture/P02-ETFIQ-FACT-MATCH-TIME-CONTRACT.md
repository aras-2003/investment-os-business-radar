# P02 fact identity timestamp contract — TEST only

Input P02 7762a917dd7e7b76bccb5a45e4c928ae31ddd7eb. Source-local defect in non-admitted
fact_matches_v1: unqualified JSON timestamp parsing depends on session
TimeZone despite IMMUTABLE declaration. Actual hosted PostgreSQL
reproduction with the same fact and cutoff:
UTC ambiguous=true, America/New_York ambiguous=false,
negative infinity retrieval=true. Not a claim that existing canonical
typed rows contain such timestamps.

Change: require finite typed cutoff and ISO date/time string with
explicit offset or Z before conversion; reject implicit/relative,
missing, empty and infinite retrieval times. Invalid calendar dates
fail closed via data exception. Preserve exact identity, numeric value,
metadata and publication/quality comparisons and existing function ACL.
No caller or signature changes, no clock reading or new effects.
No shared profile qualification by implication.

Hosted isolated rollback: PASS_P02_FACT_MATCH_TIME_CONTRACT,
60 checks across UTC, America/New_York, Europe/Warsaw, plus
anon/service_role EXECUTE denial. Typed timestamptz serialization,
equivalent offset formats and exact microsecond boundaries preserve
valid matching; invalid cases and changed identity reject.
First generated harness failed syntax (JS replacement of regex anchor);
corrected generation and reran exact source/fixture PASS.
Independent cleanup readback: zero temporary helper functions/tables.

Reproduce in isolated PostgreSQL transaction: replace
investment_os_internal. with pg_temp. in exact application source,
load tests/fixtures/etfiq_fact_match_time_contract.sql, rollback.
New source must receive full writer/end-to-end requalification and
exact CI before admission. Previous integrated and contention evidence
remains historical. No claim of production state, live source calls,
new rights, shared schema/runtime/CI changes or deployment.
Independent review NOT_PERFORMED.

## Integrated requalification after correction

PASS_P02_CANONICAL_FACT_TIME_END_TO_END on actual hosted isolated
PostgreSQL TEST, exact P02 72131163d10c13c0262db9505692c7053efb4a0b, main
8b5d2b67eadfeb37962b73c735425b988c7cdbd1, P07
aef79766249249c8d24f25e94431466e38586c9c.

All six P02 application SQL paths loaded directly, including corrected
fact match and canonical prepare/bind paths; no duplicate fixture
definitions. Four admitted read validators from main, exact patched
tick, full audit/health, actual read-only catalog parser, queue,
slot, validity, attempt, classifiers and DR04/05 definitions.
Independent helper savepoint: 60 checks, three timezones. Previous
six-case cutoff suite rerun unchanged: empty/partial pending,
full/FLOW gap/PRICE gap/mixed delayed SPY503. Terminal facts
61/39/28/60, valid bindings 61/61 each, Gold, PIT, corruption,
rollback and replay assertions PASS. Mixed DR04 score not asserted.
Same synthetic HTTP/empty unrelated dependencies/readiness mocks
as prior isolated regressions. Independent cleanup: zero temp
tables/functions/durable ETFIQ captures. No actual provider call,
durable deployment, or new two-session contention proof.
Exact code CI 49186663450 in progress at readback. P02/P07 branches
still require serial admission and synchronization to latest main.
