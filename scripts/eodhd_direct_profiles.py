"""Exact TEST-only direct receipt closure; never production release authority."""

BASE = "business-radar/control-plane/orchestration/"
TEST = "tests/fixtures/p01_eodhd_direct_receipt_admission.sql"
TEST_SHA = "95a581977e04a525b397bfb95e32cfe251b292979db767b70df287b076a7e75b"
FIXTURE = "tests/fixtures/p01_eodhd_finalizer_dependencies.sql"
FIXTURE_SHA = "3688356f3f2f36f4f52200b637ae22a0e59f20bf0385a0956024756c49b5e274"


def profile(identity, function, filename, kind, category, deps, effects, reads, writes, digest):
    return {
        "id": identity,
        "layer": "control-plane",
        "type": kind,
        "class": category,
        "implementation": function,
        "source": BASE + filename + ".sql",
        "depends_on": deps,
        "side_effects": effects,
        "resource_budget": {
            "max_formatted_loc": 150 if category == "orchestration" else 100,
            "relation_reads": reads,
            "writes": writes,
            "network_calls": 0,
        },
        "test": TEST,
        "test_sha256": TEST_SHA,
        "dependency_fixture": FIXTURE,
        "dependency_fixture_sha256": FIXTURE_SHA,
        "sha256": digest,
    }


DIRECT_PROFILES = {
    "bounded_eodhd_direct_validate_v1": profile(
        "C.EODHD.DIRECTVALID.001",
        "investment_os_internal.br_eodhd_validate_direct_v1",
        "eodhd_validate_direct_v1",
        "VALIDATE",
        "atomic",
        ["C.EODHD.CLAIM.001", "B.EODHD.DECODE.001", "B.EODHD.ROUTE.001"],
        [],
        20,
        0,
        "40636cb2e98ab660c990882959f883e7706af17472ced005aea7765c8e8b01dc",
    ),
    "bounded_eodhd_direct_terminal_v1": profile(
        "C.EODHD.DIRECTPROOF.001",
        "investment_os_internal.br_eodhd_terminal_proof_v1",
        "eodhd_terminal_proof_v1",
        "VALIDATE",
        "atomic",
        ["B.SHARED.CAPTURE.001", "C.SHARED.RETRIEVAL.001", "C.SHARED.EXECUTION.001"],
        [],
        2,
        0,
        "c230b49639f34d9f3d203b1031d7767ade2f67e3f7e5b8641e4b69345d1f008d",
    ),
    "bounded_eodhd_direct_finalize_v1": profile(
        "C.EODHD.DIRECTFINAL.001",
        "investment_os_internal.br_eodhd_finalize_direct_v1",
        "eodhd_finalize_direct_v1",
        "FINALIZE",
        "orchestration",
        [
            "C.EODHD.DIRECTVALID.001",
            "C.EODHD.DIRECTPROOF.001",
            "C.EODHD.GUARD.001",
            "C.ETFIQ.GUARD.001",
            "B.EODHD.ROUTE.001",
            "C.EODHD.CLAIM.001",
        ],
        ["append_bronze_capture", "append_retrieval_event", "finalize_execution"],
        100,
        3,
        "895822ef4dc586ab7d05b5437ad60fe34c98cd15618ba99948348ba96b90e6e2",
    ),
    "bounded_eodhd_direct_submit_v1": profile(
        "C.EODHD.DIRECTSUBMIT.001",
        "public.br_worker_submit_eodhd_receipt_v1",
        "eodhd_direct_submit_bridge_v1",
        "AUTHORIZE",
        "atomic",
        ["C.EODHD.DIRECTFINAL.001"],
        ["delegate_direct_finalization"],
        100,
        3,
        "babf403c75e99bf177622a63be35f2c114e91dc43b2518f7f9813fe222433e1c",
    ),
}
