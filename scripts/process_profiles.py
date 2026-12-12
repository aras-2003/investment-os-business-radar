"""Shared admission profiles; only registered, versioned artifacts qualify."""

PURE_PLPGSQL = "pure_plpgsql_v1"
PURE_SQL = "pure_sql_atom_v1"


def plpgsql_paths(ledger):
    """Include historical snapshots so version upgrades preserve prior checks."""
    return {
        entry["path"]: entry["contract"]
        for entry in ledger["migrations"]
        if entry["contract"].get("test_profile") == PURE_PLPGSQL
    }


def pure_profile_valid(row):
    """A pure profile is not transport, persistence, or production authorization."""
    profile = row.get("test_profile")
    classes = {
        PURE_SQL: {"atomic"},
        PURE_PLPGSQL: {"atomic", "domain"},
    }
    budget = row.get("resource_budget")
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
    )
