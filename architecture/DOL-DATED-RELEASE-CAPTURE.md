# DOL dated release capture v1

Status: candidate acquisition component; no scheduler or production write.

## Business purpose

The approved initial-claims moving average is published in the dated DOL PDF.
The national XML snapshot is an additional cross-check, not an independent
release vintage. The legacy XML comparator requires already verified dated
release observations; wiring only the XML parser cannot establish freshness.
The existing occurrence queue remains authoritative for release date, the two
expected Saturdays and ready-after; do not generate a second calendar.

## Candidate

`scripts/dol_release_capture.py` accepts an exact numbered DOL PDF URL and
explicit release date / two expected dates. It rejects redirects, wrong hosts,
mutable latest-report URLs, non-PDF content and oversized responses; local
fixtures are marked separately. Extract the first four pages with
`pdftotext -layout` (Poppler, no OCR) and require the release identity, exact
dates, initial-claims SA/NSA table, unique four-week moving-average row,
agreement with the initial-claims narrative and arithmetic change. Never
select the insured-unemployment moving-average row. A capture receipt binds
the PDF hash, size, source URL, release date and two values. No data are written.

```sh
python3 -m scripts.dol_release_capture \
  --url "$DATED_PDF_URL" \
  --release-date "$RELEASE_DATE" \
  --expected-dates "$PRIOR_SATURDAY" "$LATEST_SATURDAY"
```

All inputs originate from the existing queue. Without `--url`, the worker
derives the date-keyed official ETA archive path
`https://oui.doleta.gov/press/YYYY/MMDDYY.pdf` from the exact release date.
It validates the first four pages and extracts the unique USDL release number
within the first twelve pages. The number resolves the existing numbered
DOL archive URL; a second bounded GET independently verifies both values
and dates. Retain the numbered PDF SHA256, plus date-keyed discovery URL,
hash and byte size in the capture envelope. No speculative ID enumeration,
mutable latest-report fallback, or claim that two mirrors constitute independent
economic sources. Existing Silver receipt contract is unchanged.

Official format evidence: the ETA weekly claims archive links to dated PDF
files, whose technical notes identify the USDL release number. The separate
`DOL live source qualification` workflow performs read-only, secret-free
probes on GitHub runners; logs contain status only, no source values, bytes,
or capture hashes. It is not a runtime scheduler or production proof.

## Remaining integration and acceptance

- Qualify real bytes on TEST with Poppler and confirm page layout against
  the official release. Synthetic layout tests alone are not production proof.
- Wire bounded URL discovery and capture to the existing due occurrence and
  retry budget. Do not duplicate the scheduler or expand the approved provider
  scope. Resolve transport approval before introducing any new managed egress.
- Use the existing canonical ingestion/receipt contract after confirming its
  DOL support, not a second observations table. Require exact release-vintage
  identity, atomic two-row commit, no duplicate natural keys, idempotent replay,
  correct publication timestamp, and occurrence completion only after receipt.
- Compare XML if available; failed or missing XML is not by itself permission
  to bypass the existing dated-release source qualification policy.
- Confirm TEST consumer visibility, build a protected exact-main release
  package with rollback, then obtain actual scoped PROD evidence and verify
  the next due cycle.

No external data, PDF, private baseline, credentials, or target identifiers
are committed. Dependencies: Python standard library and local Poppler
`pdftotext`; production runtime/dependency provisioning remains unqualified.

## Edge runtime qualification candidate

The exact, non-deployable TypeScript fixture `tests/fixtures/dol_edge_pdf_candidate.ts`
uses pinned `unpdf@1.6.2`, a frozen integrity lock, bounded PDF/page/item/text
limits, positional row extraction and the same release-date, initial-claims
table, narrative and arithmetic checks as the reference. The diagnostic
compares both parsers on identical PDF bytes in memory/local temporary files.
CI records only parity and elapsed time. The fixture and lock are admitted by
exact digest; arbitrary TypeScript application code remains blocked.

Historical real-byte parity passed for 2025-12-04 and 2025-12-18 in Deno
on GitHub runners. This does not certify the hosted Supabase Edge Runtime
CPU/memory limits, actual queue dispatch, receipt binding, or production
authorization. No runtime worker, DB permissions or schedules change here.
The next qualification must exercise the same pinned source in a TEST-only
authenticated function, and bind actual trusted capture to the existing
occurrence and receipt rather than using client-provided provenance.
