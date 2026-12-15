"""M6 final-campaign verification tests for Restoration of Grado (#334 / TC-GRADO-M6-001)."""

from __future__ import annotations

import importlib.util
import subprocess
import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[4]


def _load_verifier():
    mod_path = REPO_ROOT / "examples/restoration-of-grado/m6/verify_m6_slice.py"
    spec = importlib.util.spec_from_file_location("grado_verify_m6_slice", mod_path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def _eval_project_c_sources(project: str, profile: str = "") -> list[str]:
    cmd = [
        "make", "--no-print-directory", "-s", "NODEP=1",
        f"FE8_PROJECT={project}",
        "--eval", "print-grado-m6-sources:; @echo $(FE8_PROJECT_C_SOURCES)",
        "print-grado-m6-sources",
    ]
    if profile:
        cmd.append(f"FE8_PROJECT_PROFILE={profile}")
    cp = subprocess.run(cmd, cwd=REPO_ROOT, capture_output=True, text=True, check=True)
    return cp.stdout.strip().split()


class TestGradoM6Endgame(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.verifier = _load_verifier()

    def test_m6_maps_and_production_spawns(self) -> None:
        res = self.verifier.check_maps(REPO_ROOT)
        self.assertEqual(set(res.keys()), {"CH17", "CH18", "CH18X", "CHFINAL"})
        for slug, info in res.items():
            self.assertGreater(info["spawns_verified"], 0, slug)

    def test_m6_dream_portrait_and_manifest(self) -> None:
        res = self.verifier.check_portraits(REPO_ROOT)
        self.assertEqual(res["m6_portraits_verified"], {"dream": 76})
        self.assertEqual(res["manifest_asset_count"], 45)

    def test_m6_roster_dream_stats_and_npc_names(self) -> None:
        res = self.verifier.check_roster(REPO_ROOT)
        self.assertEqual(res["character_count"], 256)
        self.assertEqual(res["boss_dream_portrait"], 76)

    def test_m6_evaluated_make_profile_isolation(self) -> None:
        m6_files = {
            f"examples/restoration-of-grado/src/ch{c}_events.c"
            for c in ("17", "18", "18x", "final")
        }
        default_srcs = set(_eval_project_c_sources("default"))
        ref_srcs = set(_eval_project_c_sources("restoration-of-grado", "reference"))
        primary_srcs = set(_eval_project_c_sources("restoration-of-grado", "primary"))
        self.assertTrue(m6_files.isdisjoint(default_srcs))
        self.assertTrue(m6_files.isdisjoint(ref_srcs))
        self.assertTrue(m6_files.issubset(primary_srcs))

    def test_m6_native_c_bytecode_suite_and_four_endings(self) -> None:
        res = self.verifier.check_native(REPO_ROOT)
        self.assertEqual(res["status"], "ok")
        for expected in (
            "TEST-CH17-MAIN", "TEST-CH18-MAIN", "TEST-CH18X-MAIN",
            "TEST-CHFINAL-MAIN", "TEST-CHOICE-FOURWAY", "TEST-CH-TITLES-0..21",
        ):
            self.assertIn(expected, res["tests"])


if __name__ == "__main__":
    unittest.main()
