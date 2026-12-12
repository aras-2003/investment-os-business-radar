# Treasury real-source Bronze integration

One dedicated credential-free, path-triggered PR qualification, not a new
scheduler or deployment workflow. The runner performs a single direct TLS
GET to the fixed nominal static source, rejects redirects, bounds response
bytes to 64 KiB, and uses the exact digest-bound parser and shared capture
DDL from the registered migration ledger. In a network-isolated disposable
PostgreSQL database it parses, commits a capture, replays the same content
and checks persisted digest/readback in a separate session. The container
is removed even on failure. No real body, observation values, credentials,
or private endpoints are logged, uploaded or committed.

The SQL test runs under the disposable database owner, not the eventual
worker identity. GitHub-hosted direct HTTPS does not prove connectivity
from Supabase Edge. This is a real-source integration gate, not authority to
deploy the runner or connect production credentials. Existing eight gates
and their offline integration remain unchanged. No automatic retries or
additional schedules. Actual target caller/claim, source authorization,
bounded attempt and least-privilege storage integration remain separate.

Skills Factory catalog inspected; no matching low-level database/worker
implementation capability in the exposed catalog. Existing repository
contracts and Supabase skill govern this work.
