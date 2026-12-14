# P01 — exact Bronze close-response decoder qualification

The decoder is an immutable, invoker, no-I/O transform. It belongs in Bronze
because the trusted finalizer validates original response bytes before capture;
Silver consumes the same verified shape without a reverse-layer dependency.
This SDLC-only profile pins exact renamed source bytes, expected fixture and
zero relation reads, writes and network calls. Reuses the existing exact
bounded-runtime gate, not a broader pure-callable allowlist. No source rights,
capture persistence, provider authentication, canonical publication or activation.
Separate functional TEST migration will install and exercise it using synthetic
input only. Independent review NOT_PERFORMED; full CI/self-review required.
