# ETFIQ release input closure (read-only)

This inventory pins the 34 admitted artifacts from the completed integrated
rehearsal and seven exact candidate implementation blobs. Run
`python3 -m scripts.etfiq_release_inputs --commit <full-sha>` against a
checked-out immutable commit. It resolves candidate identities against the
migration ledger, checks actual bytes and qualified scope, and refuses an
incomplete or changed ordered dependency closure. A changed candidate must
be explicitly reconciled with new test evidence; do not silently repin.

The reservation candidate contains a trigger and belongs to activation,
not a disabled-core install. Shared Bronze/Control upgrades must be
reconciled against the actual target catalog before any forward package.
The three private anchored routing/monitor patches and receipt trigger
cutover are additional activation artifacts, not represented by this
41-input inventory. A green result is only TEST input completeness; it
does not establish target parity, rollback, private release manifest,
protected CD admission or production authority. No executor, no grants,
no new schedule and no shared allowlist edits are introduced here.
