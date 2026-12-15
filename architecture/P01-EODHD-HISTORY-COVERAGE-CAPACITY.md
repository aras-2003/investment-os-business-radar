# P01 — historical coverage and capacity audit

Audit date 2026-12-13. Read-only PROD inventory; temporary TEST storage only.
Scope: retained EODHD EOD responses and currently approved close/adjusted
close pairs. No source requests, quota reservations or new source rights.

## Result

| Dimension | Count |
| --- | ---: |
| Retained successful original response bodies | 81 |
| Verified original body SHA-256 | 81 |
| Bodies with approved pair and exact original receipt match | 5 |
| Bodies without approved pair | 76 |
| Approved listing pairs | 8 |
| Historical paired vintage windows | 28 |
| Approved series vintage receipts | 56 |
| Receipts passing independent exact canonical checks | 56 |
| Existing verified EODHD scoped facts | 14,122 |
| Canonical facts passing exact receipt checks | 14,122 |
| Exact original body-linked receipts (already rehearsed) | 10 |
| Exact original body-linked facts (already rehearsed) | 2,518 |
| Receipts without exact retained body | 46 |
| Facts without exact retained body | 11,604 |
| Distinct instrument/indicator/session combinations | 4,092 |

The 28 historical windows are paired by exact instrument, symbol, dates and
retrieval timestamp. The 56 receipts and 14,122 facts passed row count, exact
exchange calendar, recomputed normalized SHA-256, source/unit/currency/basis,
verified status, original retrieval and receipt availability checks. Zero open
quality exceptions or mismatched fields. This is canonical legacy integrity,
not independent market-price correctness or historical entitlement verification.

The original HTTP body audit is stricter: exact request symbol, start/end,
retrieval time, session count, claimed <= retrieved <= receipt recorded,
successful status and recomputed original payload hash, and current approval
of both series. Five candidates already passed full hosted TEST integration
in prior increments. No extra eligible body was found. All remaining bodies
are out of current publication scope, even where their hashes are valid.

| Venue | Retained | Eligible original-body candidates | Hold |
| --- | ---: | ---: | ---: |
| LSE | 4 | 3 | 1 |
| WAR | 28 | 2 | 26 |
| US | 47 | 0 | 47 |
| AS/XETRA | 2 | 0 | 2 |

Coverage by original body: 10/56 receipts, 2,518/14,122 facts (17.83%).
Three approved listings lack any exact retained body; all eight approved
listings have verified canonical price revisions. No provider request can
retroactively recreate a historical retrieval event. A later fetch must be
a separate new event, never backdated. Existing verified facts and receipts
must not be deleted or collapsed by session key while their original
lineage is missing. Distinct session combinations are not the unique revision
key; 14,122 rows are intentional point-in-time vintage storage, not duplicate
rows to purge.

## Measured capacity

Read-only PROD relation sizes, bytes (includes indexes and TOAST):

| Relation | Bytes |
| --- | ---: |
| Entire database | 122,050,227 |
| Existing retained legacy EODHD bodies table | 876,544 |
| Scoped raw facts (all providers) | 14,540,800 |
| EODHD vintage receipts | 65,536 |
| Existing shared Bronze capture table (all sources) | 860,160 |

Hosted TEST used five real eligible original payloads in temporary tables,
with shared capture column shape, unique profile/hash and PK, and historical
lineage shape with PK, unique request/indicator and foreign keys. These are
isolated storage-shape measurements, not admitted target storage.

| Metric | Bytes |
| --- | ---: |
| Original logical bodies (5) | 141,029 |
| Stored column size after compression | 37,551 |
| Capture table total relation size | 122,880 |
| Lineage table total relation size (10 links) | 49,152 |
| Total new candidate capture + lineage physical footprint | 172,032 |

All 5 staged body hashes matched; 10 links. ON COMMIT DROP temporary tables.
No persistent TEST or PROD data mutation. The measurement excludes dependency
fixture storage, additional future event receipts, WAL and future table/index
growth; small-table page overhead must not be extrapolated linearly. This
historical pilot adds about 0.172 MB (0.0344% of a decimal 500 MB limit),
before any approved cleanup. PROD size at measurement was 122.05 MB (24.41%).
Do not purge any retained body or old receipt now.

## Reproducible canonical audit

