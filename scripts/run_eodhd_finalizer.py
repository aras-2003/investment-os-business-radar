"""Exact EODHD finalizer on admitted shared schemas and synthetic private boundaries."""

import subprocess

from scripts.check_eodhd_bridge import BRIDGE, FIXTURE, ROLLBACK, read_bundle
from scripts.run_eodhd_claim import verified
from scripts.run_eodhd_claim_plan import run_plan
from scripts.run_eodhd_overlap import run_overlap
from scripts.run_eodhd_stage import run_stage

DEPENDENCIES = (
    (
        "BR-B-SHARED-01",
        "business-radar/bronze/shared/capture_schema_v1.sql",
        "05b94c9ae90c01bc978dfda4302976412d995e4b075fcd0c9a79df5f878fa7fc",
    ),
    (
        "BR-B-SHARED-02",
        "business-radar/bronze/shared/capture_schema_v2.sql",
        "5c143566f415e8db7d8122a4a8aae30413bef7c5a98b2fbba0941eb4fdf4e2af",
    ),
    (
        "BR-B-SHARED-03",
        "business-radar/bronze/shared/capture_schema_v3.sql",
        "d9c80b4cc206f7308b9483dad42b4aa2d05d2374356fd66e6bda8ea15915106c",
    ),
    (
        "BR-B-SHARED-04",
        "business-radar/bronze/shared/capture_schema_v4.sql",
        "b26347a1948be2e88580736778e70bb5b40bf82cda0a32b22bb3f79dcb68af0f",
    ),
    (
        "BR-B-SHARED-05",
        "business-radar/bronze/shared/capture_schema_v5.sql",
        "7a4b7ceedb07a1085cc61d2b2b2142e52eb73834ae2a8b7f5fc5042d03a5223e",
    ),
    (
        "BR-B-SHARED-06",
        "business-radar/bronze/shared/capture_schema_v6.sql",
        "52137951a9c873c22725f2567bbda6772fcba1632959c3655a989f7ab712f75f",
    ),
    (
        "BR-B-SHARED-07",
        "business-radar/bronze/shared/capture_schema_v7.sql",
        "49395e90294d2b9584262c589e1ad926ccba62b85bdb2d083474a3d74388e8c5",
    ),
    (
        "BR-B-SHARED-08",
        "business-radar/bronze/shared/capture_schema_v8.sql",
        "88f12068ebb67f2c6eec1f04494e2fa1a1e7f2e631ea6e5ba36549e4bc575d84",
    ),
    (
        "BR-C-SHARED-02",
        "business-radar/control-plane/audit/execution_schema_v1.sql",
        "3b3a6100a6a4f7698b37ec04508c473af746ef9a158cd26c9181842cdfac8f00",
    ),
    (
        "BR-C-SHARED-08",
        "business-radar/control-plane/audit/execution_schema_v2.sql",
        "096bde3ff6671301896514c04a3962fa01b31f1cd9914eed285bce2ed1698723",
    ),
    (
        "BR-C-SHARED-11",
        "business-radar/control-plane/audit/execution_schema_v3.sql",
        "1cd2b05e2e69f546ad232fe989cabbfe41676f4b22c352ea5b78c0068b7b281a",
    ),
    (
        "BR-C-SHARED-14",
        "business-radar/control-plane/audit/execution_schema_v4.sql",
        "0834d04e7e4595a812fe13d4d151b6f39b4f26c90d6b9f685309915389c3ef2a",
    ),
    (
        "BR-C-RETRIEVAL-01",
        "business-radar/control-plane/audit/retrieval_event_schema_v1.sql",
        "2d42e626b04a5096de8106f5e9546a43ff608de193bf460aba54ad71fa9ba73d",
    ),
    (
        "BR-C-EODHD-GUARD-01",
        "business-radar/control-plane/audit/eodhd_terminal_guard_v1.sql",
        "55798bef2c313597652954797c35b109c11d4eea1320a98642d5af51e8ba35c1",
    ),
    (
        "BR-C-ETFIQ-GUARD-01",
        "business-radar/control-plane/audit/etfiq_terminal_guard_v1.sql",
        "59399e47ce0d76f20b7fa8d078378731bff9a5966b9a80d5d37145135a739257",
    ),
    (
        "BR-B-EODHD-DECODE-01",
        "business-radar/bronze/market-data/eodhd/decode_close_v1.sql",
        "a493e9277de7ff4a67b795a9e7634ccf02b237ba9ebb9026c248c23c0bca0ec8",
    ),
    (
        "BR-C-SHARED-03",
        "business-radar/control-plane/orchestration/claim_execution_v1.sql",
        "b597c95f622758fffa434bfe927f1176fb40f52b637e9e0a1713100a071be351",
    ),
    (
        "BR-B-EODHD-ROUTE-01",
        "business-radar/bronze/market-data/eodhd/approved_route_v1.sql",
        "232329ca4b764201059d1f4a4f235d698477323da5f4ca25d17d1818b209ca56",
    ),
    (
        "BR-C-EODHD-CLAIM-01",
        "business-radar/control-plane/orchestration/eodhd_claim_and_reserve_v1.sql",
        "5ea8605bbd343d1756f1e3324216df8e80da137b9fae2637dc47dcf7a856ce17",
    ),
)


