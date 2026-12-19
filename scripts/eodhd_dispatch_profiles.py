"""Exact IUIT-only wake and tick successor; TEST qualification, never release authority."""

BASE = "business-radar/control-plane/orchestration/"
TEST = "tests/fixtures/p01_eodhd_dispatch_parity.sql"
TEST_SHA = "2b8951694727cc1352b302a6caede209d6872f1d1f82f17d02f43e608ce61c99"
FIXTURE = "tests/fixtures/p01_eodhd_dispatch_dependencies.sql"
FIXTURE_SHA = "45558c5b92efa356cfafd732cae598046291298d1b2044aa786ae3531cae052d"


def profile(identity, function, filename, kind, category, deps, effects, budget, digest):
    return {
        "id": identity,
        "layer": "control-plane",
        "type": kind,
        "class": category,
        "implementation": "investment_os_internal." + function,
        "source": BASE + filename + ".sql",
        "depends_on": deps,
        "side_effects": effects,
        "resource_budget": {
            "max_formatted_loc": 150 if category == "orchestration" else 100,
            "relation_reads": budget[0],
            "writes": budget[1],
            "network_calls": budget[2],
        },
        "test": TEST,
        "test_sha256": TEST_SHA,
        "dependency_fixture": FIXTURE,
        "dependency_fixture_sha256": FIXTURE_SHA,
        "sha256": digest,
    }


DISPATCH_PROFILES = {
    "bounded_eodhd_plan_iuit_slot_v1": profile(
        "C.EODHD.IUITPLAN.001",
        "br_eodhd_plan_iuit_slot_v1",
        "eodhd_plan_iuit_slot_v1",
        "PLAN",
        "atomic",
        ["C.SHARED.EXECUTION.001"],
        [],
        (2, 0, 0),
        "1c4188c3ed5dbd0e1e9ea896c0593caaebded8da429cf80471ad8754e7cede8d",
    ),
    "bounded_eodhd_dispatch_iuit_v1": profile(
        "C.EODHD.IUITWAKE.001",
        "br_eodhd_dispatch_iuit_v1",
        "eodhd_dispatch_iuit_v1",
        "DISPATCH",
        "orchestration",
        [
            "C.EODHD.IUITPLAN.001",
            "B.EODHD.ROUTE.001",
            "C.SHARED.EXECUTION.001",
            "C.EODHD.CLAIM.001",
        ],
        ["enqueue_nonprivileged_wake", "append_execution"],
        (32, 2, 1),
        "fc4d91d70d0da77db152ba9cfccb9b68327848369d4c6e208b3fff0a8e225baf",
    ),
    "bounded_eodhd_reconcile_iuit_v1": profile(
        "C.EODHD.IUITRECONCILE.001",
        "br_eodhd_reconcile_iuit_v1",
        "eodhd_reconcile_iuit_v1",
        "FINALIZE",
        "orchestration",
        [
            "C.EODHD.DIRECTFINAL.001",
            "B.EODHD.DECODE.001",
            "C.EODHD.PUBLISH.001",
            "C.EODHD.RESULT.001",
            "B.EODHD.ROUTE.001",
        ],
        ["delegate_existing_silver_publication"],
        (256, 525, 0),
        "d2b05f30ab5e7482c335add41b28c0c7f2b0f908d045300d9f2fda8222a7e642",
    ),
    "bounded_control_tick_v6": profile(
        "C.SHARED.TICK.001",
        "br_control_tick_v1",
        "tick_v6",
        "TICK",
        "orchestration",
        [
            "C.SHARED.EXECUTION.001",
            "C.SHARED.DISPATCH.001",
            "C.SHARED.FINALIZE.001",
            "C.NBP.DISPATCH.001",
            "C.NBP.FINISH.001",
            "C.NBP.ROUTE.001",
            "C.BLS.DISPATCH.001",
            "C.BLS.FINISH.001",
            "C.EODHD.IUITWAKE.001",
            "C.EODHD.IUITRECONCILE.001",
            "C.EODHD.DIRECTFINAL.001",
        ],
        ["coordinate_dispatch_or_finalize", "coordinate_direct_iuit"],
        (640, 552, 2),
        "3e4b6f8e668c56b90523e93bcce734a33a73f404daae5e339a68ae474c7e2adc",
    ),
}
