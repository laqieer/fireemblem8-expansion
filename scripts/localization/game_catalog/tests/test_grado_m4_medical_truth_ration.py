"""M4 crisis-arc verification tests for Restoration of Grado (#332 / TC-GRADO-M4-001)."""

from __future__ import annotations

import importlib.util
import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[4]


def _load_verifier():
    mod_path = REPO_ROOT / "examples/restoration-of-grado/m4/verify_m4_slice.py"
    spec = importlib.util.spec_from_file_location("grado_verify_m4_slice", mod_path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


class TestGradoM4MedicalTruthRation(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.verifier = _load_verifier()

    def test_m4_maps_and_production_spawns(self) -> None:
        res = self.verifier.check_maps(REPO_ROOT)
        self.assertEqual(set(res.keys()), {"CH09", "CH10", "CH11", "CH12"})
        for slug, info in res.items():
            self.assertGreater(info["spawns_verified"], 0, slug)

    def test_m4_portraits_and_manifest(self) -> None:
        res = self.verifier.check_portraits(REPO_ROOT)
        self.assertEqual(len(res["m4_portraits_verified"]), 4)
        self.assertEqual(res["manifest_asset_count"], 41)

    def test_m4_roster_and_descriptions(self) -> None:
        res = self.verifier.check_roster(REPO_ROOT)
        self.assertEqual(res["character_count"], 256)
        self.assertEqual(res["m4_desc_and_portraits_verified"], 4)
        self.assertEqual(len(res["m4_friendly_npc_names_verified"]), 3)

    def test_m4_native_c_suite_ch09_to_ch12(self) -> None:
        res = self.verifier.check_native(REPO_ROOT)
        self.assertEqual(res["status"], "ok")
        self.assertIn("TEST-CH09-MAIN", res["tests"])
        self.assertIn("TEST-CH10-MAIN", res["tests"])
        self.assertIn("TEST-CH11-MAIN", res["tests"])
        self.assertIn("TEST-CH12-MAIN", res["tests"])
        self.assertIn("TEST-M4-CORE-DEFEAT-DISPATCH", res["tests"])


if __name__ == "__main__":
    unittest.main()
