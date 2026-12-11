# Human-readable engineering standard

Readable code is a quality requirement, not a cosmetic preference.

| Area | Rule | Enforcement |
| --- | --- | --- |
| Python | Ruff canonical format, sorted imports, no unused imports | CI |
| SQL | Uppercase keywords, meaningful identifiers, explicit columns, one logical clause per line | SQL body formatter, review |
| SQL and PL/pgSQL | Four-space indentation, no tabs or minified expressions, target 100 and max 120 characters per line | Text check; documented exceptions require reviewed gate |
| SQL functions | One purpose, input/output contract, algorithm version, dependency and failure semantics | Contract gate and review |
| SQL complexity | Atomic 100 LOC, domain 200 LOC, orchestration 150 LOC, measured after formatting | SQL bootstrap check; real classification pending |
| JSON/YAML | Consistent two-space indentation; structured keys; no duplicate meaning | EditorConfig and validators |
| Documentation | Purpose first, clear sections, tables for evidence, explicit assumptions and examples | Review |
| CI results | Named gates, scope, outcome, missing evidence, release decision | Markdown job summary |

## SQL example

```sql
CREATE FUNCTION example_ratio(
    numerator numeric,
    denominator numeric
)
RETURNS numeric
LANGUAGE sql
IMMUTABLE
AS $$
    SELECT numerator / (NULLIF(denominator, 0))
$$;
```

A trivial expression may remain on one line. For complex SELECTs use descriptive CTEs,
one join per logical clause, explicit grouping and deterministic ordering wherever
order is part of the output. Never use formatting to disguise a monolith.
Keep source qualification profiles separate from arithmetic and scoring.
Do not hand-wrap a SQL literal in a way that changes its value.

Python is formatted with the pinned Ruff release. For SQL-language bodies use
pglast 7.25's AST-preserving formatter (compact lists up to column 100); the comparison ignores only outer body
indentation and blank lines at the boundary. Preserve comments. A formatter failure
is a failed gate, not permission to change semantics. SQL body checks and source
line checks are intentionally limited to the public bootstrap. PL/pgSQL canonical
formatting and semantic analysis remain unqualified; do not claim a full SQL gate.

## Public review

Reports and tests may display only sanitized metadata and synthetic fixtures.
Use Markdown tables with PASS, FAIL, BLOCKED and UNVERIFIED; do not print raw production
SQL, identifiers, private values or provider payloads. A successful CI run is not
a successful production release. The aggregate gate must reject failed or skipped
mandatory jobs.
