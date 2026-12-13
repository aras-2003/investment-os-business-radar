"""Exact bounded runtime profiles for reviewed source and Control Plane artifacts."""

import hashlib

# Exact reviewed artifact and effect contracts; no generic network/SQL admission.
PROFILES = {
    "bounded_bls_scope_v1": {
        "id": "C.BLS.SCOPE.001",
        "layer": "control-plane",
        "type": "PLAN",
        "class": "orchestration",
        "implementation": "investment_os_internal.br_control_select_bls_scope_v1",
        "source": "business-radar/control-plane/orchestration/select_bls_scope_v1.sql",
        "depends_on": [
            "C.SHARED.EXECUTION.001"
        ],
        "side_effects": [],
        "resource_budget": {
            "max_formatted_loc": 100,
            "relation_reads": 8,
            "writes": 0,
            "network_calls": 0
        },
        "test": "tests/fixtures/control_bls_single_parity.sql",
        "sha256": "29f6b82ae6dcada68ee520fc5e8f0761c86f90fcaaa11c5dae3d176228461022"
    },
    "bounded_bls_dispatch_v1": {
        "id": "C.BLS.DISPATCH.001",
        "layer": "control-plane",
        "type": "DISPATCH",
        "class": "orchestration",
        "implementation": "investment_os_internal.br_control_dispatch_bls_single_v1",
        "source": "business-radar/control-plane/orchestration/dispatch_bls_single_v1.sql",
        "depends_on": [
            "C.BLS.SCOPE.001",
            "C.SHARED.EXECUTION.001",
            "B.BLS.REQUEST.001"
        ],
        "side_effects": [
            "enqueue_execution",
            "reserve_execution"
        ],
        "resource_budget": {
            "max_formatted_loc": 150,
            "relation_reads": 20,
            "writes": 2,
            "network_calls": 1
        },
        "test": "tests/fixtures/control_bls_single_parity.sql",
        "sha256": "17dbf7cdc5a3b5ce30543a850353a800c8c33c756d0f48054fe3b352a28eeafd"
    },
    "bounded_bls_response_v1": {
        "id": "C.BLS.RESPONSE.001",
        "layer": "control-plane",
        "type": "VALIDATE",
        "class": "orchestration",
        "implementation": "investment_os_internal.br_control_read_bls_single_v1",
        "source": "business-radar/control-plane/orchestration/read_bls_single_v1.sql",
        "depends_on": [
            "C.BLS.SCOPE.001",
            "C.BLS.DISPATCH.001",
            "C.SHARED.EXECUTION.001"
        ],
        "side_effects": [],
        "resource_budget": {
            "max_formatted_loc": 100,
            "relation_reads": 12,
            "writes": 0,
            "network_calls": 0
        },
        "test": "tests/fixtures/control_bls_single_parity.sql",
        "sha256": "e947db10ab989a6c8a26175817dd6e12b0b822d4c6cbc44bc1c7b6a643c861e7"
    },
    "bounded_bls_current_capture_v1": {
        "id": "B.BLS.CAPTURE.001",
        "layer": "bronze",
        "type": "CAPTURE",
        "class": "atomic",
        "implementation": "investment_os_internal.br_bronze_bls_capture_current_v1",
        "source": "business-radar/bronze/bls/capture_current_v1.sql",
        "depends_on": ["B.BLS.PARSE.001", "B.SHARED.CAPTURE.001"],
        "side_effects": ["append_bronze_capture"],
        "resource_budget": {
            "max_formatted_loc": 100,
            "relation_reads": 2,
            "writes": 1,
            "network_calls": 0,
        },
        "test": "tests/fixtures/bls_current_capture_parity.sql",
        "sha256": "74edea4cdb92e05ed717deb9a71db849bb6afefe2a3b4e85dd6b04ec7bdfc61b",
    },
    "bounded_control_tick_v3": {
        "id": "C.SHARED.TICK.001",
        "layer": "control-plane",
        "type": "TICK",
        "class": "orchestration",
        "implementation": "investment_os_internal.br_control_tick_v1",
        "source": "business-radar/control-plane/orchestration/tick_v3.sql",
        "depends_on": [
            "C.SHARED.EXECUTION.001",
            "C.SHARED.DISPATCH.001",
            "C.SHARED.FINALIZE.001",
            "C.NBP.DISPATCH.001",
            "C.NBP.FINISH.001",
            "C.NBP.ROUTE.001",
        ],
        "side_effects": ["coordinate_dispatch_or_finalize"],
        "resource_budget": {
            "max_formatted_loc": 150,
            "relation_reads": 211,
            "writes": 15,
            "network_calls": 2,
        },
        "test": "tests/fixtures/control_tick_pending_transport_parity.sql",
        "sha256": "245010176e8483d66989b1f52a30c941341761821205315bbb03cc3728e8bd59",
    },
    "bounded_control_tick_v2": {
        "id": "C.SHARED.TICK.001",
        "layer": "control-plane",
        "type": "TICK",
        "class": "orchestration",
        "implementation": "investment_os_internal.br_control_tick_v1",
        "source": "business-radar/control-plane/orchestration/tick_v2.sql",
        "depends_on": [
            "C.SHARED.EXECUTION.001",
            "C.SHARED.DISPATCH.001",
            "C.SHARED.FINALIZE.001",
            "C.NBP.DISPATCH.001",
            "C.NBP.FINISH.001",
            "C.NBP.ROUTE.001",
        ],
        "side_effects": ["coordinate_dispatch_or_finalize"],
        "resource_budget": {
            "max_formatted_loc": 150,
            "relation_reads": 210,
            "writes": 15,
            "network_calls": 2,
        },
        "test": "tests/fixtures/control_tick_two_routes_parity.sql",
        "sha256": "e7c2cc4cf44d1892ab49a7ad57d933fa0396af88d24a329555efdb71539dd8de",
    },
    "bounded_nbp_receipt_bind_v1": {
        "id": "C.NBP.RECEIPT.001",
        "layer": "control-plane",
        "type": "RECEIPT",
        "class": "atomic",
        "implementation": "investment_os_internal.br_nbp_bind_pair_receipt_v1",
        "source": "business-radar/control-plane/audit/bind_nbp_pair_receipt_v1.sql",
        "depends_on": ["C.NBP.RESPONSE.001", "B.NBP.PARSE.001", "B.NBP.CAPTURE.001"],
        "side_effects": ["bind_success_receipt"],
        "resource_budget": {
            "max_formatted_loc": 100,
            "relation_reads": 20,
            "writes": 0,
            "network_calls": 0,
        },
        "test": "tests/fixtures/nbp_daily_lifecycle_parity.sql",
        "dependency_fixture": "tests/fixtures/nbp_daily_lifecycle_dependencies.sql.in",
        "dependency_fixture_sha256": "286b6bc36a651717d03e821214502bdb49aa8226e2bd4321459634e204987020",
        "sha256": "54e61f3d6d97a77cd184a92cf3e6239c9ad79e82a47e51b0485465e57974c235",
    },
    "bounded_nbp_failure_bind_v1": {
        "id": "C.NBP.FAILURE.001",
        "layer": "control-plane",
        "type": "RECEIPT",
        "class": "atomic",
        "implementation": "investment_os_internal.br_nbp_bind_pair_failure_v1",
        "source": "business-radar/control-plane/audit/bind_nbp_pair_failure_v1.sql",
        "depends_on": ["C.NBP.RESPONSE.001"],
        "side_effects": ["bind_failure_receipt"],
        "resource_budget": {
            "max_formatted_loc": 100,
            "relation_reads": 15,
            "writes": 0,
            "network_calls": 0,
        },
        "test": "tests/fixtures/nbp_daily_failure_parity.sql",
        "sha256": "bc1416a50357b0a03c54dd21c5f10586cbd81d65bfe7809cb650e85fd3ebef50",
    },
    "bounded_nbp_pair_finalize_v1": {
        "id": "C.NBP.FINALIZE.001",
        "layer": "control-plane",
        "type": "FINALIZE",
        "class": "orchestration",
        "implementation": "investment_os_internal.br_control_finalize_nbp_pair_v1",
        "source": "business-radar/control-plane/orchestration/finalize_nbp_pair_v1.sql",
        "depends_on": ["C.NBP.RESPONSE.001", "B.NBP.CAPTURE.001", "C.NBP.RECEIPT.001"],
        "side_effects": [
            "append_bronze_capture",
            "append_observations",
            "append_receipt",
            "finalize_execution",
        ],
        "resource_budget": {
            "max_formatted_loc": 150,
            "relation_reads": 180,
            "writes": 15,
            "network_calls": 0,
        },
        "test": "tests/fixtures/nbp_daily_lifecycle_parity.sql",
        "sha256": "202df5d6c11e9249cb1f80a34f9859d589e581cc6522a954c15eb11ec982c112",
    },
    "bounded_nbp_pair_finish_v1": {
        "id": "C.NBP.FINISH.001",
        "layer": "control-plane",
        "type": "FINALIZE",
        "class": "orchestration",
        "implementation": "investment_os_internal.br_control_finish_nbp_pair_v1",
        "source": "business-radar/control-plane/orchestration/finish_nbp_pair_v1.sql",
        "depends_on": ["C.NBP.FINALIZE.001", "C.NBP.FAILURE.001"],
        "side_effects": [
            "coordinate_finalize",
            "append_failure_receipt",
            "append_occurrence_attempt",
            "finalize_execution",
        ],
        "resource_budget": {
            "max_formatted_loc": 150,
            "relation_reads": 200,
            "writes": 15,
            "network_calls": 0,
        },
        "test": "tests/fixtures/nbp_daily_failure_parity.sql",
        "sha256": "55738254e8d7e8fcba9439dac36f81b2cf7b1f54c8e05ac9583da0265336dab9",
    },
    "bounded_nbp_receipt_route_v1": {
        "id": "C.NBP.ROUTE.001",
        "layer": "control-plane",
        "type": "ROUTE",
        "class": "atomic",
        "implementation": "public.decision_radar_ingestion_receipts",
        "source": "business-radar/control-plane/audit/route_nbp_pair_receipts_v1.sql",
        "depends_on": ["C.NBP.RECEIPT.001", "C.NBP.FAILURE.001"],
        "side_effects": ["route_receipt_triggers"],
        "resource_budget": {
            "max_formatted_loc": 100,
            "relation_reads": 2,
            "writes": 0,
            "network_calls": 0,
        },
        "test": "tests/fixtures/nbp_daily_receipt_route_parity.sql",
        "sha256": "98c3b204ceb52b001d0b89e61b1c894057f80ad8b94e25006c59cf97edef2228",
    },
    "bounded_control_nbp_dispatch_v1": {
        "id": "C.NBP.DISPATCH.001",
        "layer": "control-plane",
        "type": "DISPATCH",
        "class": "orchestration",
        "implementation": "investment_os_internal.br_control_dispatch_nbp_pair_v1",
        "source": "business-radar/control-plane/orchestration/dispatch_nbp_pair_v1.sql",
        "depends_on": ["C.SHARED.EXECUTION.001", "B.NBP.CAPTURE.001"],
        "side_effects": ["enqueue_execution_pair", "reserve_execution"],
        "resource_budget": {
            "max_formatted_loc": 150,
            "relation_reads": 9,
            "writes": 3,
            "network_calls": 2,
        },
        "test": "tests/fixtures/control_nbp_dispatch_test.sql",
        "dependency_fixture": "tests/fixtures/control_nbp_dispatch_mock.sql",
        "dependency_fixture_sha256": "a07c23749e3c4c565ce49c13496ff0029f9032d6fe93b4ebd66fdac708efaba3",
        "sha256": "7a88884e7371a32ae154454123d73ad2fa8afb9292c1d230333d029004536cef",
    },
    "bounded_control_nbp_response_v1": {
        "id": "C.NBP.RESPONSE.001",
        "layer": "control-plane",
        "type": "VALIDATE",
        "class": "orchestration",
        "implementation": "investment_os_internal.br_control_read_nbp_pair_v1",
        "source": "business-radar/control-plane/orchestration/read_nbp_pair_v1.sql",
        "depends_on": ["C.SHARED.EXECUTION.001", "C.NBP.DISPATCH.001"],
        "side_effects": [],
        "resource_budget": {
            "max_formatted_loc": 150,
            "relation_reads": 7,
            "writes": 0,
            "network_calls": 0,
        },
        "test": "tests/fixtures/control_nbp_read_pair_test.sql",
        "sha256": "c31920501ada7eb895b8613ab1a40440be7465df26122226257dc3ae286cb312",
    },
    "bounded_nbp_daily_parser_v1": {
        "id": "B.NBP.PARSE.001",
        "layer": "bronze",
        "type": "TRANSFORM",
        "class": "domain",
        "implementation": "investment_os_internal.br_nbp_parse_daily_pair_v1",
        "source": "business-radar/bronze/nbp/parse_daily_pair_v1.sql",
        "depends_on": [],
        "side_effects": [],
        "resource_budget": {
            "max_formatted_loc": 150,
            "relation_reads": 0,
            "writes": 0,
            "network_calls": 0,
        },
        "test": "tests/fixtures/nbp_daily_parser_parity.sql",
        "sha256": "2fcdcfaf45137b7090b54fa656e6d70e500f5589296c7d7ab10ce522c8fbf736",
    },
    "bounded_nbp_daily_capture_v1": {
        "id": "B.NBP.CAPTURE.001",
        "layer": "bronze",
        "type": "CAPTURE",
        "class": "atomic",
        "implementation": "investment_os_internal.br_bronze_nbp_capture_daily_pair_v1",
        "source": "business-radar/bronze/nbp/capture_daily_pair_v1.sql",
        "depends_on": ["B.NBP.PARSE.001", "B.SHARED.CAPTURE.001"],
        "side_effects": ["append_bronze_capture"],
        "resource_budget": {
            "max_formatted_loc": 100,
            "relation_reads": 2,
            "writes": 1,
            "network_calls": 0,
        },
        "test": "tests/fixtures/nbp_daily_capture_parity.sql",
        "sha256": "4a306bf334389c1271adaa6c93aaa336c1db6a03f1131a458b3cf8cf98354e11",
    },
    "bounded_bls_current_parser_v1": {
        "id": "B.BLS.PARSE.001",
        "layer": "bronze",
        "type": "TRANSFORM",
        "class": "domain",
        "implementation": "investment_os_internal.br_bronze_bls_parse_current_v1",
        "source": "business-radar/bronze/bls/parse_current_v1.sql",
        "depends_on": [],
        "side_effects": [],
        "resource_budget": {
            "max_formatted_loc": 150,
            "relation_reads": 0,
            "writes": 0,
            "network_calls": 0,
        },
        "test": "tests/fixtures/bls_current_parser_parity.sql",
        "sha256": "6f2979f6bb1831f143e7d37dac747726fbf89e5d084859016bc93099e7f62972",
    },
    "bounded_bronze_capture_v1": {
        "id": "B.TREASURY.CAPTURE.001",
        "layer": "bronze",
        "type": "CAPTURE",
        "class": "atomic",
        "implementation": "investment_os_internal.br_bronze_treasury_capture_snapshot_v1",
        "source": "business-radar/bronze/treasury/capture_snapshot_v1.sql",
        "depends_on": ["B.TREASURY.PARSE.001", "B.SHARED.CAPTURE.001"],
        "side_effects": ["append_bronze_capture"],
        "resource_budget": {
            "max_formatted_loc": 100,
            "relation_reads": 1,
            "writes": 1,
            "network_calls": 0,
        },
        "sha256": "711a8bab5f6c016bebd8f61c56f1e300e2d15db169dc91383ed6867d484bf093",
    },
    "bounded_control_dispatch_v1": {
        "id": "C.SHARED.DISPATCH.001",
        "layer": "control-plane",
        "type": "DISPATCH",
        "class": "orchestration",
        "implementation": "investment_os_internal.br_control_dispatch_execution_v1",
        "source": "business-radar/control-plane/orchestration/dispatch_execution_v1.sql",
        "depends_on": [
            "C.SHARED.PLAN.001",
            "C.SHARED.EXECUTION.001",
            "C.SHARED.CLAIM.001",
            "B.TREASURY.CAPTURE.001",
        ],
        "side_effects": ["enqueue_execution", "reserve_execution"],
        "resource_budget": {
            "max_formatted_loc": 150,
            "relation_reads": 3,
            "writes": 2,
            "network_calls": 1,
        },
        "dependency_fixture": "tests/fixtures/control_dispatch_dependencies.sql",
        "dependency_fixture_sha256": "c72210b2b50e926d2331748e195f053636a30a82868af5453b7b61612ec9d21f",
        "sha256": "6a968d57fe9bcdb485259951ac8c27997f6ff67066ab4404fea9ce4d46ffa0ff",
    },
    "bounded_control_finalize_v1": {
        "id": "C.SHARED.FINALIZE.001",
        "layer": "control-plane",
        "type": "FINALIZE",
        "class": "orchestration",
        "implementation": "investment_os_internal.br_control_finalize_execution_v1",
        "source": "business-radar/control-plane/orchestration/finalize_execution_v1.sql",
        "depends_on": [
            "C.SHARED.EXECUTION.001",
            "C.SHARED.CLAIM.001",
            "C.SHARED.DISPATCH.001",
            "B.TREASURY.CAPTURE.001",
        ],
        "side_effects": ["append_bronze_capture", "finalize_execution"],
        "resource_budget": {
            "max_formatted_loc": 150,
            "relation_reads": 4,
            "writes": 2,
            "network_calls": 0,
        },
        "dependency_fixture": "tests/fixtures/control_finalize_dependencies.sql",
        "dependency_fixture_sha256": "54ad0cb9a46281531f593702f1ae21006d4ab1095b1528713ee04c7478b4834c",
        "sha256": "12392eeedc58a4b1ca6c483eae8af9935d73c04962b29dc92fe9f855802ab80f",
    },
    "bounded_control_finalize_v2": {
        "id": "C.SHARED.FINALIZE.001",
        "layer": "control-plane",
        "type": "FINALIZE",
        "class": "orchestration",
        "implementation": "investment_os_internal.br_control_finalize_execution_v2",
        "source": "business-radar/control-plane/orchestration/finalize_execution_v2.sql",
        "depends_on": [
            "C.SHARED.EXECUTION.001",
            "C.SHARED.CLAIM.001",
            "C.SHARED.DISPATCH.001",
            "B.TREASURY.CAPTURE.001",
        ],
        "side_effects": ["append_bronze_capture", "finalize_execution"],
        "resource_budget": {
            "max_formatted_loc": 150,
            "relation_reads": 4,
            "writes": 2,
            "network_calls": 0,
        },
        "sha256": "ee63ad59f11d404423bc6cf4b04b9480434459ba42ea4f32bf99d3143d705878",
    },
    "bounded_control_tick_v1": {
        "id": "C.SHARED.TICK.001",
        "layer": "control-plane",
        "type": "TICK",
        "class": "orchestration",
        "implementation": "investment_os_internal.br_control_tick_v1",
        "source": "business-radar/control-plane/orchestration/tick_v1.sql",
        "depends_on": [
            "C.SHARED.EXECUTION.001",
            "C.SHARED.DISPATCH.001",
            "C.SHARED.FINALIZE.001",
        ],
        "side_effects": ["coordinate_dispatch_or_finalize"],
        "resource_budget": {
            "max_formatted_loc": 150,
            "relation_reads": 5,
            "writes": 2,
            "network_calls": 1,
        },
        "sha256": "20b86c5733223c538c70ede74b4f3742a9cee241245eb2abb9562acd85dc5926",
    },
}