def run(
    container, ledger, raw, contract, route, claim, db="p01_eodhd_finalizer_admission", seed=None
):
    """Use a fresh disposable database; never call a live provider."""
    chunks = [
        verified(route["dependency_fixture"], route["dependency_fixture_sha256"]),
        verified(claim["dependency_fixture"], claim["dependency_fixture_sha256"]),
        verified(contract["dependency_fixture"], contract["dependency_fixture_sha256"]),
    ]
    for key, path, digest in DEPENDENCIES:
        entries = [row for row in ledger["migrations"] if row["id"] == key]
        if len(entries) != 1:
            raise ValueError("Missing or duplicate EODHD finalizer dependency")
        entry = entries[0]
        if entry["path"] != path or entry["sha256"] != digest or entry["status"] != "TEST_ONLY":
            raise ValueError("Unverified EODHD finalizer dependency")
        chunks.append(verified(path, digest))
    fixture = verified(contract["test"], contract["test_sha256"]) if seed is None else seed
    chunks.extend([raw, fixture])
    subprocess.run(["docker", "exec", container, "createdb", "-U", "postgres", db], check=True)
    cmd = ["docker", "exec", "-i", container, "psql", "-X", "-v", "ON_ERROR_STOP=1"]
    cmd += ["-U", "postgres", "-d", db, "--single-transaction"]
    subprocess.run(cmd, input=b"\n".join(chunks), check=True, timeout=30)
    if seed is None:
        print(
            "PASS: EODHD exact finalizer, original bytes, dedup, event rollback, PIT and ACL (synthetic)"
        )
    else:
        print("PASS: isolated EODHD custom seed setup")


def run_prepare(container, ledger, raw, contract, route, claim, finalizer):
    """Reuse the exact finalizer closure, then test Silver in a new transaction."""
    entries = [row for row in ledger["migrations"] if row["id"] == "BR-C-EODHD-FINAL-01"]
    if (
        len(entries) != 1
        or entries[0]["path"] != finalizer["source"]
        or entries[0]["sha256"] != finalizer["sha256"]
        or entries[0]["status"] != "TEST_ONLY"
    ):
        raise ValueError("Unverified EODHD prepare finalizer dependency")
    db = "p01_eodhd_prepare_admission"
    finalizer_raw = verified(finalizer["source"], finalizer["sha256"])
    run(container, ledger, finalizer_raw, finalizer, route, claim, db=db)
    cmd = ["docker", "exec", "-i", container, "psql", "-X", "-v", "ON_ERROR_STOP=1"]
    cmd += ["-U", "postgres", "-d", db, "--single-transaction"]
    test = verified(contract["test"], contract["test_sha256"])
    subprocess.run(cmd, input=raw + b"\n" + test, check=True, timeout=30)
    print("PASS: EODHD exact Silver prepare, event identity, PIT, authority and ACL (synthetic)")


def registered_bytes(ledger, key, profile):
    """Verify the exact admitted migration and source before executing a dependency."""
    entries = [row for row in ledger["migrations"] if row["id"] == key]
    if (
        len(entries) != 1
        or entries[0]["path"] != profile["source"]
        or entries[0]["sha256"] != profile["sha256"]
        or entries[0]["status"] != "TEST_ONLY"
    ):
        raise ValueError("Unverified EODHD publisher dependency")
    return verified(profile["source"], profile["sha256"])


