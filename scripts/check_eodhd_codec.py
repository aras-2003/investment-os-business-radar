"""Exact offline EODHD codec closure, not a production transport admission."""

import hashlib
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ARTIFACTS = {
    "business-radar/bronze/market-data/eodhd/capture_response_v1.mjs": (
        "9d0382c6f2354a0182401b440d6a7835f80b9ddf15c23c86e59ca2b3902e9369"
    ),
    "tests/fixtures/eodhd_capture_response_v1.test.mjs": (
        "46c534728f931aac44eb0ee06307a8acd8cb92f4c34cb2cb74328aa9dd6a5e29"
    ),
    "tests/fixtures/eodhd_claimed_receipt_v1.test.mjs": (
        "fc5fa11a9f17e44468850003e714759172746691411be992c98347a9a02a8d0f"
    ),
}


def validate_codec(tracked, root=ROOT):
    """Allow absence during SDLC admission; reject partial or modified closure."""
    present = set(tracked) & ARTIFACTS.keys()
    if not present:
        return []
    if present != ARTIFACTS.keys():
        return ["Incomplete EODHD codec closure"]
    for path, digest in ARTIFACTS.items():
        artifact = root / path
        if (
            not artifact.is_file()
            or artifact.is_symlink()
            or hashlib.sha256(artifact.read_bytes()).hexdigest() != digest
        ):
            return ["Exact EODHD codec identity mismatch"]
    tests = [path for path in ARTIFACTS if path.endswith(".test.mjs")]
    try:
        subprocess.run(["node", "--test", *tests], cwd=root, check=True, timeout=30)
    except (OSError, subprocess.SubprocessError):
        return ["EODHD offline codec regression failed"]
    return []
