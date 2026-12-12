"""Bootstrap policy and tracked-path checks, not a SQL/runtime audit."""

import json
import subprocess
from pathlib import Path, PurePosixPath

ROOT = Path(__file__).resolve().parents[1]
LAYERS = ["bronze", "silver", "gold"]
CONTROL_SCOPE = "control-plane"
REQUIRED = {f"AR{i:02d}" for i in range(1, 19)}
FIELDS = {"id", "layer", "purpose", "algorithm", "version", "depends_on"}


def validate(policy, registry):
    errors = []
    if policy.get("layers") != LAYERS:
        errors.append("Exactly Bronze/Silver/Gold required")
    if set(policy.get("requirements", {})) != REQUIRED:
        errors.append("AR01-AR18 must be present")
    if policy.get("max_loc") != {"atomic": 100, "domain": 200, "orchestration": 150}:
        errors.append("Unexpected LOC policy")
    if (
        policy.get("max_procedural_nesting") != 3
        or policy.get("new_unapproved_violations_allowed") != 0
    ):
        errors.append("Unexpected nesting/violation policy")
    nodes = registry.get("processes")
    if not isinstance(nodes, list):
        return errors + ["Invalid process registry"]
    if not nodes and registry.get("status") != "BOOTSTRAP_NOT_RECONCILED":
        errors.append("Empty process registry requires explicit bootstrap status")
    by_id = {}
    for node in nodes:
        if not isinstance(node, dict) or not FIELDS <= node.keys():
            errors.append("Incomplete process record")
            continue
        if any(
            not isinstance(node[k], str) or not node[k].strip() for k in FIELDS - {"depends_on"}
        ):
            errors.append("Invalid process field")
            continue
        if node["layer"] not in [*LAYERS, CONTROL_SCOPE] or not isinstance(
            node["depends_on"], list
        ):
            errors.append("Invalid process layer/dependencies")
            continue
        if any(not isinstance(dep, str) or not dep.strip() for dep in node["depends_on"]):
            errors.append("Invalid dependency")
            continue
        if node["id"] in by_id:
            errors.append("Duplicate process ID")
        by_id[node["id"]] = node
    for node in by_id.values():
        for dep in node["depends_on"]:
            if dep not in by_id:
                errors.append("Unresolved dependency")
            elif node["layer"] in LAYERS:
                dependency_layer = by_id[dep]["layer"]
                if dependency_layer == CONTROL_SCOPE:
                    errors.append("Data processing cannot depend on orchestration")
                elif LAYERS.index(dependency_layer) > LAYERS.index(node["layer"]):
                    errors.append("Reverse layer dependency")
    visiting, done = set(), set()

    def visit(key):
        if key in visiting:
            errors.append("Dependency cycle")
            return
        if key in done or key not in by_id:
            return
        visiting.add(key)
        for dep in by_id[key]["depends_on"]:
            visit(dep)
        visiting.remove(key)
        done.add(key)

    for key in by_id:
        visit(key)
    return errors


def forbidden_path(name):
    p = PurePosixPath(name.lower())
    return (
        any(part in {"data", "dumps", "outputs", "private", "secrets"} for part in p.parts)
        or (p.name.startswith(".env") and p.name != ".env.example")
        or p.suffix in {".pem", ".key", ".p12", ".pfx", ".dump", ".backup", ".sqlite", ".sqlite3"}
    )


def main():
    policy = json.loads((ROOT / "architecture/standards.json").read_text())
    registry = json.loads((ROOT / "architecture/processes.json").read_text())
    errors = validate(policy, registry)
    tracked = subprocess.check_output(["git", "ls-files", "-z"], cwd=ROOT).decode().split("\0")
    errors.extend(
        "Forbidden tracked path (redacted)" for name in tracked if name and forbidden_path(name)
    )
    for error in errors:
        print("FAIL:", error)
    if errors:
        return 1
    print("PASS: bootstrap policy, declared dependencies, tracked-path checks")
    print("UNVERIFIED: production inventory, SQL, runtime tests, performance, secret scanning")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
