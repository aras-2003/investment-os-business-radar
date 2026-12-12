"""Exact narrow Bronze schema DDL admission for isolated TEST only."""

# Reviewed shape: no roles, grants, existing-object changes or runtime activation.
EXPECTED = """-- Shared Bronze capture storage. No source authorization or runtime grants.
CREATE TABLE investment_os_internal.br_bronze_capture_v1 (
    capture_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    source_profile text NOT NULL,
    source_url text NOT NULL,
    retrieved_at timestamptz NOT NULL,
    recorded_at timestamptz NOT NULL DEFAULT statement_timestamp(),
    media_type text NOT NULL,
    parser_version text NOT NULL,
    body bytea NOT NULL,
    body_sha256 text GENERATED ALWAYS AS (encode(sha256(body), 'hex')) STORED,
    CONSTRAINT capture_source_scope CHECK (
        source_profile = 'US_TREASURY_STATIC'
        AND source_url = 'https://home.treasury.gov/sites/default/files/interest-rates/yield.xml'
        AND media_type IN ('application/xml', 'text/xml')
        AND parser_version = '1.0.0'
        AND octet_length(body) BETWEEN 1 AND 65536
    ),
    CONSTRAINT capture_time_order CHECK (retrieved_at <= recorded_at),
    CONSTRAINT capture_content_unique UNIQUE (source_profile, body_sha256)
);
ALTER TABLE investment_os_internal.br_bronze_capture_v1 ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON investment_os_internal.br_bronze_capture_v1 FROM PUBLIC, anon, authenticated, service_role;
"""
PROFILE = "bronze_capture_schema_v1"
IDENTITY = "investment_os_internal.br_bronze_capture_v1"


def schema_profile_valid(row):
    budget = row.get("resource_budget", {})
    return (
        row.get("test_profile") == PROFILE
        and row.get("layer") == "bronze"
        and row.get("class") == "atomic"
        and row.get("type") == "SCHEMA"
        and row.get("implementation") == IDENTITY
        and row.get("status") == "PILOT_NOT_CONNECTED"
        and row.get("depends_on") == []
        and row.get("side_effects") == ["create_capture_table"]
        and isinstance(budget, dict)
        and all(budget.get(k) == 0 for k in ("relation_reads", "writes", "network_calls"))
        and type(budget.get("max_formatted_loc")) is int
        and 26 <= budget["max_formatted_loc"] <= 100
    )


def schema_paths(ledger):
    return {
        entry["path"]: entry["contract"]
        for entry in ledger["migrations"]
        if entry["contract"].get("test_profile") == PROFILE
    }


def check_schema(sql, contract):
    from pglast import parse_sql

    if not schema_profile_valid(contract):
        return ["Unqualified Bronze schema contract"]
    actual = [node.stmt for node in parse_sql(sql)]
    expected = [node.stmt for node in parse_sql(EXPECTED)]
    if actual != expected:
        return ["Bronze schema DDL differs from reviewed exact shape"]
    loc = sum(bool(line.strip()) for line in sql.splitlines())
    if loc > contract["resource_budget"]["max_formatted_loc"]:
        return ["Bronze schema LOC exceeds budget"]
    return []
