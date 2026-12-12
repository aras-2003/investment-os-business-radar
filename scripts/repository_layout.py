"""Exact documentation-only scaffold inventory; never admit executable sources."""

import json
import re
from pathlib import Path, PurePosixPath

ROOT = Path(__file__).resolve().parents[1]
LAYOUT_FILE = ROOT / "architecture/repository-layout.json"
ROOTS = {"business-radar", "infrastructure", "architecture", "tests", "scripts", "docs"}


def load_layout(path=LAYOUT_FILE):
    layout = json.loads(path.read_text())
    if layout.get("schema_version") != 1 or layout.get("scope") != "DOCUMENTATION_ONLY":
        raise ValueError("Invalid repository layout scope")
    docs = {}
    for directory, entry in layout["directories"].items():
        parts = directory.split("/")
        if (
            parts[0] not in ROOTS
            or any(not part or part in {".", ".."} for part in parts)
            or str(PurePosixPath(directory)) != directory
            or any(not re.fullmatch(r"[a-z0-9-]+", part) for part in parts)
            or entry["status"] not in {"PLANNED", "PILOT", "EXISTING"}
            or not entry["purpose"].strip()
            or "\n" in entry["purpose"]
            or "\r" in entry["purpose"]
        ):
            raise ValueError("Invalid documentation-only layout entry")
        docs[f"{directory}/README.md"] = (
            f"# {parts[-1]}\n\n"
            f"**Status:** {entry['status']} (repository layout only; not release evidence).\n\n"
            f"{entry['purpose']}\n\n"
            "Canonical process and migration contracts remain in `architecture/`.\n"
            "New executable artifacts require the existing review and admission gates.\n"
        )
    return docs


LAYOUT_DOCS = load_layout()


def validate_layout(tracked, root=ROOT, docs=LAYOUT_DOCS):
    errors = []
    for name, expected in docs.items():
        path = root / name
        if name not in tracked or not path.is_file() or path.is_symlink():
            errors.append(f"Missing layout documentation: {name}")
        elif path.read_bytes() != expected.encode("utf-8"):
            errors.append(f"Layout documentation differs from inventory: {name}")
    return errors


def application_source_paths(tracked, docs=LAYOUT_DOCS):
    return {name for name in tracked if name.startswith("business-radar/") and name not in docs}
