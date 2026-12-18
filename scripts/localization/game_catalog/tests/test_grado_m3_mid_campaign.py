"""Unit and contract tests for Restoration of Grado M3 mid-campaign (#331 / TC-GRADO-M3-001)."""

from __future__ import annotations

import importlib.util
import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
VERIFY_M3_PATH = ROOT / "examples/restoration-of-grado/m3/verify_m3_slice.py"


def _load_verify_m3():
    spec = importlib.util.spec_from_file_location("grado_m3_verify", VERIFY_M3_PATH)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class GradoM3MidCampaignTests(unittest.TestCase):
    """Verify M3 (CH05..CH08) maps, 9 authored portraits, roster, and all 6 native C contracts."""

    def test_m3_maps_all_parsed_spawns_and_wall_negative_control(self) -> None:
        mod = _load_verify_m3()
        rep = mod.check_maps(ROOT)
        self.assertEqual(rep["CH05"]["width"], 17)
        self.assertEqual(rep["CH05X"]["width"], 15)
        self.assertEqual(rep["CH06"]["width"], 19)
        self.assertEqual(rep["CH07"]["width"], 17)
        self.assertEqual(rep["CH08"]["width"], 19)
        self.assertGreaterEqual(sum(v["spawns_verified"] for v in rep.values()), 45)

        # Negative control: moving a CH-05 UnitDefinition onto border wall (0,0) must fail check_maps().
        with tempfile.TemporaryDirectory(prefix="grado-m3-neg-map-") as td_str:
            td = Path(td_str)
            shutil.copytree(ROOT / "graphics/map", td / "graphics/map")
            shutil.copytree(ROOT / "include/constants", td / "include/constants")
            shutil.copytree(ROOT / "examples/restoration-of-grado/src", td / "examples/restoration-of-grado/src")
            ch05 = td / "examples/restoration-of-grado/src/ch05_events.c"
            src = ch05.read_text(encoding="utf-8")
            bad = src.replace(".xPosition = 2,\n        .yPosition = 5,", ".xPosition = 0,\n        .yPosition = 0,", 1)
            self.assertNotEqual(bad, src)
            ch05.write_text(bad, encoding="utf-8")
            with self.assertRaisesRegex(mod.M3VerificationError, "impassable"):
                mod.check_maps(td)

            # Reordered-designator negative control (4972009013): .yPosition before .xPosition
            # must still be parsed and caught on impassable (0,0).
            reordered = src.replace(".xPosition = 2,\n        .yPosition = 5,", ".yPosition = 0,\n        .xPosition = 0,", 1)
            self.assertNotEqual(reordered, src)
            ch05.write_text(reordered, encoding="utf-8")
            with self.assertRaisesRegex(mod.M3VerificationError, "impassable"):
                mod.check_maps(td)

            # Unparsed-unit negative control (4972009013): a UnitDefinition missing or using
            # a non-integer coordinate must fail closed rather than being silently dropped.
            unparsed = src.replace(".xPosition = 2,\n        .yPosition = 5,", ".xPosition = UNDEFINED_X,\n        .yPosition = 5,", 1)
            self.assertNotEqual(unparsed, src)
            ch05.write_text(unparsed, encoding="utf-8")
            with self.assertRaisesRegex(mod.M3VerificationError, "unparsed UnitDefinition"):
                mod.check_maps(td)

    def test_m3_nine_authored_portraits_and_manifest(self) -> None:
        mod = _load_verify_m3()
        rep = mod.check_portraits(ROOT)
        self.assertEqual(
            rep["m3_portraits_verified"],
            {
                "vera": 53,
                "corbin": 54,
                "echo": 55,
                "selas": 57,
                "falk": 58,
                "oran": 59,
                "delvin": 60,
                "halric": 61,
                "krahl": 62,
            },
        )
        self.assertGreaterEqual(rep["manifest_asset_count"], 33)

    def test_m3_roster_authored_descriptions_and_no_stock_supports(self) -> None:
        mod = _load_verify_m3()
        rep = mod.check_roster(ROOT)
        self.assertEqual(rep["character_count"], 256)
        self.assertEqual(rep["m3_desc_and_portraits_verified"], 9)
        self.assertGreaterEqual(rep["convoy_name_text_id"], 3414)
        self.assertGreaterEqual(rep["convoy_desc_text_id"], 3414)
        self.assertEqual(rep["support_data_count"], 26)

    def test_m3_native_c_suite_proves_all_six_contracts(self) -> None:
        mod = _load_verify_m3()
        rep = mod.check_native(ROOT)
        self.assertEqual(rep["status"], "ok")
        self.assertTrue(rep["worldmap_transitions_verified"])
        self.assertEqual(rep["debugtools_m3_chapters_verified"], 5)
        self.assertEqual(
            rep["tests"],
            [
                "TEST-CH05-MAIN",
                "TEST-CH05X-LOCKED/UNLOCKED",
                "TEST-CH05X-MAIN",
                "TEST-CH06-MAIN",
                "TEST-CH07-MAIN",
                "TEST-CH08-MAIN",
            ],
        )

    def test_m3_target_rom_choice_scenarios_and_baselines(self) -> None:
        mod = _load_verify_m3()
        m3_dir = ROOT / "examples/restoration-of-grado/m3"
        scen_dir = m3_dir / "scenarios"
        fp_dir = m3_dir / "fingerprints"

        # Dynamic Suspend+Backing SRAM generator produces valid 32 KiB Grado epoch-256 images.
        for slug in ("ch06", "ch08"):
            img = mod.build_m3_choice_suspend_sram(slug, ROOT)
            self.assertEqual(len(img), 0x8000)
        with self.assertRaises(mod.M3VerificationError):
            mod.build_m3_choice_suspend_sram("invalid", ROOT)

        loaded: dict[str, tuple[dict[str, dict[str, int]], dict[str, str]]] = {}
        for name in ("grado-m3-ch06-choice-renais", "grado-m3-ch08-choice-saltroad"):
            self.assertTrue((scen_dir / f"{name}.json").is_file(), f"missing M3 scenario: {name}")
            fp_path = fp_dir / f"{name}.json"
            self.assertTrue(fp_path.is_file(), f"missing M3 fingerprint: {name}")
            data = json.loads(fp_path.read_text(encoding="utf-8"))
            self.assertNotIn("rom", data, "behavior baselines must omit ROM identity metadata (#29)")
            for cp in data.get("checkpoints", []):
                for pr in cp.get("probes", []):
                    val = int(pr["value"], 0)
                    self.assertFalse(
                        0x08000000 <= val < 0x0A000000,
                        f"{name} checkpoint {cp['name']} probe {pr['address']} pins ROM pointer {pr['value']}",
                    )
            loaded[name] = (
                {
                    cp["name"]: {p["address"].lower(): int(p["value"], 0) for p in cp["probes"]}
                    for cp in data["checkpoints"]
                },
                {cp["name"]: str(cp.get("framebuffer_hash", "")) for cp in data["checkpoints"]},
            )

        # CH-06 CHOICE-RENAIS target-ROM behavior assertions
        c6, fb6 = loaded["grado-m3-ch06-choice-renais"]
        for cp_name, bg_off in (
            ("ch06_held_a_start_no_commit", "0x14c"),
            ("ch06_b_blocked_on_choice", "0x14c"),
            ("ch06_pending_held_a_confirm_no_commit", "0x1d4"),
            ("ch06_after_b_cancel_back", "0x14c"),
        ):
            self.assertTrue(fb6[cp_name] and fb6[cp_name] != mod.ALL_BLACK_FRAMEBUFFER_HASH)
            self.assertEqual(c6[cp_name]["0x03003080"] & 0x1300, 0x1300)
            self.assertEqual(c6[cp_name]["0x030030c6"], 0)
            self.assertNotEqual(c6[cp_name][f"gbg0tilemapbuffer+{bg_off}"], 0)
            self.assertNotEqual(c6[cp_name][f"gbg1tilemapbuffer+{bg_off}"], 0)
        self.assertEqual(c6["ch06_held_a_start_no_commit"]["sgradoch06pendingrenais+0x00"], 0)
        self.assertEqual((c6["ch06_held_a_start_no_commit"]["0x03005255"] >> 1) & 7, 0)
        self.assertEqual(c6["ch06_b_blocked_on_choice"]["sgradoch06pendingrenais+0x00"], 0)
        self.assertEqual(c6["ch06_pending_held_a_confirm_no_commit"]["sgradoch06pendingrenais+0x00"], 1)
        self.assertEqual((c6["ch06_pending_held_a_confirm_no_commit"]["0x03005255"] >> 1) & 7, 0)
        self.assertEqual(c6["ch06_after_b_cancel_back"]["sgradoch06pendingrenais+0x00"], 0)
        self.assertEqual((c6["ch06_after_b_cancel_back"]["0x03005255"] >> 1) & 7, 0)
        self.assertEqual(c6["ch06_pending_limited"]["sgradoch06pendingrenais+0x00"], 2)
        f6 = c6["ch06_confirmed_limited_to_ch07"]
        self.assertEqual(f6["gplayst+0x0e"], 8)
        self.assertEqual((f6["0x03005255"] >> 1) & 7, 2)
        self.assertEqual(f6["gplayst+0x08"], 2000)
        self.assertEqual(f6["0x0300525d"] & 0x08, 0x08)
        self.assertEqual(f6["0x03005268"] & 0x01, 0x01)

        # CH-08 CHOICE-SALTROAD target-ROM behavior assertions
        c8, fb8 = loaded["grado-m3-ch08-choice-saltroad"]
        for cp_name, bg_off in (
            ("ch08_held_a_start_no_commit", "0x14c"),
            ("ch08_b_blocked_on_choice", "0x14c"),
            ("ch08_pending_held_a_confirm_no_commit", "0x1d4"),
            ("ch08_after_b_cancel_back", "0x14c"),
        ):
            self.assertTrue(fb8[cp_name] and fb8[cp_name] != mod.ALL_BLACK_FRAMEBUFFER_HASH)
            self.assertEqual(c8[cp_name]["0x03003080"] & 0x1300, 0x1300)
            self.assertEqual(c8[cp_name]["0x030030c6"], 0)
            self.assertNotEqual(c8[cp_name][f"gbg0tilemapbuffer+{bg_off}"], 0)
            self.assertNotEqual(c8[cp_name][f"gbg1tilemapbuffer+{bg_off}"], 0)
        self.assertEqual(c8["ch08_held_a_start_no_commit"]["sgradoch08pendingsaltroad+0x00"], 0)
        self.assertEqual((c8["ch08_held_a_start_no_commit"]["0x03005255"] >> 4) & 7, 0)
        self.assertEqual(c8["ch08_b_blocked_on_choice"]["sgradoch08pendingsaltroad+0x00"], 0)
        self.assertEqual(c8["ch08_pending_held_a_confirm_no_commit"]["sgradoch08pendingsaltroad+0x00"], 1)
        self.assertEqual((c8["ch08_pending_held_a_confirm_no_commit"]["0x03005255"] >> 4) & 7, 0)
        self.assertEqual(c8["ch08_after_b_cancel_back"]["sgradoch08pendingsaltroad+0x00"], 0)
        self.assertEqual((c8["ch08_after_b_cancel_back"]["0x03005255"] >> 4) & 7, 0)
        self.assertEqual(c8["ch08_pending_autonomy"]["sgradoch08pendingsaltroad+0x00"], 3)
        f8 = c8["ch08_confirmed_autonomy_to_ch09"]
        self.assertEqual(f8["gplayst+0x0e"], 10)
        self.assertEqual((f8["0x03005255"] >> 4) & 7, 4)
        self.assertEqual(f8["gplayst+0x08"], 3000)
        self.assertEqual(f8["gunitarrayblue+0x20"] & 0xFF, 0x88)
        self.assertEqual(f8["0x0300525d"] & 0x20, 0x20)
        self.assertEqual(f8["0x03005267"] & 0x80, 0x80)

    def test_m3_providers_remain_isolated_behind_project_mk(self) -> None:
        m3_sources = (
            "examples/restoration-of-grado/src/ch05_events.c",
            "examples/restoration-of-grado/src/ch05x_events.c",
            "examples/restoration-of-grado/src/ch06_events.c",
            "examples/restoration-of-grado/src/ch07_events.c",
            "examples/restoration-of-grado/src/ch08_events.c",
        )
        m3_providers = {
            "src/bmcontainer.c": "examples/restoration-of-grado/providers/bmcontainer.c",
            "src/chapterdata.c": "examples/restoration-of-grado/providers/chapterdata.c",
            "src/data_battlequotes.c": "examples/restoration-of-grado/providers/data_battlequotes.c",
        }

        def eval_profile(*make_args: str) -> tuple[set[str], dict[str, str]]:
            probe_eval = (
                "grado-m3-probe:;@printf "
                "'SOURCES=%s\\n"
                "src/bmcontainer.c=%s\\n"
                "src/chapterdata.c=%s\\n"
                "src/data_battlequotes.c=%s\\n' "
                "'$(MODERN_ALL_C_SOURCES)' "
                "'$(call modern_c_source,src/bmcontainer.c)' "
                "'$(call modern_c_source,src/chapterdata.c)' "
                "'$(call modern_c_source,src/data_battlequotes.c)'"
            )
            cp = subprocess.run(
                [
                    "make",
                    "--no-print-directory",
                    "-s",
                    "NODEP=1",
                    "MODERN_DRY_RUN=1",
                    f"--eval={probe_eval}",
                    "grado-m3-probe",
                    *make_args,
                ],
                cwd=ROOT,
                capture_output=True,
                text=True,
                check=True,
                timeout=30,
            )
            lines = [ln for ln in cp.stdout.splitlines() if "=" in ln][-4:]
            parsed = dict(ln.split("=", 1) for ln in lines)
            return set(parsed["SOURCES"].split()), {slot: parsed[slot] for slot in m3_providers}

        def assert_excluded(sources: set[str], resolved: dict[str, str]) -> None:
            for src in m3_sources:
                self.assertNotIn(src, sources)
            for slot in m3_providers:
                self.assertEqual(resolved[slot], slot)

        def assert_included(sources: set[str], resolved: dict[str, str]) -> None:
            for src in m3_sources:
                self.assertIn(src, sources)
            for slot, provider in m3_providers.items():
                self.assertEqual(resolved[slot], provider)

        # Default framework project and Grado reference profile must exclude all M3 sources/providers.
        assert_excluded(*eval_profile("FE8_PROJECT=default"))
        ref_sources, ref_resolved = eval_profile(
            "FE8_PROJECT=restoration-of-grado",
            "FE8_PROJECT_PROFILE=reference",
        )
        assert_excluded(ref_sources, ref_resolved)
        self.assertIn("examples/restoration-of-grado/src/state.c", ref_sources)

        # Primary Grado gameplay profile must include all M3 sources and providers.
        assert_included(
            *eval_profile(
                "FE8_PROJECT=restoration-of-grado",
                "FE8_PROJECT_PROFILE=primary",
            )
        )

        # Negative controls: leaking an M3 C source or provider into reference must be caught.
        leaked_sources, leaked_resolved = eval_profile(
            "FE8_PROJECT=restoration-of-grado",
            "FE8_PROJECT_PROFILE=reference",
            "FE8_PROJECT_C_SOURCES=examples/restoration-of-grado/src/ch05_events.c",
        )
        with self.assertRaises(AssertionError):
            assert_excluded(leaked_sources, leaked_resolved)

        leaked_prov_sources, leaked_prov_resolved = eval_profile(
            "FE8_PROJECT=restoration-of-grado",
            "FE8_PROJECT_PROFILE=reference",
            "FE8_PROJECT_CODE_REPLACEMENTS=src/bmcontainer.c=examples/restoration-of-grado/providers/bmcontainer.c",
        )
        with self.assertRaises(AssertionError):
            assert_excluded(leaked_prov_sources, leaked_prov_resolved)


if __name__ == "__main__":
    unittest.main()
