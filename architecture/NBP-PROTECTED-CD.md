# NBP protected CD v1

NBP is the first executor of the [shared package CD](PACKAGE-PRODUCTION-CD.md).
The forward-only workflow is a scoped implementation of the existing
release policy, not admission of NBP or waiver of any release gate.
General release-readiness remains BLOCKED.

## Operator sequence

1. Confirm production environment: Selected branches and tags, exactly the
   branch main; owner as sole required reviewer; no admin bypass. Main active
   rulesets must require PR, quality-summary, no force push/deletion and no
   bypass actors. The workflow checks visible live configuration using the
   ordinary read-only GitHub token. Where GitHub hides bypass metadata,
   private owner review of the exact ruleset ID and updated_at is required.
   No privileged GitHub PAT is needed.
2. Run Business Radar protected package deployment (package NBP) manually on main, mode verify,
   supplying the successful exact-main CI run ID and the *inner ZIP* SHA256.
   This mode reads only GitHub; no database secret is needed or consumed.
3. Before any database credential is added, qualify the production managed
   egress boundary, resolve shared credential-bearing traffic, review the
   exact application scope, and record all private release evidence. No
   general application or Gold methodology is admitted by this workflow.
4. Only after qualification, add the following **environment** secrets
   to production, never repository-wide secrets or public files:
   BR_PROD_DB_HOST (session pooler hostname, port 5432 implicit),
   BR_PROD_DB_PASSWORD, BR_PROD_DB_CA (PEM CA certificate), and
   BR_RELEASE_EVIDENCE (shared private JSON envelope; see shared CD guide). Do not send these in chat.
   Use SSL verify-full. The username is derived from the privately reviewed
   target ref. This deployment requires the existing database owner;
   remove the temporary connection secrets after the release.
5. Owner dispatches mode deploy on exact current main. Review the verify
   job and the exact candidate. In the environment approval comment enter
   exactly NBP followed by a space, the full main SHA, a space, and the inner
   candidate SHA256. The actual approval record is checked after the gate,
   not a manual PASS input. Re-runs are rejected; start a new reviewed run.
6. The job rechecks main, CI, settings, approval, private evidence freshness,
   live egress catalog and dependency fingerprints. It applies the verified
   forward bytes in one transaction with the extra dependency fingerprint
   guard, and checks all ten installed function bodies and the preserved
   legacy entry/scheduler. No HTTP request or natural worker run is triggered.
   A successful DDL job still requires verification of the next natural
   cycle. On ambiguous outcome or failure, reconcile before any new run.
   Rollback is a separate approved corrective PR/main release.

## Private evidence schema

scope = NBP_PRODUCTION_RELEASE_V1; commit; candidate_sha256; project_ref;
reviewed_at (offset-aware ISO timestamp, max 24 hours); legacy_md5;
dependencies (exact signatures in scripts/deploy_nbp_cutover.py mapped to
reviewed definition MD5 values); reviews (all REVIEW_ITEMS keys mapped to
private, reviewed evidence references); managed_egress (the existing scoped
review evidence object); rulesets (keyed by ID, containing updated_at,
bypass_actors empty list and evidence_ref for hidden bypass metadata).
A private reference is a human review attestation, not automatic proof of
the underlying test. Do not populate synthetic PASS or fake references.
No evidence contents, connection values or raw SQL errors are logged.
No deployment is possible without valid private evidence and exact owner
approval. The initial workflow verify does not claim hidden settings verified.
