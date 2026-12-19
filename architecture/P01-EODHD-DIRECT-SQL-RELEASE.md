# P01 — inactive direct SQL release

`EODHD_DIRECT_SQL` is a protected, forward-only installation package for the
seven TEST-qualified SQL artifacts (eight new functions). No shared tick
replacement, wake configuration, route authorization, Edge deployment, provider
call or scheduler modification is included.

The exact main commit and source digests bind the package. Before any commit the
executor requires the existing protected owner approval, private target evidence,
no P01 route/configuration or execution history, and the unchanged stage, claim
bridge, private schema, shared tick and cron fingerprints. The transaction locks
the existing shared scheduler scope and touched relations. New private helpers
are not executable by API roles, and only the two submission functions grant
service-role execution. Existing permissions are not changed.

On the authorized target, forward rollback and forward-plus-inverse rollback
must produce the same installed receipt before a separately re-authorized
commit, followed by exact installed readback. The inverse drops only the eight
new functions without CASCADE; a committed recovery requires a separate reviewed
protected package. No automatic retry follows an uncertain commit.

Hosted TEST rehearsal on 2026-12-19: HOSTED_INVERSE_PASS. The five previously
qualified functions were removed and restored only inside a rollback transaction;
the three new helpers were installed, checked, and inverted. The prior execution
and Silver result were retained, no route/wake configuration was present, and
existing dependency fingerprints remained unchanged. This does not constitute
a live EODHD cycle or a PROD installation. The tested Edge worker upgrade is
a separate subsequent protected package; shared tick v6 and route activation
remain separate owner decisions.
