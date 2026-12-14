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
