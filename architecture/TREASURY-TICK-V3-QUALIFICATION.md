# Treasury caller v3 — TEST-only regression qualification

Both Treasury v3 and Gold are installed on PROD. The shared tick still uses v2.
This draft performs an independent, isolated CI regression of the exact one-call
successor (v4 baseline SHA256 d3b256f41cbbec40f6ab19167a46608c24cd2bfa8a3b05eec0758a1353c50bd2;
successor SHA256 5b52577b33745e49e144c9dc1754396583988f44f649f302284d7ea37cabad8d).
Run the existing NBP and BLS suites unchanged first, then again with the successor
in a separate rollback transaction. Each suite uses its own actual source
functions, mock transport and the other source double; not a live integrated
three-route test. Treasury event-to-Gold and v3 receipt qualification already
exist in the admitted runner. No shared SQL, migration IDs, workflow authorization,
scheduler, production credentials or source rights are changed. P07 must admit
the exact shared successor, reconcile current main and prepare separately
approved protected activation. CI is the qualification gate; no production
activation or independent review is claimed.
