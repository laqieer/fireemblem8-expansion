"""M5 late-campaign verification tests for Restoration of Grado (#333 / TC-GRADO-M5-001)."""

from __future__ import annotations

import importlib.util
import subprocess
import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[4]


def _load_verifier():
    mod_path = REPO_ROOT / "examples/restoration-of-grado/m5/verify_m5_slice.py"
    spec = importlib.util.spec_from_file_location("grado_verify_m5_slice", mod_path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def _eval_project_c_sources(project: str, profile: str = "") -> list[str]:
    cmd = [
        "make", "--no-print-directory", "-s", "NODEP=1",
        f"FE8_PROJECT={project}",
        "--eval", "print-grado-m5-sources:; @echo $(FE8_PROJECT_C_SOURCES)",
        "print-grado-m5-sources",
    ]
    if profile:
        cmd.append(f"FE8_PROJECT_PROFILE={profile}")
    cp = subprocess.run(cmd, cwd=REPO_ROOT, capture_output=True, text=True, check=True)
    return cp.stdout.strip().split()


class TestGradoM5LateCampaign(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.verifier = _load_verifier()

    def test_m5_maps_and_production_spawns(self) -> None:
        res = self.verifier.check_maps(REPO_ROOT)
        self.assertEqual(set(res.keys()), {"CH13", "CH14", "CH15", "CH16"})
        for slug, info in res.items():
            self.assertGreater(info["spawns_verified"], 0, slug)

    def test_m5_portraits_and_manifest(self) -> None:
        res = self.verifier.check_portraits(REPO_ROOT)
        self.assertEqual(len(res["m5_portraits_verified"]), 3)
        self.assertEqual(res["manifest_asset_count"], 44)

    def test_m5_roster_and_descriptions(self) -> None:
        res = self.verifier.check_roster(REPO_ROOT)
        self.assertEqual(res["character_count"], 256)
        self.assertEqual(res["m5_desc_and_portraits_verified"], 3)
        self.assertEqual(res["m5_npc_identities_verified"], 5)

    def test_m5_evaluated_make_profile_isolation(self) -> None:
        m5_files = {
            f"examples/restoration-of-grado/src/ch{n}_events.c"
            for n in (13, 14, 15, 16)
        }
        default_srcs = set(_eval_project_c_sources("default"))
        ref_srcs = set(_eval_project_c_sources("restoration-of-grado", "reference"))
        primary_srcs = set(_eval_project_c_sources("restoration-of-grado", "primary"))
        self.assertTrue(m5_files.isdisjoint(default_srcs), f"M5 leaked into default: {m5_files & default_srcs}")
        self.assertTrue(m5_files.isdisjoint(ref_srcs), f"M5 leaked into reference: {m5_files & ref_srcs}")
        self.assertTrue(m5_files.issubset(primary_srcs), f"M5 missing from primary: {m5_files - primary_srcs}")

    def test_m5_native_c_suite_and_dual_choice(self) -> None:
        res = self.verifier.check_native(REPO_ROOT)
        self.assertEqual(res["status"], "ok")
        for expected in ("TEST-CH13-MAIN", "TEST-CH14-MAIN", "TEST-CH15-MAIN", "TEST-CH16-MAIN", "TEST-CHOICE-DUAL"):
            self.assertIn(expected, res["tests"])


if __name__ == "__main__":
    unittest.main()
