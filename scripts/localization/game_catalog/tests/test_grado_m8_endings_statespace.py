"""Regression & qualification tests for Restoration of Grado M8 (#336 / TC-GRADO-M8-001)."""

from __future__ import annotations

import importlib.util
import json
import pathlib
import shutil
import subprocess
import tempfile
import unittest

REPO_ROOT = pathlib.Path(__file__).resolve().parents[4]


def _load_module(name: str, rel_path: str):
    spec = importlib.util.spec_from_file_location(name, REPO_ROOT / rel_path)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _eval_project_make_var(var_name: str, project: str, profile: str = "") -> list[str]:
    cmd = [
        "make", "--no-print-directory", "-s", "NODEP=1", "MODERN_DRY_RUN=1",
        f"FE8_PROJECT={project}",
        "--eval", f"print-grado-m8-var:; @echo $({var_name})",
        "print-grado-m8-var",
    ]
    if profile:
        cmd.append(f"FE8_PROJECT_PROFILE={profile}")
    cp = subprocess.run(cmd, cwd=REPO_ROOT, capture_output=True, text=True, check=True)
    return cp.stdout.strip().split()


class GradoM8EndingsStateSpaceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.verifier = _load_module(
            "grado_verify_m8_slice",
            "examples/restoration-of-grado/m8/verify_m8_slice.py",
        )

    def test_m8_catalog_74_ending_scenes_and_trilingual_render_probes(self) -> None:
        res = self.verifier.check_m8_catalog_and_74_scenes(REPO_ROOT)
        self.assertEqual(res["status"], "ok")
        self.assertEqual(res["m8_national_segments"], 161)
        self.assertEqual(res["ending_scenes_national"], 4)
        self.assertEqual(res["ending_scenes_character"], 26)
        self.assertEqual(res["ending_scenes_paired"], 44)
        self.assertEqual(res["ending_scenes_total"], 74)
        self.assertGreaterEqual(res["render_probe"]["probed_records"], 3009)
        self.assertLessEqual(res["render_probe"]["max_measured_px"], 240)

    def test_m8_native_c_78732_statespace_reachability_overlays_and_pairwise(self) -> None:
        res = self.verifier.check_native(REPO_ROOT)
        self.assertEqual(res["status"], "ok")
        self.assertEqual(res["national_combinations_verified"], 78732)
        self.assertEqual(res["reachability_vectors_verified"], 4608)
        self.assertEqual(res["overlay_domains_verified"], 14)
        self.assertGreaterEqual(res["overlay_bytecode_runs"], 220)
        self.assertEqual(res["pairwise_interactions_covered"], 324)
        self.assertTrue(res["exiled_no_replay_verified"])
        self.assertTrue(res["lund_abandoned_recovery_verified"])
        self.assertTrue(res["missing_direction_reopen_verified"])
        self.assertEqual(res["ending_scenes_total"], 74)
        for tid in (
            "TEST-END-ALL",
            "TEST-STATE-REACHABILITY",
            "TEST-STATE-OVERLAY",
            "TEST-END-OVERLAY",
            "TEST-END-COUNTRY",
            "TEST-END-CHAR",
            "TEST-END-PAIR",
            "TEST-STATE-PAIRWISE",
        ):
            self.assertIn(tid, res["tests"])

    def test_m8_evaluated_make_profile_isolation(self) -> None:
        m8_src = "examples/restoration-of-grado/src/chfinal_events.c"
        m8_gc = "src/gamecontrol.c=examples/restoration-of-grado/providers/gamecontrol.c"
        m8_ed = "src/ending_details.c=examples/restoration-of-grado/providers/ending_details.c"

        self.assertNotIn(m8_src, _eval_project_make_var("FE8_PROJECT_C_SOURCES", "default"))
        self.assertNotIn(m8_src, _eval_project_make_var("FE8_PROJECT_C_SOURCES", "restoration-of-grado", "reference"))
        self.assertIn(m8_src, _eval_project_make_var("FE8_PROJECT_C_SOURCES", "restoration-of-grado", "primary"))

        for prof_args in (("default",), ("restoration-of-grado", "reference")):
            repls = set(_eval_project_make_var("FE8_PROJECT_CODE_REPLACEMENTS", *prof_args))
            self.assertNotIn(m8_gc, repls)
            self.assertNotIn(m8_ed, repls)
        primary_repls = set(_eval_project_make_var("FE8_PROJECT_CODE_REPLACEMENTS", "restoration-of-grado", "primary"))
        self.assertIn(m8_gc, primary_repls)
        self.assertIn(m8_ed, primary_repls)

    def test_m8_negative_controls_missing_rom_and_retired_segment_rejection(self) -> None:
        build_dir = REPO_ROOT / "build"
        build_dir.mkdir(parents=True, exist_ok=True)

        # 1. Missing primary ROM/ELF fails closed in check_m8_emulator
        with tempfile.TemporaryDirectory(prefix="grado-m8-missing-rom-", dir=build_dir) as tmp:
            fake = pathlib.Path(tmp)
            with self.assertRaisesRegex(self.verifier.M8VerificationError, "missing built primary ROM or ELF"):
                self.verifier.check_m8_emulator(fake / "nope.gba", fake / "nope.elf", repo_root=REPO_ROOT)

        # 2. Retired M8 national ending segment ID cannot be re-emitted
        builder = _load_module(
            "build_grado_m8_endings",
            "examples/restoration-of-grado/data/build_grado_m8_endings.py",
        )
        with tempfile.TemporaryDirectory(prefix="grado-m8-retired-", dir=build_dir) as tmp:
            fake_root = pathlib.Path(tmp)
            (fake_root / "graphics/fonts").mkdir(parents=True)
            (fake_root / "graphics/fonts/grado").symlink_to(REPO_ROOT / "graphics/fonts/grado")
            text_dst = fake_root / "examples/restoration-of-grado/text"
            shutil.copytree(REPO_ROOT / "examples/restoration-of-grado/text", text_dst)
            bpath = text_dst / "bindings.json"
            bdoc = json.loads(bpath.read_text(encoding="utf-8"))
            target_seg = next(s for s in bdoc["segments"] if s["segment_id"] == "SCN-ENDING-CENTRAL-OPEN")
            bdoc["segments"] = [s for s in bdoc["segments"] if s["segment_id"] != "SCN-ENDING-CENTRAL-OPEN"]
            bdoc["retired_identities"].append({
                "segment_id": "SCN-ENDING-CENTRAL-OPEN",
                "msg_id": target_seg["msg_id"],
                "reason": "negative control: retired M8 segment must never be reactivated",
            })
            bpath.write_text(json.dumps(bdoc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            before_bytes = bpath.read_bytes()
            dummy_seg = [{
                "segment_id": "SCN-ENDING-CENTRAL-OPEN",
                "kind": "ending",
                "chapter": "CH-FINAL",
                "renderer": "box_dialogue_192",
                "condition": None,
                "speakers": ["NARRATION"],
                "source_ref": target_seg["source_ref"],
                "lqa_status": "ai-lqa-accepted",
                "en": "Test[A][X]",
                "ja": "帝国の夢[A][X]",
                "zh-Hans": "帝国之梦[A][X]",
            }]
            with self.assertRaisesRegex(ValueError, "SCN-ENDING-CENTRAL-OPEN"):
                builder.emit_m8_catalog_segments(dummy_seg, repo_root=fake_root)
            self.assertEqual(bpath.read_bytes(), before_bytes)

    def test_m8_target_rom_emulator_endings_reopen_exiled_and_trilingual(self) -> None:
        rom_path = REPO_ROOT / self.verifier.DEFAULT_PRIMARY_ROM
        elf_path = REPO_ROOT / self.verifier.DEFAULT_PRIMARY_ELF
        if not rom_path.is_file() or not elf_path.is_file():
            self.skipTest(f"primary release ROM not built at {rom_path}")
        res = self.verifier.check_m8_emulator(rom_path, elf_path, repo_root=REPO_ROOT)
        self.assertEqual(res["status"], "ok")
        for d in ("CENTRAL", "AUTONOMY", "FOREIGN", "RECKONING"):
            self.assertTrue(res["four_directions"][d]["mnc4_complete"])
            self.assertTrue(res["four_directions"][d]["character_endings_proc_active"])
        self.assertTrue(res["missing_direction_reopen"]["reopened_prompt"])
        self.assertEqual(res["missing_direction_reopen"]["committed_direction"], "FOREIGN")
        self.assertTrue(res["missing_direction_reopen"]["mnc4_complete"])
        self.assertEqual(res["exiled_no_replay"]["recovered_roderich"], "EXILED")
        self.assertEqual(res["exiled_no_replay"]["party_gold"], 4321)
        self.assertFalse(res["exiled_no_replay"]["silver_lance_replayed"])
        for loc in ("en", "ja", "zh-Hans"):
            self.assertTrue(res["trilingual"][loc]["box_dialogue_active"])
            self.assertTrue(res["trilingual"][loc]["mnc4_complete"])
            self.assertTrue(res["trilingual"][loc]["credits_active"])


if __name__ == "__main__":
    unittest.main()
