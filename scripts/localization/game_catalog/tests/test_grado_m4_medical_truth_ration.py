"""M4 crisis-arc verification tests for Restoration of Grado (#332 / TC-GRADO-M4-001)."""

from __future__ import annotations

import importlib.util
import sys
import tempfile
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

    def test_m4_maps_rejects_parenthesized_and_malformed_spawns(self) -> None:
        ch11_orig = (REPO_ROOT / "examples/restoration-of-grado/src/ch11_events.c").read_text(encoding="utf-8")
        needle = ".xPosition = 2, .yPosition = 6"
        self.assertIn(needle, ch11_orig)

        with tempfile.TemporaryDirectory(prefix="grado-m4-neg-map-") as td_str:
            td = Path(td_str)
            (td / "include").symlink_to(REPO_ROOT / "include")
            (td / "graphics").symlink_to(REPO_ROOT / "graphics")
            src_dir = td / "examples/restoration-of-grado/src"
            src_dir.mkdir(parents=True)
            for name in ("ch09_events.c", "ch10_events.c", "ch12_events.c"):
                (src_dir / name).symlink_to(REPO_ROOT / "examples/restoration-of-grado/src" / name)
            ch11_copy = src_dir / "ch11_events.c"

            # Finding 4938009512: parenthesized out-of-bounds initializer must fail check_maps (never silently skipped).
            ch11_copy.write_text(ch11_orig.replace(needle, ".xPosition = (63), .yPosition = 6", 1), encoding="utf-8")
            with self.assertRaisesRegex(self.verifier.M4VerificationError, "plain integer literal"):
                self.verifier.check_maps(td)

            # Plain out-of-bounds coordinate and reordered fields must also fail bounds checking.
            ch11_copy.write_text(ch11_orig.replace(needle, ".yPosition = 6, .xPosition = 63", 1), encoding="utf-8")
            with self.assertRaisesRegex(self.verifier.M4VerificationError, "out of"):
                self.verifier.check_maps(td)

            # Non-sentinel entry omitting .yPosition must fail closed.
            ch11_copy.write_text(ch11_orig.replace(needle, ".xPosition = 2", 1), encoding="utf-8")
            with self.assertRaisesRegex(self.verifier.M4VerificationError, "missing"):
                self.verifier.check_maps(td)

            # Positional (non-designated) UnitDefinition entry must fail closed.
            ch11_copy.write_text(
                ch11_orig.replace("{ 0 },", "{ GRADO_CHAR_AMELIA, CLASS_RECRUIT, 0, 12, 0, 63, 6 }, { 0 },", 1),
                encoding="utf-8",
            )
            with self.assertRaisesRegex(self.verifier.M4VerificationError, "non-designated"):
                self.verifier.check_maps(td)

            # Stray UnitDefinition / coordinate initializer outside parsed arrays must fail closed.
            ch11_copy.write_text(
                ch11_orig + "\nstatic const struct UnitDefinition sExtra = { .xPosition = 63, .yPosition = 6 };\n",
                encoding="utf-8",
            )
            with self.assertRaisesRegex(self.verifier.M4VerificationError, "unparsed"):
                self.verifier.check_maps(td)

            # Positive control: unmodified source passes in the same staged tree.
            ch11_copy.write_text(ch11_orig, encoding="utf-8")
            clean = self.verifier.check_maps(td)
            self.assertEqual(clean["CH11"]["spawns_verified"], 15)

    def test_m4_portraits_and_manifest(self) -> None:
        res = self.verifier.check_portraits(REPO_ROOT)
        self.assertEqual(len(res["m4_portraits_verified"]), 4)
        self.assertGreaterEqual(res["manifest_asset_count"], 41)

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
