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


def _eval_project_make_var(var_name: str, project: str, profile: str = "") -> list[str]:
    cmd = [
        "make", "--no-print-directory", "-s", "NODEP=1", "MODERN_DRY_RUN=1",
        f"FE8_PROJECT={project}",
        "--eval", f"print-grado-m6-var:; @echo $({var_name})",
        "print-grado-m6-var",
    ]
    if profile:
        cmd.append(f"FE8_PROJECT_PROFILE={profile}")
    cp = subprocess.run(cmd, cwd=REPO_ROOT, capture_output=True, text=True, check=True)
    return cp.stdout.strip().split()


def _eval_project_c_sources(project: str, profile: str = "") -> list[str]:
    return _eval_project_make_var("FE8_PROJECT_C_SOURCES", project, profile)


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

        m6_repls = {
            "src/gamecontrol.c=examples/restoration-of-grado/providers/gamecontrol.c",
            "src/worldmap_path.c=examples/restoration-of-grado/providers/worldmap_path.c",
        }
        default_repls = set(_eval_project_make_var("FE8_PROJECT_CODE_REPLACEMENTS", "default"))
        ref_repls = set(_eval_project_make_var("FE8_PROJECT_CODE_REPLACEMENTS", "restoration-of-grado", "reference"))
        primary_repls = set(_eval_project_make_var("FE8_PROJECT_CODE_REPLACEMENTS", "restoration-of-grado", "primary"))
        self.assertTrue(m6_repls.isdisjoint(default_repls))
        self.assertTrue(m6_repls.isdisjoint(ref_repls))
        self.assertTrue(m6_repls.issubset(primary_repls))

    def test_m6_native_c_bytecode_suite_and_four_endings(self) -> None:
        res = self.verifier.check_native(REPO_ROOT)
        self.assertEqual(res["status"], "ok")
        for expected in (
            "TEST-CH17-MAIN", "TEST-CH18-MAIN", "TEST-CH18X-MAIN",
            "TEST-CHFINAL-MAIN", "TEST-CHOICE-FOURWAY", "TEST-CH-TITLES-0..21",
        ):
            self.assertIn(expected, res["tests"])

    def test_m6_target_rom_emulator_endgame_and_credits(self) -> None:
        rom_path = REPO_ROOT / self.verifier.DEFAULT_PRIMARY_ROM
        elf_path = REPO_ROOT / self.verifier.DEFAULT_PRIMARY_ELF
        if not rom_path.is_file() or not elf_path.is_file():
            self.skipTest(f"primary release ROM not built at {rom_path}")
        res = self.verifier.check_m6_emulator(rom_path, elf_path, repo_root=REPO_ROOT)
        self.assertEqual(res["status"], "ok")
        self.assertEqual(res["ch17"]["map_size"], [20, 14])
        self.assertEqual(res["ch17"]["enemies_loaded"], 6)
        self.assertTrue(res["ch18"]["target_suspend_resume_preserved"])
        self.assertTrue(res["ch18"]["start_skip_and_held_a_blocked"])
        self.assertTrue(res["ch18"]["b_cancel_cleared_pending"])
        self.assertEqual(res["ch18"]["committed_direction"], "RECKONING")
        self.assertEqual(res["ch18"]["mnc2_next_chapter"], 20)
        self.assertEqual(res["ch18"]["ch18x_map_size"], [18, 13])
        self.assertEqual(res["chfinal"]["boss_dream_stats"]["hp"], 72)
        self.assertTrue(res["chfinal"]["med_npc_absent_on_refuse"])
        self.assertTrue(res["chfinal"]["mnc4_play_flag_complete"])
        self.assertTrue(res["chfinal"]["ending_credits_proc_active"])


if __name__ == "__main__":
    unittest.main()
