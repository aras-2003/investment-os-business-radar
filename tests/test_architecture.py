import json
import unittest
from pathlib import Path

from scripts.check_architecture import forbidden_path, validate

ROOT = Path(__file__).resolve().parents[1]
POLICY = json.loads((ROOT / "architecture/standards.json").read_text())


def process(key, layer, deps):
    return {
        "id": key,
        "layer": layer,
        "purpose": "Synthetic test",
        "algorithm": "Identity",
        "version": "1",
        "depends_on": deps,
    }


class ArchitectureTests(unittest.TestCase):
    def test_bootstrap(self):
        self.assertEqual(
            validate(POLICY, {"status": "BOOTSTRAP_NOT_RECONCILED", "processes": []}), []
        )

    def test_empty_active_registry(self):
        self.assertTrue(validate(POLICY, {"status": "ACTIVE", "processes": []}))

    def test_valid_graph(self):
        nodes = [
            process("b", "bronze", []),
            process("s", "silver", ["b"]),
            process("g", "gold", ["s"]),
        ]
        self.assertEqual(validate(POLICY, {"processes": nodes}), [])

    def test_control_plane_is_not_a_data_layer(self):
        nodes = [
            process("b", "bronze", []),
            process("c", "control-plane", ["b"]),
        ]
        self.assertEqual(validate(POLICY, {"processes": nodes}), [])
        nodes[0]["depends_on"] = ["c"]
        self.assertIn(
            "Data processing cannot depend on orchestration",
            validate(POLICY, {"processes": nodes}),
        )
        policy = {**POLICY, "layers": [*POLICY["layers"], "control-plane"]}
        self.assertIn("Exactly Bronze/Silver/Gold required", validate(policy, {"processes": nodes}))

    def test_reverse_dependency(self):
        nodes = [process("b", "bronze", ["g"]), process("g", "gold", [])]
        self.assertIn("Reverse layer dependency", validate(POLICY, {"processes": nodes}))

    def test_cycle(self):
        nodes = [process("a", "silver", ["b"]), process("b", "silver", ["a"])]
        self.assertIn("Dependency cycle", validate(POLICY, {"processes": nodes}))

    def test_missing_dependency(self):
        self.assertIn(
            "Unresolved dependency",
            validate(POLICY, {"processes": [process("a", "silver", ["b"])]}),
        )

    def test_paths(self):
        for path in [
            ".env",
            "x/.env.prod",
            "private/config.json",
            "outputs/x",
            "key.pem",
            "db.dump",
        ]:
            self.assertTrue(forbidden_path(path))
        self.assertFalse(forbidden_path(".env.example"))
        self.assertFalse(forbidden_path("tests/test_architecture.py"))


if __name__ == "__main__":
    unittest.main()