def run_publish(container, ledger, profiles):
    """Test both exact artifacts together after committed Bronze, with mock private boundaries."""
    finalizer = profiles["bounded_eodhd_finalizer_v1"]
    prepare = profiles["bounded_eodhd_prepare_event_v1"]
    verify = profiles["bounded_eodhd_verify_current_v1"]
    result = profiles["bounded_eodhd_result_schema_v1"]
    publish = profiles["bounded_eodhd_publish_event_v1"]
    db = "p01_eodhd_publish_admission"
    run(
        container,
        ledger,
        registered_bytes(ledger, "BR-C-EODHD-FINAL-01", finalizer),
        finalizer,
        profiles["bounded_eodhd_approved_route_v1"],
        profiles["bounded_eodhd_claim_reserve_v1"],
        db=db,
    )
    cmd = ["docker", "exec", "-i", container, "psql", "-X", "-v", "ON_ERROR_STOP=1"]
    cmd += ["-U", "postgres", "-d", db, "--single-transaction"]
    chunks = [
        registered_bytes(ledger, "BR-C-EODHD-PREPARE-01", prepare),
        verified(publish["dependency_fixture"], publish["dependency_fixture_sha256"]),
        registered_bytes(ledger, "BR-S-EODHD-VERIFY-01", verify),
        registered_bytes(ledger, "BR-C-EODHD-RESULT-01", result),
        registered_bytes(ledger, "BR-C-EODHD-PUBLISH-01", publish),
        verified(publish["test"], publish["test_sha256"]),
        verified(result["test"], result["test_sha256"]),
    ]
    subprocess.run(cmd, input=b"\n".join(chunks), check=True, timeout=30)
    print(
        "PASS: EODHD publisher rollback, same-window replay, result constraints and ACL (synthetic)"
    )

    # A separate database starts with four pending requests; never reuse terminal test rows.
    overlap_db = "p01_eodhd_overlap_admission"
    seed = verified(
        "tests/fixtures/eodhd_concurrency_seed.sql",
        "e20d168fb424584b5d289fc2235b909d820eff33ee7535566544938c3e6a1a6f",
    )
    run(
        container,
        ledger,
        registered_bytes(ledger, "BR-C-EODHD-FINAL-01", finalizer),
        finalizer,
        profiles["bounded_eodhd_approved_route_v1"],
        profiles["bounded_eodhd_claim_reserve_v1"],
        db=overlap_db,
        seed=seed,
    )
    overlap_cmd = ["docker", "exec", "-i", container, "psql", "-X", "-v", "ON_ERROR_STOP=1"]
    overlap_cmd += ["-U", "postgres", "-d", overlap_db]
    subprocess.run(
        overlap_cmd + ["--single-transaction"],
        input=b"\n".join(chunks[:-2]),
        check=True,
        timeout=30,
    )
    run_overlap(overlap_cmd)

    run_stage(container, ledger, profiles, DEPENDENCIES)
    run_bridge(container, ledger, profiles)
    run_plan(container, ledger, profiles, run, registered_bytes)


def run_bridge(container, ledger, profiles):
    """Exercise exact candidate ACL and rollback on a fresh isolated database."""
    tracked = subprocess.check_output(["git", "ls-files", "-z"]).decode().split("\0")
    bundle = read_bundle(tracked)
    if not bundle:
        return
    finalizer = profiles["bounded_eodhd_finalizer_v1"]
    db = "p01_eodhd_bridge_admission"
    run(
        container,
        ledger,
        registered_bytes(ledger, "BR-C-EODHD-FINAL-01", finalizer),
        finalizer,
        profiles["bounded_eodhd_approved_route_v1"],
        profiles["bounded_eodhd_claim_reserve_v1"],
        db=db,
        seed=b"SELECT 1;",
    )
    setup = b"""
CREATE SCHEMA br_worker_private;
REVOKE ALL ON SCHEMA br_worker_private FROM PUBLIC, anon, authenticated, service_role;
GRANT USAGE ON SCHEMA br_worker_private TO service_role;
"""
    verify = b"""
DO $verify$
BEGIN
    IF to_regprocedure('public.br_worker_claim_eodhd_v1(uuid,text)') IS NOT NULL
        OR to_regprocedure('br_worker_private.claim_eodhd_v1(uuid,text)') IS NOT NULL
        OR NOT has_schema_privilege('service_role','br_worker_private','USAGE')
        OR (SELECT count(*) FROM investment_os_internal.br_control_execution_v1
            WHERE claimed_at IS NOT NULL)<>1
        OR (SELECT sum(reserved_calls) FROM investment_os_internal.eodhd_quota_daily)<>2
    THEN RAISE EXCEPTION 'EODHD_BRIDGE_ROLLBACK_MISMATCH'; END IF;
END;
$verify$;
"""
    cmd = ["docker", "exec", "-i", container, "psql", "-X", "-v", "ON_ERROR_STOP=1"]
    cmd += ["-U", "postgres", "-d", db, "--single-transaction"]
    chunks = [setup, bundle[BRIDGE], bundle[FIXTURE], bundle[ROLLBACK], verify]
    subprocess.run(cmd, input=b"\n".join(chunks), check=True, timeout=30)
    print("PASS: EODHD exact bridge, service role, denial, single quota and rollback (synthetic)")
