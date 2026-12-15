"""Unit and contract tests for Restoration of Grado M3 mid-campaign (#331 / TC-GRADO-M3-001)."""

from __future__ import annotations

import importlib.util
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
        self.assertEqual(rep["support_data_count"], 0)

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
