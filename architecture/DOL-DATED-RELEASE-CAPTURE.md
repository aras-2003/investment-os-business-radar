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

All inputs originate from approved source discovery and the existing queue.
The PDF archive URL must be resolved from an official dated release or archive
listing; no speculative ID enumeration, and no substituting the mutable
`/ui/data.pdf` link. Automated archive discovery is not implemented here.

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
