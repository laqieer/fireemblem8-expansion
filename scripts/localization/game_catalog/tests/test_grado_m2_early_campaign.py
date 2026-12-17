"""Unit and contract tests for Restoration of Grado M2 early campaign (#330 / TC-GRADO-M2-001)."""

from __future__ import annotations

import importlib.util
import json
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
VERIFY_M2_PATH = ROOT / "examples/restoration-of-grado/m2/verify_m2_slice.py"


def _load_verify_m2():
    spec = importlib.util.spec_from_file_location("grado_m2_verify", VERIFY_M2_PATH)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class GradoM2EarlyCampaignTests(unittest.TestCase):
    """Verify M2 maps, 6 authored portraits, roster/desc bindings, and native C suite."""

    def test_m2_maps_dimensions_landmarks_and_clean_artifacts(self) -> None:
        mod = _load_verify_m2()
        report = mod.check_maps(ROOT)
        self.assertEqual(report["ch01"]["width"], 17)
        self.assertEqual(report["ch01"]["height"], 12)
        self.assertGreaterEqual(report["ch01"]["unit_definitions_checked"], 39)
        self.assertEqual(report["ch03"]["width"], 17)
        self.assertEqual(report["ch03"]["height"], 13)
        self.assertGreaterEqual(report["ch03"]["unit_definitions_checked"], 30)
        self.assertEqual(report["ch04"]["width"], 18)
        self.assertEqual(report["ch04"]["height"], 13)
        self.assertGreaterEqual(report["ch04"]["unit_definitions_checked"], 45)
        self.assertEqual(report["stray_bins"], [])

    def test_m2_maps_negative_control_rejects_impassable_spawn(self) -> None:
        mod = _load_verify_m2()
        ch01_src = (ROOT / "examples/restoration-of-grado/src/ch01_events.c").read_text(encoding="utf-8")
        # Move Amelia's real CH-01 spawn (2,2) onto CH01.mar impassable thicket (4,1)
        # using reordered yPosition-before-xPosition and hex literals (4934564724).
        bad_src, replaced = re.subn(
            r"\.xPosition\s*=\s*2\s*,\s*\.yPosition\s*=\s*2",
            ".yPosition = 0x1, .xPosition = 0x4",
            ch01_src,
            count=1,
        )
        self.assertEqual(replaced, 1)
        with tempfile.TemporaryDirectory(prefix="grado-m2-badmap-") as td_str:
            td = Path(td_str)
            (td / "include").symlink_to(ROOT / "include")
            gmap = td / "graphics/map"
            gmap.mkdir(parents=True)
            (gmap / "TileConfiguration1.S").symlink_to(ROOT / "graphics/map/TileConfiguration1.S")
            (gmap / "layout").symlink_to(ROOT / "graphics/map/layout")
            src_dir = td / "examples/restoration-of-grado/src"
            src_dir.mkdir(parents=True)
            (src_dir / "ch01_events.c").write_text(bad_src, encoding="utf-8")
            (src_dir / "ch03_events.c").symlink_to(ROOT / "examples/restoration-of-grado/src/ch03_events.c")
            (src_dir / "ch04_events.c").symlink_to(ROOT / "examples/restoration-of-grado/src/ch04_events.c")
            with self.assertRaisesRegex(mod.M2VerificationError, "impassable terrain"):
                mod.check_maps(td)
            # Also verify an out-of-bounds spawn is rejected.
            oob_src, replaced_oob = re.subn(
                r"\.xPosition\s*=\s*2\s*,\s*\.yPosition\s*=\s*2",
                ".xPosition = 99, .yPosition = 2",
                ch01_src,
                count=1,
            )
            self.assertEqual(replaced_oob, 1)
            (src_dir / "ch01_events.c").write_text(oob_src, encoding="utf-8")
            with self.assertRaisesRegex(mod.M2VerificationError, "out-of-bounds"):
                mod.check_maps(td)

    def test_cp_perform_provider_binds_overridden_escape_action(self) -> None:
        arm_gcc = shutil.which("arm-none-eabi-gcc")
        arm_readelf = shutil.which("arm-none-eabi-readelf")
        if not arm_gcc or not arm_readelf:
            self.skipTest("arm-none-eabi-gcc / readelf unavailable on host-only runner")
        with tempfile.TemporaryDirectory(prefix="grado-m2-cpperf-") as td_str:
            obj = Path(td_str) / "cp_perform.o"
            subprocess.check_call(
                [
                    arm_gcc,
                    "-mcpu=arm7tdmi",
                    "-mthumb",
                    "-mthumb-interwork",
                    "-std=gnu11",
                    "-fgnu89-inline",
                    "-ffreestanding",
                    "-DMODERN=1",
                    "-DNONMATCHING=1",
                    "-DBUGFIX=1",
                    "-I",
                    str(ROOT / "include"),
                    "-I",
                    str(ROOT),
                    "-c",
                    str(ROOT / "examples/restoration-of-grado/providers/cp_perform.c"),
                    "-o",
                    str(obj),
                ]
            )
            relocs = subprocess.check_output([arm_readelf, "-rW", str(obj)], text=True)
            self.assertRegex(relocs, r"R_ARM_ABS32\s+[0-9a-fA-F]+\s+AiEscapeAction\b")
            self.assertNotRegex(relocs, r"R_ARM_ABS32\s+[0-9a-fA-F]+\s+GradoNative_AiEscapeAction\b")

    def test_m2_six_authored_portraits_and_trns_negative_control(self) -> None:
        mod = _load_verify_m2()
        report = mod.check_portraits(ROOT)
        self.assertEqual(
            report["m2_portraits_verified"],
            {
                "reva": 9,
                "rein": 15,
                "garr": 50,
                "hagen": 51,
                "kahn": 52,
                "baldric": 56,
            },
        )
        self.assertGreaterEqual(report["manifest_asset_count"], 19)

        # Negative control 1: shifting a portrait's mouth anchor by 1 tile must fail closed on mouthClosed alignment.
        with tempfile.TemporaryDirectory(prefix="grado-m2-neg-png-") as td_str:
            td = Path(td_str)
            shutil.copytree(ROOT / "graphics/portraits/grado", td / "graphics/portraits/grado")
            (td / "examples/restoration-of-grado/assets").mkdir(parents=True, exist_ok=True)
            shutil.copy2(
                ROOT / "examples/restoration-of-grado/assets/manifest.json",
                td / "examples/restoration-of-grado/assets/manifest.json",
            )
            reva_meta = td / "graphics/portraits/grado/reva/metadata.json"
            orig_meta_text = reva_meta.read_text(encoding="utf-8")
            bad_meta = json.loads(orig_meta_text)
            bad_meta["anchors"]["mouth"][0] -= 1
            reva_meta.write_text(json.dumps(bad_meta), encoding="utf-8")
            with self.assertRaisesRegex(mod.M2VerificationError, "mouthClosed"):
                mod.check_portraits(td)
            reva_meta.write_text(orig_meta_text, encoding="utf-8")

            # Negative control 2: stripping tRNS chunk from a portrait PNG must fail closed.
            reva_png = td / "graphics/portraits/grado/reva/reva.png"
            raw = reva_png.read_bytes()
            # Rewrite tRNS chunk type to tEXt so index-0 transparency is absent.
            bad = raw.replace(b"tRNS", b"tEXt", 1)
            self.assertNotEqual(bad, raw)
            reva_png.write_bytes(bad)
            with self.assertRaisesRegex(mod.M2VerificationError, "tRNS"):
                mod.check_portraits(td)

    def test_m2_roster_portraits_thief_attributes_and_authored_descriptions(self) -> None:
        mod = _load_verify_m2()
        report = mod.check_roster(ROOT)
        self.assertEqual(report["character_count"], 256)
        self.assertTrue(report["inherited_supports_cleared"])
        self.assertEqual(report["rein_attributes"], ["CA_STEAL", "CA_THIEF"])
        self.assertEqual(report["rein_aid"], 6)
        self.assertEqual(
            report["civilian_effective_con"],
            {
                "CHARACTER_KLIMT": 5,
                "CHARACTER_DARA": 5,
                "CHARACTER_ISMAIRE": 5,
                "CHARACTER_HAYDEN": 5,
            },
        )
        self.assertEqual(
            report["hagen_effective_stats"],
            {"hp": 36, "pow": 12, "skl": 7, "spd": 7, "lck": 3, "def": 5, "res": 1, "con": 15},
        )
        self.assertEqual(report["m2_desc_ids_verified"], 9)

    def test_m2_native_c_suite_covers_all_five_contracts(self) -> None:
        mod = _load_verify_m2()
        report = mod.check_native(ROOT)
        self.assertEqual(report["status"], "ok")
        self.assertEqual(
            report["tests"],
            [
                "TEST-CH01-MAIN",
                "TEST-CH03-MAIN",
                "TEST-CH04-MAIN",
                "TEST-RETREAT-ALL",
                "TEST-SOFTLOCK",
            ],
        )
        self.assertEqual(
            report["regressions"],
            [
                "CH04-EVAC-DEFEAT-ORDER",
                "VILLAGE-MAPCHANGES-PILLAGE",
                "CH04-REINFORCE-ALL-DIFFICULTIES",
                "ROUND3-ROSTER-VISIT-ESCAPE",
                "ROUND4-AUTONOMOUS-EVAC-WYVERN-COUNTS-SPAWN-MOVCOST",
                "ROUND6-TURN-EVENT-DEAD-WITHDRAWN-BOSS-GUARDS",
            ],
        )

    def test_m2_live_emulator_baselines_cover_ch03_ch04_suspend_resume_and_omit_rom_pointers(self) -> None:
        m2_dir = ROOT / "examples/restoration-of-grado/m2"
        scen_dir = m2_dir / "scenarios"
        fp_dir = m2_dir / "fingerprints"
        required = (
            "grado-m2-ch03-play-suspend",
            "grado-m2-ch03-resume-to-ch04-prep",
            "grado-m2-ch04-play-suspend",
            "grado-m2-ch04-resume-to-ch05",
        )
        loaded: dict[str, dict[str, dict[str, int]]] = {}
        for name in required:
            self.assertTrue((scen_dir / f"{name}.json").is_file(), f"missing M2 scenario: {name}")
            fp = fp_dir / f"{name}.json"
            self.assertTrue(fp.is_file(), f"missing M2 baseline: {name}")
            data = json.loads(fp.read_text(encoding="utf-8"))
            self.assertNotIn("rom", data, "M2 behavior baselines must omit ROM identity metadata")
            for cp in data.get("checkpoints", []):
                for pr in cp.get("probes", []):
                    val = int(pr["value"], 0)
                    self.assertFalse(
                        0x08000000 <= val < 0x0A000000,
                        f"{fp.name} checkpoint {cp['name']} probe {pr['address']} pins ROM pointer {pr['value']}",
                    )
            loaded[name] = {
                cp["name"]: {p["address"].lower(): int(p["value"], 0) for p in cp["probes"]}
                for cp in data["checkpoints"]
            }

        c3_ban = loaded["grado-m2-ch03-play-suspend"]["ch03_banner_faction_baldric_withdrawn"]
        self.assertEqual((c3_ban["0x0300525a"] >> 1) & 3, 3)
        self.assertEqual(c3_ban["0x03005266"] & 0x10, 0x10)
        self.assertEqual(c3_ban["0x03005267"] & 0x40, 0x40)

        c3_res = loaded["grado-m2-ch03-resume-to-ch04-prep"]["ch03_resumed"]
        c4_intro = loaded["grado-m2-ch03-resume-to-ch04-prep"]["ch04_intro_grado_title"]
        self.assertEqual(c3_res["gplayst+0x0e"], 3)
        self.assertEqual(c3_res["0x03005267"] & 0x40, 0x40)
        self.assertEqual(c4_intro["gplayst+0x0e"], 4)

        mod = _load_verify_m2()
        m1_fp_dir = ROOT / "examples/restoration-of-grado/m1/fingerprints"
        ch01_fp = {
            cp["name"]: {p["address"].lower(): int(p["value"], 0) for p in cp["probes"]}
            for cp in json.loads((m1_fp_dir / "grado-m1-ch00-clear-to-ch02-prep.json").read_text(encoding="utf-8"))[
                "checkpoints"
            ]
        }
        ch03_fp = {
            cp["name"]: {p["address"].lower(): int(p["value"], 0) for p in cp["probes"]}
            for cp in json.loads(
                (m1_fp_dir / "grado-m1-ch02-seize-ending-resume.json").read_text(encoding="utf-8")
            )["checkpoints"]
        }
        mod.verify_chapter_title_vram_probes(
            "CH-01 baseline",
            ch01_fp["ch01_intro_grado_title"],
            title_id=1,
            fg_addrs=(0x06005110, 0x06005190),
            repo_root=ROOT,
        )
        mod.verify_chapter_title_vram_probes(
            "CH-02 baseline",
            ch01_fp["ch02_intro_grado_title"],
            title_id=2,
            fg_addrs=(0x060050D0, 0x060050F0, 0x06005110, 0x06005150),
            repo_root=ROOT,
        )
        mod.verify_chapter_title_vram_probes(
            "CH-03 baseline",
            ch03_fp["ch03_intro_grado_title"],
            title_id=3,
            fg_addrs=(0x06005110, 0x06005130, 0x0600519C),
            repo_root=ROOT,
        )
        mod.verify_chapter_title_vram_probes(
            "CH-04 baseline",
            c4_intro,
            title_id=4,
            fg_addrs=(0x06005110, 0x06005150),
            repo_root=ROOT,
        )

        # Negative controls (4938868727): reject pre-render/out-of-palette VRAM (0x8888effe),
        # blank foreground (0x00000000), non-blank column 0, and wrong-chapter valid-palette pixels.
        bad_palette = dict(ch03_fp["ch03_intro_grado_title"])
        bad_palette["0x06005110"] = 0x8888EFFE
        with self.assertRaisesRegex(mod.M2VerificationError, r"outside GradoChapterTitle_RemapRow"):
            mod.verify_chapter_title_vram_probes(
                "CH-03 bad palette",
                bad_palette,
                title_id=3,
                fg_addrs=(0x06005110, 0x06005130, 0x0600519C),
                repo_root=ROOT,
            )
        bad_zero = dict(ch03_fp["ch03_intro_grado_title"])
        bad_zero["0x06005130"] = 0x00000000
        with self.assertRaisesRegex(mod.M2VerificationError, r"no foreground nibble"):
            mod.verify_chapter_title_vram_probes(
                "CH-03 zero fg",
                bad_zero,
                title_id=3,
                fg_addrs=(0x06005110, 0x06005130, 0x0600519C),
                repo_root=ROOT,
            )
        bad_wrong_title = dict(ch03_fp["ch03_intro_grado_title"])
        bad_wrong_title["0x06005110"] = ch01_fp["ch01_intro_grado_title"]["0x06005110"]
        with self.assertRaisesRegex(mod.M2VerificationError, r"expected GradoChapterTitle_RenderToBuffer"):
            mod.verify_chapter_title_vram_probes(
                "CH-03 wrong chapter pixels",
                bad_wrong_title,
                title_id=3,
                fg_addrs=(0x06005110, 0x06005130, 0x0600519C),
                repo_root=ROOT,
            )
        bad_col0 = dict(ch03_fp["ch03_intro_grado_title"])
        bad_col0["0x06005000"] = 0x00000006
        with self.assertRaisesRegex(mod.M2VerificationError, r"column-0 tile"):
            mod.verify_chapter_title_vram_probes(
                "CH-03 non-blank col0",
                bad_col0,
                title_id=3,
                fg_addrs=(0x06005110, 0x06005130, 0x0600519C),
                repo_root=ROOT,
            )

        c4_esc = loaded["grado-m2-ch04-play-suspend"]["ch04_after_green_ai_escape"]
        self.assertEqual(c4_esc["0x0300525a"] & 0x08, 0x08)

        c4_clr = loaded["grado-m2-ch04-resume-to-ch05"]["ch04_cleared_to_ch05"]
        self.assertEqual(c4_clr["gplayst+0x0e"], 6)
        self.assertEqual(c4_clr["0x0300525c"] & 0x01F0, 0x01F0)

    def test_m2_providers_remain_isolated_behind_project_mk(self) -> None:
        m2_providers = {
            "src/data/const_data_chapter_maps.c": "examples/restoration-of-grado/providers/const_data_chapter_maps.c",
            "src/chapterdata.c": "examples/restoration-of-grado/providers/chapterdata.c",
            "src/chapter_title.c": "examples/restoration-of-grado/providers/chapter_title.c",
            "src/bmdifficulty.c": "examples/restoration-of-grado/providers/bmdifficulty.c",
            "src/bmmenu.c": "examples/restoration-of-grado/providers/bmmenu.c",
            "src/bmunit.c": "examples/restoration-of-grado/providers/bmunit.c",
            "src/cp_data.c": "examples/restoration-of-grado/providers/cp_data.c",
            "src/cp_perform.c": "examples/restoration-of-grado/providers/cp_perform.c",
            "src/prep_sallycursor.c": "examples/restoration-of-grado/providers/prep_sallycursor.c",
            "src/data_event_trigger.c": "examples/restoration-of-grado/providers/data_event_trigger.c",
            "src/data_battlequotes.c": "examples/restoration-of-grado/providers/data_battlequotes.c",
        }
        m2_event_sources = {
            "examples/restoration-of-grado/src/ch00_events.c",
            "examples/restoration-of-grado/src/ch01_events.c",
            "examples/restoration-of-grado/src/ch02_events.c",
            "examples/restoration-of-grado/src/ch03_events.c",
            "examples/restoration-of-grado/src/ch04_events.c",
            "examples/restoration-of-grado/src/grado_narrative_consumers.c",
        }

        def _evaluate_selection(*make_vars: str) -> tuple[dict[str, str], set[str], dict[str, str], dict]:
            slot_exprs = " ".join(
                f"{slot}=$(call fe8_project_c_source,{slot})" for slot in sorted(m2_providers)
            )
            probe = subprocess.run(
                [
                    "make",
                    "--no-print-directory",
                    "-s",
                    "-f",
                    "project_selection.mk",
                    (
                        "--eval=probe-m2-selection:;"
                        "@printf 'REPL:%s\\nSRCS:%s\\nSLOTS:%s\\n' "
                        "'$(FE8_PROJECT_CODE_REPLACEMENTS)' "
                        "'$(FE8_PROJECT_C_SOURCES)' "
                        f"'{slot_exprs}'"
                    ),
                    "probe-m2-selection",
                    *make_vars,
                ],
                cwd=ROOT,
                capture_output=True,
                text=True,
                check=True,
                timeout=30,
            )
            fields = dict(line.split(":", 1) for line in probe.stdout.splitlines() if ":" in line)
            replacements = dict(item.split("=", 1) for item in fields["REPL"].split())
            extra_sources = set(fields["SRCS"].split())
            resolved_slots = dict(item.split("=", 1) for item in fields["SLOTS"].split())
            cfg_proc = subprocess.run(
                [
                    "make",
                    "--no-print-directory",
                    "-s",
                    "-f",
                    "project_selection.mk",
                    "project-selection-config",
                    *make_vars,
                ],
                cwd=ROOT,
                capture_output=True,
                text=True,
                check=True,
                timeout=30,
            )
            return replacements, extra_sources, resolved_slots, json.loads(cfg_proc.stdout)

        # 1. Default build excludes all Grado providers, event sources, and asset manifest.
        def_repl, def_srcs, def_slots, def_cfg = _evaluate_selection("FE8_PROJECT=default")
        self.assertEqual(def_cfg["project"], "default")
        self.assertIsNone(def_cfg["asset_manifest"])
        self.assertEqual(def_repl, {})
        self.assertEqual(def_srcs, set())
        for slot in m2_providers:
            self.assertEqual(def_slots[slot], slot)

        # 2. Grado reference profile retains only #327 state overrides and excludes all M2 gameplay/visual providers.
        ref_repl, ref_srcs, ref_slots, ref_cfg = _evaluate_selection(
            "FE8_PROJECT=restoration-of-grado",
            "FE8_PROJECT_PROFILE=reference",
        )
        self.assertEqual(ref_cfg["profile"], "reference")
        self.assertIsNone(ref_cfg["asset_manifest"])
        self.assertIn("src/savemenu.c", ref_repl)
        for slot in m2_providers:
            self.assertNotIn(slot, ref_repl)
            self.assertEqual(ref_slots[slot], slot)
        self.assertTrue(m2_event_sources.isdisjoint(ref_srcs))

        # 3. Grado primary profile selects every M2 provider, event source, and project asset manifest.
        pri_repl, pri_srcs, pri_slots, pri_cfg = _evaluate_selection(
            "FE8_PROJECT=restoration-of-grado",
            "FE8_PROJECT_PROFILE=primary",
        )
        self.assertEqual(pri_cfg["profile"], "primary")
        self.assertEqual(pri_cfg["asset_manifest"], "examples/restoration-of-grado/assets/manifest.json")
        for slot, provider_path in m2_providers.items():
            self.assertEqual(pri_repl.get(slot), provider_path)
            self.assertEqual(pri_slots[slot], provider_path)
        self.assertTrue(m2_event_sources.issubset(pri_srcs))

    def test_m2_red_units_do_not_use_escape_only_ai_without_escape_points(self) -> None:
        """PR #542 Review 6402353068 (4970916441): Red enemy units in CH-01/03/04 must not use
        AI_B_0C (escape-only AI) because red escape-point lists are empty, while all 4 CH-04
        Green civilians must retain AI_B_0C for western evacuation."""
        arr_re = re.compile(r"struct\s+UnitDefinition\s+\w+\s*\[\s*\]\s*=\s*\{")
        alg_re = re.compile(r"\.allegiance\s*=\s*(FACTION_ID_[A-Z]+)\b")
        ai_re = re.compile(r"\.ai\s*=\s*\{([^}]+)\}")
        green_escape_count = 0
        for rel in (
            "examples/restoration-of-grado/src/ch01_events.c",
            "examples/restoration-of-grado/src/ch03_events.c",
            "examples/restoration-of-grado/src/ch04_events.c",
        ):
            src = (ROOT / rel).read_text(encoding="utf-8")
            for m_arr in arr_re.finditer(src):
                idx = m_arr.end()
                depth = 1
                start = None
                while idx < len(src) and depth > 0:
                    ch = src[idx]
                    if ch == "{":
                        if depth == 1:
                            start = idx + 1
                        depth += 1
                    elif ch == "}":
                        depth -= 1
                        if depth == 1 and start is not None:
                            entry = src[start:idx]
                            am = alg_re.search(entry)
                            aim = ai_re.search(entry)
                            if am and aim and "AI_B_0C" in aim.group(1):
                                self.assertEqual(
                                    am.group(1),
                                    "FACTION_ID_GREEN",
                                    f"{rel}: non-green unit uses AI_B_0C without escape points: {entry[:120]}",
                                )
                                self.assertTrue(rel.endswith("ch04_events.c"), rel)
                                green_escape_count += 1
                            start = None
                    idx += 1
        self.assertEqual(green_escape_count, 4)


if __name__ == "__main__":
    unittest.main()
