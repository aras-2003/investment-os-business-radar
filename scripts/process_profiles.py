"""Shared admission profiles; only registered, versioned artifacts qualify."""

if __package__:
    from scripts.check_control_claim import claim_paths
    from scripts.check_control_runtime import runtime_paths
else:
    from check_control_claim import claim_paths
    from check_control_runtime import runtime_paths

PURE_PLPGSQL = "pure_plpgsql_v1"
PURE_SQL = "pure_sql_atom_v1"
PURE_BATCH = "pure_jsonb_batch_v1"


def plpgsql_paths(ledger):
    """Include historical snapshots so version upgrades preserve prior checks."""
    return {
        entry["path"]: entry["contract"]
        for entry in ledger["migrations"]
        if entry["contract"].get("test_profile") in {PURE_PLPGSQL, PURE_BATCH}
    }


def pure_profile_valid(row):
    """A pure profile is not transport, persistence, or production authorization."""
    profile = row.get("test_profile")
    classes = {
        PURE_SQL: {"atomic"},
        PURE_PLPGSQL: {"atomic", "domain"},
        PURE_BATCH: {"atomic", "domain"},
    }
    budget = row.get("resource_budget")
    dependencies = row.get("dependency_calls")
    batch_valid = (
        profile == PURE_BATCH
        and isinstance(dependencies, dict)
        and isinstance(row.get("depends_on"), list)
        and all(isinstance(dep, str) for dep in row["depends_on"])
        and set(dependencies) == set(row["depends_on"])
        and all(isinstance(value, str) for value in dependencies.values())
        and row.get("layer") in {"bronze", "silver"}
        and row.get("type") == "TRANSFORM"
    )
    return (
        isinstance(profile, str)
        and profile in classes
        and isinstance(row.get("class"), str)
        and row["class"] in classes[profile]
        and row.get("side_effects") == []
        and isinstance(budget, dict)
        and all(budget.get(k) == 0 for k in ("relation_reads", "writes", "network_calls"))
        and row.get("status") == "PILOT_NOT_CONNECTED"
        and (profile != PURE_PLPGSQL or row.get("depends_on") == [])
        and (profile != PURE_BATCH or batch_valid)
    )


BOUNDED_APPEND = "bounded_canonical_append_v1"


def append_paths(ledger):
    return {
        entry["path"]: entry["contract"]
        for entry in ledger["migrations"]
        if entry["contract"].get("test_profile") == BOUNDED_APPEND
    }


def append_profile_valid(row):
    budget = row.get("resource_budget", {})
    fixture = row.get("dependency_fixture")
    return (
        row.get("test_profile") == BOUNDED_APPEND
        and row.get("layer") == "silver"
        and row.get("class") == "domain"
        and row.get("status") == "PILOT_NOT_CONNECTED"
        and row.get("side_effects") == ["append_observations", "append_receipt"]
        and isinstance(budget, dict)
        and budget.get("network_calls") == 0
        and type(budget.get("writes")) is int
        and 1 <= budget["writes"] <= 3
        and type(budget.get("relation_reads")) is int
        and 1 <= budget["relation_reads"] <= 30
        and isinstance(fixture, str)
        and fixture.startswith("tests/fixtures/")
        and fixture.endswith(".sql")
        and "/" not in fixture.removeprefix("tests/fixtures/")
        and fixture not in {row.get("test"), row.get("source")}
        and isinstance(row.get("dependency_fixture_sha256"), str)
        and len(row["dependency_fixture_sha256"]) == 64
    )


def procedural_paths(ledger):
    return (
        plpgsql_paths(ledger) | append_paths(ledger) | claim_paths(ledger) | runtime_paths(ledger)
    )


def dependency_fixtures(ledger):
    return {contract["dependency_fixture"] for contract in append_paths(ledger).values()} | {
        c["dependency_fixture"] for c in runtime_paths(ledger).values() if "dependency_fixture" in c
    }