def runtime_profile_valid(row):
    expected = PROFILES.get(row.get("test_profile"))
    return (
        expected is not None
        and row.get("status") == "PILOT_NOT_CONNECTED"
        and all(row.get(k) == v for k, v in expected.items() if k != "sha256")
    )


def runtime_paths(ledger):
    return {
        entry["path"]: entry["contract"]
        for entry in ledger["migrations"]
        if entry["contract"].get("test_profile") in PROFILES
    }


def check_runtime(sql, contract):
    from scripts.check_plpgsql import inspect_function

    if not runtime_profile_valid(contract):
        return ["Unqualified bounded runtime profile"]
    expected = PROFILES[contract["test_profile"]]
    if hashlib.sha256(sql.encode()).hexdigest() != expected["sha256"]:
        return ["Bounded runtime digest mismatch"]
    if contract["test_profile"] == "bounded_nbp_receipt_route_v1":
        # The exact digest pins this mixed DO/trigger DDL; it is not a function.
        from pglast import parse_sql

        parse_sql(sql)
    else:
        measures = inspect_function(sql)
        if measures["nesting"] > 3 or measures["dynamic_statements"]:
            return ["Bounded runtime procedural budget"]
    loc = sum(bool(line.strip()) for line in sql.splitlines())
    if loc > contract["resource_budget"]["max_formatted_loc"]:
        return ["Bounded runtime LOC budget"]
    return []
