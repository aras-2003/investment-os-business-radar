# P07 G2 — reuse read-only scope and explicit cutoff

Exact tested head f3d335064c735759df8e7d6a79b9b7771ec9aef5, main 8273b85df1bf56aac5010c360743bde58603c40d.
Reused the exact read proof pair proposed in #150/#151. The trusted
capture now delegates batch scope validation (98 to 72 raw LOC).
Page transport proof receives explicit finite as-of; batch receipt
validator delegates transport identity and removes redundant joins;
attempt cutoff is acquired after locks, not before waiting.

Hosted isolated TEST PASS_P07_EXPLICIT_CUTOFF_BATCH_REGRESSION:
all five previous synthetic scenarios 61/61 original dispositions.
Verified 61 resolved/0 attempts/4 events; partial 38/23/4; expired
0/61/0; mixed 60/1/3; skipped 0/0/0. Zero archives, prior rollback
and replay assertions preserved. Actual parser, queue, slot, global
validity and attempt identity definitions rebound to temp dependencies.
No live HTTP or durable writes.

#150/#151 corrected runner formatting only; CI 49178460205 and
49178469345 both 8/8 PASS. Await exact owner SDLC qualification
approval; #148 still unqualified runtime. No production authorization.
Independent review NOT_PERFORMED.
