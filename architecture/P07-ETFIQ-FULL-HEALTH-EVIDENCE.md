# P07 — full health consumer qualification evidence

Exact tested head 5800f8af19c38c3993207e7083739e40c50cec4d, main b409b7d2b31ab48701a356fd716721945130520b.
Actual catalog runtime_health_v1 definition and anchored patch verified:
baseline SHA256 bcc86b3f4f182e2ef03b29f3952a67699e2908b1c01735d85ee7c85fcb34aee0;
patched SHA256 d028fe1ae3b71960aef1566f52632c7d5a29d3ca328beb97775e2b20eb2ab3c6.
PASS_P07_FULL_HEALTH_CONSUMER on hosted TEST within rollback transaction.
Both complete definitions executed with identical explicit synthetic
upstream relations and proof inputs. No private function copied into
public repo; no vault contents read, actual cron/HTTP invocation or
persistent writes. Legacy-only entire report byte-equivalent as JSONB;
all eight non-ETFIQ source entries and report-level fields identical
after event-bound valid and corrupted inputs. Valid partial reports
ATTENTION and bound date, not bogus legacy parsed date. EVIDENCE_GAP
reports DEGRADED and null date; pending execution identified by shared
registry has REQUESTED and null date, no fallback to legacy parsed date.
This is full consumer parity, with monitor proof explicitly mocked,
not another end-to-end live transport or real nine-source ingestion
test. Earlier hosted mixed-page proof and actual worker audit remain
separate evidence. No PROD/rights/scheduler change.

#148 restacked on approved scanner main: 2f3a59abb3690448e22e7775fd9a7fd14f682b8b,
37 candidate files preserved; comparison showed only 22 main changes.
Remaining exact runtime admission, actual legacy receipt trigger
exclusion, real transport/concurrency and protected CD. Independent
review NOT_PERFORMED.
