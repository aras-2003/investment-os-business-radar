# Treasury hosted TEST transport and capture diagnostic

Reuse the DOL expiring probe pattern: gateway JWT verification stays on,
fixed TEST project binding, separately generated short-lived token digest.
No privileged API key, arbitrary source URL, runtime grant or new schedule.
The TEST operator invokes once using the public legacy anon JWT plus the
ephemeral token, then expires the deployed configuration. Per-isolate
replay guard is not durable claim authorization.

The function fetches the exact static nominal XML over HTTPS, denies
redirects, uses a total 15-second abort signal and a 64 KiB bounded stream.
It returns source identity, actual capture time, digest and original bytes
as base64 to the authorized TEST operator only. The operator binds the
response to the exact request ID, verifies status, source, digest, body
size and UTC parser output, and inserts into the already installed private
Bronze table. No API-client access to that table, no privileged DB credential
in Edge or pg_net, no canonical facts or production changes. Raw response
may reside transiently in the TEST pg_net response table; remove only the
exact diagnostic response after verification. Never print or commit it.

This tests hosted transport and a real committed capture, not scheduled
worker authority, durable dispatch or production qualification. A separate
reviewed production runtime admission remains required.