Run on the private database read-only. Report aggregate counts only.
```sql
WITH approved AS (
    SELECT g.instrument_id,g.provider_symbol,g.indicator_code,g.currency,
           c.provider,c.source_url,i.unit
    FROM investment_os_internal.eodhd_series_gate g
    JOIN public.market_source_candidates c
      ON c.candidate_id=g.candidate_id AND c.indicator_code=g.indicator_code
    JOIN public.market_indicators i ON i.indicator_code=g.indicator_code
    WHERE g.status='APPROVED'
      AND g.evidence @> '{"production_approved":true}'
      AND c.automation_status='APPROVED' AND c.access_cost_pln=0 AND i.is_enabled
      AND g.indicator_code IN (
          'DR_SCOPE_ETF_DAILY_CLOSE_RAW','DR_SCOPE_ETF_DAILY_CLOSE_ADJUSTED',
          'DR_SCOPE_PL_PRICE_CLOSE_RAW','DR_SCOPE_PL_PRICE_CLOSE_ADJ')
), checks AS (
    SELECT v.*,f.n,f.dates,f.sha,f.fields_ok,
        investment_os_internal.eodhd_expected_sessions_v1(
            v.provider_symbol,v.window_start,v.window_end) expected,
        EXISTS (
            SELECT 1 FROM investment_os_internal.eodhd_quality_exceptions x
            WHERE x.instrument_id=v.instrument_id AND x.provider_symbol=v.provider_symbol
              AND x.indicator_code=v.indicator_code AND x.status='OPEN'
              AND x.observation_date BETWEEN v.window_start AND v.window_end
        ) open_exception
    FROM investment_os_internal.eodhd_vintage_receipts v
    JOIN approved a USING(instrument_id,provider_symbol,indicator_code)
    CROSS JOIN LATERAL (
        SELECT count(*) n,array_agg(f.period_end ORDER BY f.period_end) dates,
            encode(sha256(convert_to(jsonb_agg(jsonb_build_object(
                'date',f.period_end,'value',trim_scale(f.observed_value)
            ) ORDER BY f.period_end)::text,'UTF8')),'hex') sha,
            bool_and((
                f.quality_status='VERIFIED' AND f.period_start=f.period_end
                AND f.period_type='SESSION' AND f.currency=a.currency
                AND f.unit=a.unit AND f.source_url=a.source_url
                AND f.retrieved_at=v.retrieved_at
                AND f.metadata->>'vintage_sha256'=v.content_sha256
                AND f.metadata->>'window_start'=v.window_start::text
                AND f.metadata->>'window_end'=v.window_end::text
                AND f.metadata->>'vintage_revision'=v.revision_number::text
                AND f.metadata->>'ingestion_contract'='eodhd_full_vintage_v1'
                AND f.basis=CASE WHEN v.indicator_code IN (
                    'DR_SCOPE_ETF_DAILY_CLOSE_ADJUSTED','DR_SCOPE_PL_PRICE_CLOSE_ADJ')
                    THEN 'DIVIDEND_SPLIT_ADJUSTED_CLOSE' ELSE 'RAW_CLOSE' END
                AND f.observed_value>0
            ) IS TRUE) fields_ok
        FROM public.decision_radar_scoped_raw_facts f
        WHERE f.instrument_id=v.instrument_id AND f.indicator_code=v.indicator_code
          AND f.source_series_code=v.provider_symbol AND f.source_provider=a.provider
          AND f.revision_number=v.revision_number
    ) f
), pass AS (
    SELECT *, (n=session_count AND dates=expected AND sha=content_sha256
        AND fields_ok AND NOT open_exception AND retrieved_at<=recorded_at
        AND recorded_at<=statement_timestamp()) IS TRUE ok
    FROM checks
)
SELECT count(*) receipts,sum(session_count) receipt_values,sum(n) matched_rows,
    count(*) FILTER(WHERE ok) receipts_pass,sum(n) FILTER(WHERE ok) values_pass,
    count(*) FILTER(WHERE n<>session_count) bad_count,
    count(*) FILTER(WHERE dates IS DISTINCT FROM expected) bad_calendar,
    count(*) FILTER(WHERE sha IS DISTINCT FROM content_sha256) bad_digest,
    count(*) FILTER(WHERE fields_ok IS DISTINCT FROM true) bad_fields,
    count(*) FILTER(WHERE open_exception) open_exception,
    count(*) FILTER(WHERE retrieved_at>recorded_at) bad_pit
FROM pass;
```

## Next gate

P01 historical inventory is complete for currently retained EODHD EOD
responses. All five eligible windows have prior actual isolated TEST proof.
Do not grow the candidate with more publication scopes. P07 owns shared
admission and trusted current retrieval; fresh actual durable acceptance,
CI and protected CD remain open. No legacy cleanup until independent
readback, retention authorization and explicit migration/rollback plan.
