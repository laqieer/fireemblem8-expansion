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
        "make", "--no-print-directory", "-s", "NODEP=1", "MODERN_DRY_RUN=1",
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
        self.assertGreaterEqual(res["manifest_asset_count"], 44)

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

    def test_m5_target_rom_baselines_cover_skip_held_a_cancel_confirm_and_baldric_equipability(self) -> None:
        import json

        m5_dir = REPO_ROOT / "examples/restoration-of-grado/m5"
        scen_dir = m5_dir / "scenarios"
        fp_dir = m5_dir / "fingerprints"
        required = (
            "grado-m5-ch13-baldric-equipable-live",
            "grado-m5-ch15-dual-choice-live",
            "grado-m5-ch15-med-refuse-live",
        )
        loaded: dict[str, dict[str, dict[str, int]]] = {}
        for name in required:
            self.assertTrue((scen_dir / f"{name}.json").is_file(), f"missing M5 scenario: {name}")
            fp_path = fp_dir / f"{name}.json"
            self.assertTrue(fp_path.is_file(), f"missing M5 baseline: {name}")
            data = json.loads(fp_path.read_text(encoding="utf-8"))
            self.assertNotIn("rom", data, "behavior baselines must omit ROM identity metadata (#29)")
            for cp in data.get("checkpoints", []):
                for pr in cp.get("probes", []):
                    val = int(pr["value"], 0)
                    self.assertFalse(
                        0x08000000 <= val < 0x0A000000,
                        f"{fp_path.name} checkpoint {cp['name']} pins ROM pointer {pr['value']}",
                    )
            loaded[name] = {
                cp["name"]: {p["address"].lower(): int(p["value"], 0) for p in cp["probes"]}
                for cp in data["checkpoints"]
            }

        # CH-13 live native-loader equipability: ROM keeps WPN_EXP_C, live Baldric has WPN_EXP_B for Spear.
        c13 = loaded["grado-m5-ch13-baldric-equipable-live"]["ch13_opening_loaded"]
        self.assertEqual(c13["gplayst+0x0e"], 14)
        self.assertEqual(c13["gcharacterdata+0x0f85"], 0x47)
        self.assertEqual(c13["gunitarrayred+0xf6"] & 0xFF, 0x1D)
        self.assertGreaterEqual(c13["gunitarrayred+0x101"], 0x79)
        self.assertEqual(c13["gunitarrayblue+0x186"] & 0xFF, 0x17)
        self.assertGreaterEqual(c13["gunitarrayblue+0x191"], 0xB5)
        self.assertEqual(c13["gunitarraygreen+0x12"], 24)

        # CH-15 live dual-choice: skip exposition, held-A, B-block, pending, B-cancel, fresh confirm on MED & DATA.
        c15 = loaded["grado-m5-ch15-dual-choice-live"]
        self.assertEqual(c15["ch15_med_held_a_no_commit"]["sgradoch15pendingmed"], 0)
        self.assertEqual(c15["ch15_med_held_a_no_commit"]["gplayst+0x08"], 1000)
        self.assertEqual(c15["ch15_med_pending_before_cancel"]["sgradoch15pendingmed"], 1)
        self.assertEqual(c15["ch15_med_pending_before_cancel"]["gplayst+0x08"], 1000)
        self.assertEqual(c15["ch15_med_after_cancel_back"]["sgradoch15pendingmed"], 0)
        self.assertEqual(c15["ch15_med_after_cancel_back"]["gplayst+0x08"], 1000)
        self.assertEqual(c15["ch15_med_confirmed_full"]["gplayst+0x08"], 2500)
        self.assertEqual((c15["ch15_med_confirmed_full"]["0x03005257"] >> 3) & 7, 1)
        self.assertEqual(c15["ch15_data_held_a_no_commit"]["sgradoch15pendingdata"], 0)
        self.assertEqual(c15["ch15_data_pending_before_cancel"]["sgradoch15pendingdata"], 1)
        self.assertEqual(c15["ch15_data_after_cancel_back"]["sgradoch15pendingdata"], 0)
        d_ok = c15["ch15_data_confirmed_retain"]
        w_ok = d_ok["0x03005257"] | (d_ok["0x03005258"] << 8)
        self.assertEqual((w_ok >> 3) & 7, 1)
        self.assertEqual((w_ok >> 6) & 7, 4)

        # CH-15 live MED=REFUSE closes shop ONLY on fresh confirmation.
        c15r = loaded["grado-m5-ch15-med-refuse-live"]
        self.assertEqual((c15r["ch15_refuse_pending_shop_still_open"]["0x03005270"] >> 7) & 1, 1)
        self.assertEqual((c15r["ch15_refuse_after_cancel_shop_still_open"]["0x03005270"] >> 7) & 1, 1)
        self.assertEqual((c15r["ch15_refuse_confirmed_shop_closed"]["0x03005270"] >> 7) & 1, 0)
        self.assertEqual(c15r["ch15_refuse_confirmed_shop_closed"]["gplayst+0x08"], 1000)

    def test_m5_two_speaker_dialogues_activate_left_portrait_before_left_speaker_text(self) -> None:
        import json
        import re

        text_dir = REPO_ROOT / "examples/restoration-of-grado/text"
        left_first_ids = (
            "SCN-CH13-OPEN-01-TALK",
            "SCN-CH13-CHOICE-WYVERN-PROMPT",
            "SCN-CH15-OPEN-01-TALK",
            "SCN-CH15-CHOICE-MED-PROMPT",
            "SCN-CH15-CHOICE-DATA-PROMPT",
            "SCN-CH16-OPEN-01-TALK",
            "SCN-CH17-OPEN-01-TALK",
            "SCN-CH18-OPEN-01-TALK",
            "SCN-CH18X-OPEN-01-TALK",
        )
        pat = re.compile(r"^\[OpenMidLeft\]\[LoadFace\]\[[^\]]+\]\[OpenMidRight\]\[LoadFace\]\[[^\]]+\]\[OpenMidLeft\]")
        for loc in ("en", "ja", "zh-Hans"):
            strings = json.loads((text_dir / f"catalog.{loc}.json").read_text(encoding="utf-8"))["strings"]
            for seg_id in left_first_ids:
                self.assertRegex(strings[seg_id], pat, f"{loc}:{seg_id} missing [OpenMidLeft] before left-speaker text")


if __name__ == "__main__":
    unittest.main()
