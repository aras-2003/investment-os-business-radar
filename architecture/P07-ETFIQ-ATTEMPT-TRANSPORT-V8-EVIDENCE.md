# P07 — focused terminal transport failure attempt rehearsal (TEST only)

Hosted PASS_P07_ATTEMPT_TRANSPORT_FAILURE_V8, 2026-12-14.
Baseline main b53614e06b8ebc736a69b008c6052274baf5227b; candidate 88b1a1aacb5d4cc428c0ace48c446487aaf366a8.
Exact existing attempt function source SHA256
5e48faab57742663e19de26e1e6f90697e5fd149772db4cf157f6891a2018e4b.
Actual hosted TEST catalog definitions (before remapping):
- public.decision_radar_warsaw_slot_v1(timestamptz,text):
  1476bee741c24d7314b3af983507b2b03a10f1167c29472299d80ca03e8caf52
- radar_runtime.bind_attempt_archive_identity_v1():
  a2e2f82c962f35353d44930abfed64032db308fce6c3d01654d4d26b8fa0b3a8

Reproduce in a fresh disposable private namespace and transaction: exact
capture schemas v1–v8, execution schemas v1–v4, retrieval event schema and
ETFIQ terminal guard from baseline; canonical read and settlement proof
dependency fixtures and admitted page transport proof. Rebind schema
references to the isolated namespace. Load the new synthetic attempt
dependency fixture, the two catalog definitions (verify digests, append
statement terminators if needed), attach the existing archive identity
trigger to the synthetic attempt relation only, then exact candidate
attempt function and focused parity fixture. Roll back and confirm namespace
absence. Never execute fixtures directly in shared public schemas.

Synthetic receipts and queue output; reconstructed deployed attempt PK/FKs
and binding CHECK, actual slot function and trigger, actual v8/v4 and page
transport proof. One valid terminal-failure attempt, exact replay, forged
digest, same-slot conflicting receipt, manual attempt conflict and retry-wait
rejected; private ACL, zero archives and retrieval events. All rolled back;
independent namespace absence verified. Historical full queue proof is
separate. No persistent installation, live HTTP, source authority change,
or new concurrent-session claim. Formal runtime profile, actual route and
full integrated retry/concurrency tests remain open. No PROD authorization.
Independent review NOT_PERFORMED.
