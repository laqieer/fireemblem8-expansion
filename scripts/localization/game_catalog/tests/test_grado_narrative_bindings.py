"""End-to-end validation for Restoration of Grado typed narrative bindings (#316 / TC-GRADO-NARRATIVE-001)."""

from __future__ import annotations

import importlib.util
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from scripts.localization.game_catalog.build import (
    admit_english_catalog,
    build_game_catalog,
    write_build,
)
from scripts.localization.game_catalog.model import GameCatalogError
from scripts.localization.game_locales.width_contract import load_width_metrics

ROOT = Path(__file__).resolve().parents[4]
GRADO_TEXT_DIR = ROOT / "examples/restoration-of-grado/text"


def _load_grado_adapter():
    spec = importlib.util.spec_from_file_location(
        "grado_narrative_adapter",
        GRADO_TEXT_DIR / "adapter.py",
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _write_compile_context(
    out_dir: Path,
    *,
    compiler: str,
    consumers_c: Path,
) -> Path:
    ctx_path = out_dir / "compile_context.json"
    obj_path = out_dir / "grado_consumers.o"
    ctx_path.write_text(
        json.dumps({
            "schema_version": 1,
            "kind": "fe8-selected-text-inputs",
            "source_root": str(ROOT),
            "linker": shutil.which("arm-none-eabi-ld") or "arm-none-eabi-ld",
            "units": [
                {
                    "logical_source": "src/grado_consumers.c",
                    "selected_source": str(consumers_c),
                    "compiler_input": str(consumers_c),
                    "object": str(obj_path),
                    "compiler_argv": [
                        compiler,
                        "-std=gnu99",
                        "-mcpu=arm7tdmi",
                        "-mthumb",
                        "-mthumb-interwork",
                        "-DMODERN=1",
                        "-Iinclude",
                        "-I.",
                        f"-I{out_dir}",
                        "-O0",
                        "-g2",
                        "-c",
                        str(consumers_c),
                        "-o",
                        str(obj_path),
                    ],
                    "preprocessor_argv": [],
                }
            ],
        }),
        encoding="utf-8",
    )
    return ctx_path


def _grado_committed_font_metrics() -> dict:
    """Load real committed #326 Grado CJK font metrics from graphics/fonts/grado/."""
    import struct

    en_sys = dict(load_width_metrics(ROOT, locale="en", style="system").ascii_widths)
    en_talk = dict(load_width_metrics(ROOT, locale="en", style="talk").ascii_widths)
    grado_dir = ROOT / "graphics/fonts/grado"
    localized: dict[str, dict[str, dict[int, int]]] = {}
    for locale in ("ja", "zh-Hans"):
        localized[locale] = {}
        for style in ("system", "talk"):
            cp_raw = (grado_dir / f"{locale}.{style}.codepoints.u32le").read_bytes()
            w_raw = (grado_dir / f"{locale}.{style}.widths.u8").read_bytes()
            count = len(w_raw)
            assert len(cp_raw) == count * 4
            cps = struct.unpack(f"<{count}I", cp_raw)
            localized[locale][style] = {cp: int(w) for cp, w in zip(cps, w_raw)}
    return {
        "inputs": {"source": "graphics/fonts/grado"},
        "ascii": {"system": en_sys, "talk": en_talk},
        "localized": localized,
    }


def _copy_text_dir(dst: Path) -> Path:
    dst.mkdir(parents=True, exist_ok=True)
    for name in (
        "bindings.json",
        "textdefs.txt",
        "catalog.en.json",
        "catalog.ja.json",
        "catalog.zh-Hans.json",
    ):
        shutil.copy2(GRADO_TEXT_DIR / name, dst / name)
    return dst


class GradoNarrativeHostTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.adapter = _load_grado_adapter()

    def test_positive_bindings_deterministic_emission_textprocess_and_in_range_retirement(self):
        info = self.adapter.validate_grado_bindings(GRADO_TEXT_DIR, repo_root=ROOT)
        self.assertEqual(info["target_count"], 1006)
        self.assertEqual(info["segment_count"], 1005)

        # Verify reserved support/ending namespaces & short UI graphic-carrier separation.
        namespaces = info["bindings"]["reserved_namespaces"]
        self.assertEqual(namespaces["support"]["prefix"], "SUP-")
        self.assertEqual(namespaces["ending"]["prefix"], "END-")
        self.assertTrue(all(r["graphic_carrier"] is False for r in info["bindings"]["short_ui_resources"]))

        # Verify independent locale-specific page breaks alongside identical BreakTalk continuations.
        pc = info["page_counts"]
        self.assertNotEqual(pc["en"]["SCN-CH00-OPEN-01"], pc["zh-Hans"]["SCN-CH00-OPEN-01"])
        distinct_paginated = [
            sid for sid in pc["en"]
            if len({pc["en"][sid], pc["ja"][sid], pc["zh-Hans"][sid]}) > 1
        ]
        self.assertGreaterEqual(len(distinct_paginated), 1)

        tracked_msg_h_before = (ROOT / "include/constants/msg.h").read_bytes()
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            out_a = work / "emit_a"
            out_b = work / "emit_b"
            files_a = self.adapter.emit_grado_build_inputs(GRADO_TEXT_DIR, out_a, repo_root=ROOT)
            files_b = self.adapter.emit_grado_build_inputs(GRADO_TEXT_DIR, out_b, repo_root=ROOT)

            # Deterministic build-local emission across independent directories (ALL emitted artifacts).
            self.assertEqual(set(files_a.keys()), set(files_b.keys()))
            for key in sorted(files_a.keys()):
                self.assertEqual(files_a[key].read_bytes(), files_b[key].read_bytes(), f"non-deterministic {key}")

            # 1. Real textprocess.py compilation (without touching tracked include/constants/msg.h).
            for out_dir, files in ((out_a, files_a), (out_b, files_b)):
                res = subprocess.run(
                    [
                        sys.executable,
                        str(ROOT / "scripts/texttools/textprocess.py"),
                        str(files["texts"]),
                        str(GRADO_TEXT_DIR / "textdefs.txt"),
                        str(out_dir / "msg_data.c"),
                        str(out_dir / "msg.h"),
                        "utf8",
                    ],
                    cwd=ROOT,
                    capture_output=True,
                    text=True,
                    check=False,
                )
                self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
            self.assertEqual((out_a / "msg_data.c").read_bytes(), (out_b / "msg_data.c").read_bytes())
            self.assertEqual((out_a / "msg.h").read_bytes(), (out_b / "msg.h").read_bytes())
            self.assertEqual((ROOT / "include/constants/msg.h").read_bytes(), tracked_msg_h_before)

            # 2. In-range retirement preserves higher msg_id stability via empty [X] tombstone.
            ret_dir = _copy_text_dir(work / "in_range_retire")
            b_ret = json.loads((ret_dir / "bindings.json").read_text(encoding="utf-8"))
            retired_seg = b_ret["segments"].pop(0)  # UI-TITLE-CH-00 (0x0001)
            b_ret["retired_identities"].append({
                "segment_id": retired_seg["segment_id"],
                "msg_id": retired_seg["msg_id"],
                "reason": "In-range retirement tombstone check",
            })
            b_ret["short_ui_resources"] = [
                r for r in b_ret["short_ui_resources"] if r["segment_id"] != retired_seg["segment_id"]
            ]
            (ret_dir / "bindings.json").write_text(json.dumps(b_ret, ensure_ascii=False), encoding="utf-8")
            for loc in ("en", "ja", "zh-Hans"):
                c_doc = json.loads((ret_dir / f"catalog.{loc}.json").read_text(encoding="utf-8"))
                del c_doc["strings"][retired_seg["segment_id"]]
                c_doc["segment_count"] = len(c_doc["strings"])
                (ret_dir / f"catalog.{loc}.json").write_text(json.dumps(c_doc, ensure_ascii=False), encoding="utf-8")
            ret_out = work / "in_range_retire_out"
            ret_files = self.adapter.emit_grado_build_inputs(ret_dir, ret_out, repo_root=ROOT)
            self.assertIn("GRADO_RETIRED_0001", ret_files["aliases_header"].read_text(encoding="utf-8"))
            self.assertIn("0x0002", ret_files["aliases_header"].read_text(encoding="utf-8"))
            # Parse the retired text stream through real textprocess.py + english_source loader and assert
            # slot 0x0001 is an empty tombstone while every surviving segment keeps its exact unchanged ID.
            ret_tp = subprocess.run(
                [
                    sys.executable,
                    str(ROOT / "scripts/texttools/textprocess.py"),
                    str(ret_files["texts"]),
                    str(GRADO_TEXT_DIR / "textdefs.txt"),
                    str(ret_out / "msg_data.c"),
                    str(ret_out / "msg.h"),
                    "utf8",
                ],
                cwd=ROOT,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(ret_tp.returncode, 0, ret_tp.stdout + ret_tp.stderr)
            from scripts.localization.game_catalog.english_source import load_english_source_entries
            orig_entries = load_english_source_entries(
                files_a["texts"], GRADO_TEXT_DIR / "textdefs.txt", target_count=1006
            )
            ret_entries = load_english_source_entries(
                ret_files["texts"], GRADO_TEXT_DIR / "textdefs.txt", target_count=1006
            )
            self.assertEqual(len(ret_entries), 1006)
            self.assertEqual(ret_entries[1].encoded_bytes, b"\x00")
            for seg in b_ret["segments"]:
                tid = int(seg["msg_id"], 16)
                self.assertEqual(
                    ret_entries[tid].encoded_bytes,
                    orig_entries[tid].encoded_bytes,
                    f"segment {seg['segment_id']} shifted or drifted at 0x{tid:04X}",
                )
            ret_hdr = (ret_out / "msg.h").read_text(encoding="utf-8")
            self.assertIn("#define GRADO_RETIRED_0001 0x0001", ret_hdr)
            self.assertIn("#define GRADO_MSG_UI_TITLE_CH_02 0x0002", ret_hdr)
            self.assertIn("#define MSG_COUNT 0x03EE", ret_hdr)

    def test_negative_controls_reject_invalid_bindings_and_catalogs(self):
        GradoNarrativeError = self.adapter.GradoNarrativeError
        with tempfile.TemporaryDirectory() as tmp:
            root_tmp = Path(tmp)

            # 1. Missing translation key in ja.
            d = _copy_text_dir(root_tmp / "missing_key")
            cat = json.loads((d / "catalog.ja.json").read_text(encoding="utf-8"))
            del cat["strings"]["SCN-CH00-OPEN-01"]
            cat["segment_count"] = len(cat["strings"])
            (d / "catalog.ja.json").write_text(json.dumps(cat, ensure_ascii=False), encoding="utf-8")
            with self.assertRaisesRegex(GradoNarrativeError, "missing translation"):
                self.adapter.validate_grado_bindings(d, repo_root=ROOT)

            # 2. Reused retired msg_id (0x0FFF) and reused retired segment_id.
            d = _copy_text_dir(root_tmp / "retired_id")
            b = json.loads((d / "bindings.json").read_text(encoding="utf-8"))
            b["segments"][0]["msg_id"] = "0x0FFF"
            (d / "bindings.json").write_text(json.dumps(b, ensure_ascii=False), encoding="utf-8")
            with self.assertRaisesRegex(GradoNarrativeError, "retired msg_id"):
                self.adapter.validate_grado_bindings(d, repo_root=ROOT)

            d = _copy_text_dir(root_tmp / "retired_seg")
            b = json.loads((d / "bindings.json").read_text(encoding="utf-8"))
            b["segments"][0]["segment_id"] = "SCN-CH00-LEGACY-PLACEHOLDER-000"
            (d / "bindings.json").write_text(json.dumps(b, ensure_ascii=False), encoding="utf-8")
            with self.assertRaisesRegex(GradoNarrativeError, "retired segment_id"):
                self.adapter.validate_grado_bindings(d, repo_root=ROOT)

            # 3. Missing retained slot 0x0000 or claiming 0x0000.
            d = _copy_text_dir(root_tmp / "drop_slot0")
            b = json.loads((d / "bindings.json").read_text(encoding="utf-8"))
            del b["required_slots"]["0x0000"]
            (d / "bindings.json").write_text(json.dumps(b, ensure_ascii=False), encoding="utf-8")
            with self.assertRaisesRegex(GradoNarrativeError, "must retain 0x0000"):
                self.adapter.validate_grado_bindings(d, repo_root=ROOT)

            d = _copy_text_dir(root_tmp / "claim_slot0")
            b = json.loads((d / "bindings.json").read_text(encoding="utf-8"))
            b["segments"][0]["msg_id"] = "0x0000"
            (d / "bindings.json").write_text(json.dumps(b, ensure_ascii=False), encoding="utf-8")
            with self.assertRaisesRegex(GradoNarrativeError, "cannot claim retained required slot 0x0000"):
                self.adapter.validate_grado_bindings(d, repo_root=ROOT)

            # 4. Incomplete short_ui_resources, graphic_carrier=true, or surface/renderer mismatch.
            d = _copy_text_dir(root_tmp / "short_ui_missing")
            b = json.loads((d / "bindings.json").read_text(encoding="utf-8"))
            b["short_ui_resources"].pop()
            (d / "bindings.json").write_text(json.dumps(b, ensure_ascii=False), encoding="utf-8")
            with self.assertRaisesRegex(GradoNarrativeError, "short_ui_resources missing UI-"):
                self.adapter.validate_grado_bindings(d, repo_root=ROOT)

            d = _copy_text_dir(root_tmp / "short_ui_graphic")
            b = json.loads((d / "bindings.json").read_text(encoding="utf-8"))
            b["short_ui_resources"][0]["graphic_carrier"] = True
            (d / "bindings.json").write_text(json.dumps(b, ensure_ascii=False), encoding="utf-8")
            with self.assertRaisesRegex(GradoNarrativeError, "graphic_carrier=false"):
                self.adapter.validate_grado_bindings(d, repo_root=ROOT)

            d = _copy_text_dir(root_tmp / "surface_renderer_mismatch")
            b = json.loads((d / "bindings.json").read_text(encoding="utf-8"))
            for seg in b["segments"]:
                if seg["segment_id"] == "UI-NAME-BOSS-CH00-RAIDER":
                    seg["renderer"] = "system_default_240"
                    break
            (d / "bindings.json").write_text(json.dumps(b, ensure_ascii=False), encoding="utf-8")
            with self.assertRaisesRegex(GradoNarrativeError, "requires kind='ui_name', renderer='character_name_40'"):
                self.adapter.validate_grado_bindings(d, repo_root=ROOT)

            # 5. Unknown portrait operand, unbound valid FID, and raw [LoadFace] bytes.
            d = _copy_text_dir(root_tmp / "bad_portrait")
            cat = json.loads((d / "catalog.en.json").read_text(encoding="utf-8"))
            cat["strings"]["SCN-CH00-OPEN-01"] = "[OpenMidLeft][LoadFace][FID_NotARealPortrait]Hi[A][BreakTalk]Bye[A][X]"
            (d / "catalog.en.json").write_text(json.dumps(cat, ensure_ascii=False), encoding="utf-8")
            with self.assertRaisesRegex(GradoNarrativeError, "unknown portrait operand"):
                self.adapter.validate_grado_bindings(d, repo_root=ROOT)

            d = _copy_text_dir(root_tmp / "unbound_fid")
            cat = json.loads((d / "catalog.en.json").read_text(encoding="utf-8"))
            cat["strings"]["SCN-CH00-RETREAT-DUESSEL"] = "[OpenFarLeft][LoadFace][FID_Knoll]Unbound[A][X]"
            (d / "catalog.en.json").write_text(json.dumps(cat, ensure_ascii=False), encoding="utf-8")
            with self.assertRaisesRegex(GradoNarrativeError, "not bound by segment speakers"):
                self.adapter.validate_grado_bindings(d, repo_root=ROOT)

            d = _copy_text_dir(root_tmp / "raw_loadface")
            cat = json.loads((d / "catalog.en.json").read_text(encoding="utf-8"))
            cat["strings"]["SCN-CH00-RETREAT-DUESSEL"] = "[OpenFarLeft][LoadFace]ABRaw[A][X]"
            (d / "catalog.en.json").write_text(json.dumps(cat, ensure_ascii=False), encoding="utf-8")
            with self.assertRaisesRegex(GradoNarrativeError, r"\[LoadFace\] must be immediately followed"):
                self.adapter.validate_grado_bindings(d, repo_root=ROOT)

            # 6. Invalid conditions: unknown field, one-hot used in flag_set, null inside all_of,
            #    meta-speaker unit, and cross-chapter chapter-scoped flags (top-level and nested in all_of).
            for label, bad_cond, expected_re in (
                ("unknown_flag", {"kind": "flag_set", "field": "GRADO_FLAG_DOES_NOT_EXIST"}, "unknown Grado flag field"),
                ("cross_chapter_flag", {"kind": "flag_set", "field": "GRADO_FLAG_CH02_CIVIC"}, "GRADO_STATE_VALUE_CHAPTER"),
                (
                    "cross_chapter_all_of",
                    {
                        "kind": "all_of",
                        "predicates": [
                            {"kind": "flag_set", "field": "GRADO_FLAG_CH00_WARN"},
                            {"kind": "flag_set", "field": "GRADO_FLAG_CH02_CIVIC"},
                        ],
                    },
                    "GRADO_STATE_VALUE_CHAPTER",
                ),
                ("onehot_flag", {"kind": "flag_set", "field": "GRADO_STATE_LEGITIMACY"}, "boolean/monotonic"),
                ("null_all_of", {"kind": "all_of", "predicates": [None, None]}, "cannot be null"),
                ("meta_unit", {"kind": "unit_alive", "unit": "NARRATION"}, "unknown unit operand"),
            ):
                d = _copy_text_dir(root_tmp / f"cond_{label}")
                b = json.loads((d / "bindings.json").read_text(encoding="utf-8"))
                b["segments"][0]["condition"] = bad_cond
                (d / "bindings.json").write_text(json.dumps(b, ensure_ascii=False), encoding="utf-8")
                with self.assertRaisesRegex(GradoNarrativeError, expected_re):
                    self.adapter.validate_grado_bindings(d, repo_root=ROOT)

            # 7. Placeholder / MT marker, empty active translation, & copied base-game FE8U story rejection.
            d = _copy_text_dir(root_tmp / "placeholder")
            cat = json.loads((d / "catalog.zh-Hans.json").read_text(encoding="utf-8"))
            cat["strings"]["UI-TITLE-CH-00"] = "待译标题[X]"
            (d / "catalog.zh-Hans.json").write_text(json.dumps(cat, ensure_ascii=False), encoding="utf-8")
            with self.assertRaisesRegex(GradoNarrativeError, "placeholder"):
                self.adapter.validate_grado_bindings(d, repo_root=ROOT)

            d = _copy_text_dir(root_tmp / "empty_active")
            cat = json.loads((d / "catalog.ja.json").read_text(encoding="utf-8"))
            cat["strings"]["SCN-CH00-OMEN-FLAG"] = "[X]"
            (d / "catalog.ja.json").write_text(json.dumps(cat, ensure_ascii=False), encoding="utf-8")
            with self.assertRaisesRegex(GradoNarrativeError, "no rendered content"):
                self.adapter.validate_grado_bindings(d, repo_root=ROOT)

            # [G]-only rendered number substitution must be accepted on Talk segments
            # and rejected on box_dialogue_192 (BoxDialogueInterpreter_Main ignores 0x05).
            d = _copy_text_dir(root_tmp / "g_only_talk")
            b = json.loads((d / "bindings.json").read_text(encoding="utf-8"))
            for seg in b["segments"]:
                if seg["segment_id"] == "SCN-WM-CH00.PART1":
                    seg["renderer"] = "talk_dialogue_240"
                    break
            (d / "bindings.json").write_text(json.dumps(b, ensure_ascii=False), encoding="utf-8")
            for loc in ("en", "ja", "zh-Hans"):
                p = d / f"catalog.{loc}.json"
                cat = json.loads(p.read_text(encoding="utf-8"))
                cat["strings"]["SCN-WM-CH00.PART1"] = "[G][X]"
                p.write_text(json.dumps(cat, ensure_ascii=False), encoding="utf-8")
            self.adapter.validate_grado_bindings(d, repo_root=ROOT)

            # English [TAB] emits native 0x81 0x40 matching tokenize_payload(..., native_english=True).
            d = _copy_text_dir(root_tmp / "en_tab_spacing")
            cat = json.loads((d / "catalog.en.json").read_text(encoding="utf-8"))
            cat["strings"]["SCN-CH00-RETREAT-DUESSEL"] = "[OpenFarLeft][LoadFace][FID_Duessel][TAB]Hello[A][X]"
            (d / "catalog.en.json").write_text(json.dumps(cat, ensure_ascii=False), encoding="utf-8")
            self.adapter.validate_grado_bindings(d, repo_root=ROOT)

            # Unsupported internal [.] (0x1F) in Talk must be rejected (use [....]..[.......]).
            d = _copy_text_dir(root_tmp / "talk_dot_pause")
            cat = json.loads((d / "catalog.en.json").read_text(encoding="utf-8"))
            cat["strings"]["SCN-CH00-RETREAT-DUESSEL"] = "[OpenFarLeft][LoadFace][FID_Duessel]Wait.[.]Go.[A][X]"
            (d / "catalog.en.json").write_text(json.dumps(cat, ensure_ascii=False), encoding="utf-8")
            with self.assertRaisesRegex(GradoNarrativeError, r"0x1F|unsupported.*control"):
                self.adapter.validate_grado_bindings(d, repo_root=ROOT)

            d = _copy_text_dir(root_tmp / "g_in_box")
            for loc in ("en", "ja", "zh-Hans"):
                p = d / f"catalog.{loc}.json"
                cat = json.loads(p.read_text(encoding="utf-8"))
                cat["strings"]["SCN-CH00-OMEN-FLAG"] = "[G][X]"
                p.write_text(json.dumps(cat, ensure_ascii=False), encoding="utf-8")
            with self.assertRaisesRegex(GradoNarrativeError, "extended control 0x80 0x05 is unsupported by renderer 'box_dialogue_192'"):
                self.adapter.validate_grado_bindings(d, repo_root=ROOT)

            # Eye/blink control without a loaded face in the active slot (including after [ClearFace]) must be rejected.
            d = _copy_text_dir(root_tmp / "wink_unloaded")
            b = json.loads((d / "bindings.json").read_text(encoding="utf-8"))
            for seg in b["segments"]:
                if seg["segment_id"] == "SCN-WM-CH00.PART1":
                    seg["renderer"] = "talk_dialogue_240"
                    break
            (d / "bindings.json").write_text(json.dumps(b, ensure_ascii=False), encoding="utf-8")
            for loc in ("en", "ja", "zh-Hans"):
                p = d / f"catalog.{loc}.json"
                cat = json.loads(p.read_text(encoding="utf-8"))
                cat["strings"]["SCN-WM-CH00.PART1"] = "[OpenMidLeft][Wink]Hi[A][X]"
                p.write_text(json.dumps(cat, ensure_ascii=False), encoding="utf-8")
            with self.assertRaisesRegex(GradoNarrativeError, "requires a loaded face in the active slot"):
                self.adapter.validate_grado_bindings(d, repo_root=ROOT)

            d = _copy_text_dir(root_tmp / "eyes_after_clear")
            for loc in ("en", "ja", "zh-Hans"):
                p = d / f"catalog.{loc}.json"
                cat = json.loads(p.read_text(encoding="utf-8"))
                cat["strings"]["SCN-CH00-RETREAT-DUESSEL"] = "[OpenFarLeft][LoadFace][FID_Duessel]Hi[ClearFace][CloseEyes]Bye[A][X]"
                p.write_text(json.dumps(cat, ensure_ascii=False), encoding="utf-8")
            with self.assertRaisesRegex(GradoNarrativeError, "requires a loaded face in the active slot"):
                self.adapter.validate_grado_bindings(d, repo_root=ROOT)

            # Unsupported [SetName] (0x80 0x23) in Talk dialogue must be rejected.
            d = _copy_text_dir(root_tmp / "setname_talk")
            for loc in ("en", "ja", "zh-Hans"):
                p = d / f"catalog.{loc}.json"
                cat = json.loads(p.read_text(encoding="utf-8"))
                cat["strings"]["SCN-WM-CH00.PART1"] = "[SetName]Amelia[NL]Hi[A][X]"
                p.write_text(json.dumps(cat, ensure_ascii=False), encoding="utf-8")
            with self.assertRaisesRegex(GradoNarrativeError, "extended control 0x80 0x23 is unsupported"):
                self.adapter.validate_grado_bindings(d, repo_root=ROOT)

            # MoveTalkFace swaps faces into an occupied destination (keeping source occupied),
            # while moving into an empty destination clears source occupancy.
            d = _copy_text_dir(root_tmp / "move_swap_occupied")
            for loc in ("en", "ja", "zh-Hans"):
                p = d / f"catalog.{loc}.json"
                cat = json.loads(p.read_text(encoding="utf-8"))
                cat["strings"]["SCN-CH00-OPEN-01"] = (
                    "[OpenFarLeft][LoadFace][FID_Duessel]"
                    "[OpenMidLeft][LoadFace][FID_Amelia]"
                    "[OpenFarLeft][MoveMidLeft][OpenFarLeft][Wink]Swap[A][BreakTalk]Done[A][X]"
                )
                p.write_text(json.dumps(cat, ensure_ascii=False), encoding="utf-8")
            self.adapter.validate_grado_bindings(d, repo_root=ROOT)

            d = _copy_text_dir(root_tmp / "move_to_empty")
            for loc in ("en", "ja", "zh-Hans"):
                p = d / f"catalog.{loc}.json"
                cat = json.loads(p.read_text(encoding="utf-8"))
                cat["strings"]["SCN-CH00-RETREAT-DUESSEL"] = (
                    "[OpenFarLeft][LoadFace][FID_Duessel]"
                    "[MoveMidLeft][OpenFarLeft][Wink]Empty[A][X]"
                )
                p.write_text(json.dumps(cat, ensure_ascii=False), encoding="utf-8")
            with self.assertRaisesRegex(GradoNarrativeError, "requires a loaded face in the active slot"):
                self.adapter.validate_grado_bindings(d, repo_root=ROOT)

            # Nonzero continuations on a non-talk renderer (no resume call emitted) must be rejected.
            d = _copy_text_dir(root_tmp / "box_continuation")
            b = json.loads((d / "bindings.json").read_text(encoding="utf-8"))
            for seg in b["segments"]:
                if seg["segment_id"] == "SCN-CH00-OMEN-FLAG":
                    seg["continuations"] = 1
                    break
            (d / "bindings.json").write_text(json.dumps(b, ensure_ascii=False), encoding="utf-8")
            for loc in ("en", "ja", "zh-Hans"):
                p = d / f"catalog.{loc}.json"
                cat = json.loads(p.read_text(encoding="utf-8"))
                cat["strings"]["SCN-CH00-OMEN-FLAG"] = "Line A[BreakTalk]Line B[X]"
                p.write_text(json.dumps(cat, ensure_ascii=False), encoding="utf-8")
            with self.assertRaisesRegex(GradoNarrativeError, "does not emit a continuation resume sequence"):
                self.adapter.validate_grado_bindings(d, repo_root=ROOT)

            # Leading '#' in English text must be escaped as [HASH] so textprocess preserves exact target_count.
            d = _copy_text_dir(root_tmp / "leading_hash")
            cat = json.loads((d / "catalog.en.json").read_text(encoding="utf-8"))
            cat["strings"]["UI-TITLE-CH-00"] = "#1 Funeral of an Empire[X]"
            (d / "catalog.en.json").write_text(json.dumps(cat, ensure_ascii=False), encoding="utf-8")
            emitted_hash = self.adapter.emit_grado_build_inputs(d, root_tmp / "out_hash", repo_root=ROOT)
            from scripts.texttools.textprocess import parse_source_messages
            parsed_msgs = parse_source_messages(str(emitted_hash["texts"]))
            self.assertEqual(len(parsed_msgs), 1006)
            self.assertIn("[HASH]1 Funeral of an Empire[X]", emitted_hash["texts"].read_text(encoding="utf-8"))

            # HelpBox character description rejects unsupported dialogue controls ([A]) and >3 lines.
            d = _copy_text_dir(root_tmp / "desc_bad_ctrl")
            for loc in ("en", "ja", "zh-Hans"):
                p = d / f"catalog.{loc}.json"
                cat = json.loads(p.read_text(encoding="utf-8"))
                cat["strings"]["UI-DESC-CHAR-ODO"] = "Line 1[NL]Line 2[A][X]"
                p.write_text(json.dumps(cat, ensure_ascii=False), encoding="utf-8")
            with self.assertRaisesRegex(GradoNarrativeError, r"unsupported in HelpBox character description"):
                self.adapter.validate_grado_bindings(d, repo_root=ROOT)

            d = _copy_text_dir(root_tmp / "vanilla_copy")
            cat = json.loads((d / "catalog.en.json").read_text(encoding="utf-8"))
            cat["strings"]["SCN-CH00-OMEN-FLAG"] = "In an age long past, evil flooded over the land.[A][X]"
            (d / "catalog.en.json").write_text(json.dumps(cat, ensure_ascii=False), encoding="utf-8")
            with self.assertRaisesRegex(GradoNarrativeError, "copied base-game FE8U story"):
                self.adapter.validate_grado_bindings(d, repo_root=ROOT)

            # 8. Control-stream & CJK bypasses: BreakTalk mismatch, LoadOverworldFaces alias,
            #    locale-specific [Yes] gameplay control, stray bracket, embedded [X], newline injection, FID drift.
            d = _copy_text_dir(root_tmp / "break_mismatch")
            cat = json.loads((d / "catalog.ja.json").read_text(encoding="utf-8"))
            cat["strings"]["SCN-CH00-OPEN-01"] = cat["strings"]["SCN-CH00-OPEN-01"].replace("[BreakTalk]", "")
            (d / "catalog.ja.json").write_text(json.dumps(cat, ensure_ascii=False), encoding="utf-8")
            with self.assertRaisesRegex(GradoNarrativeError, r"\[BreakTalk\] count 0 != declared continuations 1"):
                self.adapter.validate_grado_bindings(d, repo_root=ROOT)

            d = _copy_text_dir(root_tmp / "load_ow_faces")
            b = json.loads((d / "bindings.json").read_text(encoding="utf-8"))
            for seg in b["segments"]:
                if seg["segment_id"] == "SCN-WM-CH00.PART1":
                    seg["renderer"] = "talk_dialogue_240"
                    break
            (d / "bindings.json").write_text(json.dumps(b, ensure_ascii=False), encoding="utf-8")
            cat = json.loads((d / "catalog.ja.json").read_text(encoding="utf-8"))
            cat["strings"]["SCN-WM-CH00.PART1"] = "テスト[LoadOverworldFaces][A][X]"
            (d / "catalog.ja.json").write_text(json.dumps(cat, ensure_ascii=False), encoding="utf-8")
            with self.assertRaisesRegex(GradoNarrativeError, r"\[BreakTalk\] count 1 != declared continuations 0"):
                self.adapter.validate_grado_bindings(d, repo_root=ROOT)

            d = _copy_text_dir(root_tmp / "locale_yes_choice")
            cat = json.loads((d / "catalog.ja.json").read_text(encoding="utf-8"))
            cat["strings"]["SCN-CH00-BATTLE-RAIDER.OTHER"] = (
                cat["strings"]["SCN-CH00-BATTLE-RAIDER.OTHER"][:-3] + "[Yes][X]"
            )
            (d / "catalog.ja.json").write_text(json.dumps(cat, ensure_ascii=False), encoding="utf-8")
            with self.assertRaisesRegex(GradoNarrativeError, "semantic control sequence"):
                self.adapter.validate_grado_bindings(d, repo_root=ROOT)

            for label, loc, seg_k, bad_val, expected_re in (
                ("stray_rbracket", "ja", "UI-TITLE-CH-00", "帝国の]葬儀[X]", "stray closing bracket"),
                ("embedded_nul", "ja", "UI-TITLE-CH-00", "帝国の[X]葬儀[X]", "embedded NUL"),
                ("newline_inject", "en", "UI-TITLE-CH-00", "Title\n## INJECTED\nBad[X]", "physical newlines"),
                ("en_non_ascii", "en", "UI-TITLE-CH-00", "Funeral — 葬礼[X]", "non-ASCII"),
                ("ja_fid_drift", "ja", "SCN-CH00-END-01.PART1", "[OpenMidLeft][LoadFace][FID_Amelia]顔違い[A][X]", "portrait sequence"),
            ):
                d = _copy_text_dir(root_tmp / f"ctrl_{label}")
                cat = json.loads((d / f"catalog.{loc}.json").read_text(encoding="utf-8"))
                cat["strings"][seg_k] = bad_val
                (d / f"catalog.{loc}.json").write_text(json.dumps(cat, ensure_ascii=False), encoding="utf-8")
                with self.assertRaisesRegex(GradoNarrativeError, expected_re):
                    self.adapter.validate_grado_bindings(d, repo_root=ROOT)

            # 9. Round-5 engine-fidelity controls:
            # 9a. 5th concurrent face slot rejected (FACE_SLOT_COUNT == 4, include/face.h:4),
            #     while replacing an already-loaded slot in a 4-face scene succeeds.
            d = _copy_text_dir(root_tmp / "five_faces")
            for loc in ("en", "ja", "zh-Hans"):
                cat = json.loads((d / f"catalog.{loc}.json").read_text(encoding="utf-8"))
                old_s = cat["strings"]["SCN-CH00-OPEN-01"]
                new_s = old_s.replace(
                    "[OpenMidRight][LoadFace][FID_ONeill]",
                    "[OpenFarRight][LoadFace][FID_ONeill]",
                    1,
                )
                self.assertNotEqual(new_s, old_s)
                cat["strings"]["SCN-CH00-OPEN-01"] = new_s
                (d / f"catalog.{loc}.json").write_text(json.dumps(cat, ensure_ascii=False), encoding="utf-8")
            with self.assertRaisesRegex(GradoNarrativeError, r"exceeds 4 physical face slots"):
                self.adapter.validate_grado_bindings(d, repo_root=ROOT)

            # 9b. Special-prefix-only substitution [Item] (0x80 0x22) rejected on talk_dialogue_240
            #     (StartTalkMsg does not run String_ExpandNames; TalkInterpret drops remaining text).
            d = _copy_text_dir(root_tmp / "talk_item")
            for loc in ("en", "ja", "zh-Hans"):
                cat = json.loads((d / f"catalog.{loc}.json").read_text(encoding="utf-8"))
                cat["strings"]["SCN-CH00-RETREAT-DUESSEL"] = (
                    "[OpenFarLeft][LoadFace][FID_Duessel]Before[Item]After[A][X]"
                )
                (d / f"catalog.{loc}.json").write_text(json.dumps(cat, ensure_ascii=False), encoding="utf-8")
            with self.assertRaisesRegex(GradoNarrativeError, r"extended control 0x80 0x22 is unsupported"):
                self.adapter.validate_grado_bindings(d, repo_root=ROOT)

            # 9c. Unsupported single-byte controls ([BuySell] 0x1A) rejected on box_dialogue_192 & system_default_240.
            for label, seg_k in (("box_buysell", "SCN-CH00-OMEN-FLAG"), ("sys_buysell", "UI-TITLE-CH-00")):
                d = _copy_text_dir(root_tmp / label)
                for loc in ("en", "ja", "zh-Hans"):
                    cat = json.loads((d / f"catalog.{loc}.json").read_text(encoding="utf-8"))
                    cat["strings"][seg_k] = "Hello[BuySell][X]"
                    (d / f"catalog.{loc}.json").write_text(json.dumps(cat, ensure_ascii=False), encoding="utf-8")
                with self.assertRaisesRegex(GradoNarrativeError, r"single-byte control 0x1A is unsupported"):
                    self.adapter.validate_grado_bindings(d, repo_root=ROOT)

            # 9d. Positive control: TalkInterpret supports [NormalPrint] (0x12) and [FastPrint] (0x13)
            #     before its main switch (src/scene.c:749-770).
            d = _copy_text_dir(root_tmp / "talk_normal_print")
            for loc in ("en", "ja", "zh-Hans"):
                cat = json.loads((d / f"catalog.{loc}.json").read_text(encoding="utf-8"))
                cat["strings"]["SCN-CH00-RETREAT-DUESSEL"] = (
                    "[OpenFarLeft][LoadFace][FID_Duessel][NormalPrint]Hello[A][X]"
                )
                (d / f"catalog.{loc}.json").write_text(json.dumps(cat, ensure_ascii=False), encoding="utf-8")
            self.adapter.validate_grado_bindings(d, repo_root=ROOT)

            # 9e. Negative controls: mixing NARRATION/SYSTEM with portrait speakers or rendering
            #     talk_dialogue_240 text without an active loaded face fails closed (4913131690).
            d = _copy_text_dir(root_tmp / "mixed_narration_speaker")
            b = json.loads((d / "bindings.json").read_text(encoding="utf-8"))
            for seg in b["segments"]:
                if seg["segment_id"] == "SCN-CH00-OPEN-01":
                    seg["speakers"] = ["NARRATION", *seg["speakers"]]
                    break
            (d / "bindings.json").write_text(json.dumps(b, ensure_ascii=False), encoding="utf-8")
            with self.assertRaisesRegex(GradoNarrativeError, r"cannot mix speakerless"):
                self.adapter.validate_grado_bindings(d, repo_root=ROOT)

            d = _copy_text_dir(root_tmp / "talk_text_without_face")
            for loc in ("en", "ja", "zh-Hans"):
                cat = json.loads((d / f"catalog.{loc}.json").read_text(encoding="utf-8"))
                cat["strings"]["SCN-CH00-RETREAT-DUESSEL"] = (
                    "Narration before face.[A][OpenFarLeft][LoadFace][FID_Duessel]Hello[A][X]"
                )
                (d / f"catalog.{loc}.json").write_text(json.dumps(cat, ensure_ascii=False), encoding="utf-8")
            with self.assertRaisesRegex(GradoNarrativeError, r"requires an active loaded face"):
                self.adapter.validate_grado_bindings(d, repo_root=ROOT)

            # 9f. Negative controls (4913603794, 4913603848, 4913856111):
            #     - Speakerless narration selecting [OpenMidLeft] without a face (literal or substitution [G]/[Tact]) is rejected.
            #     - [Tact] on system_default_240 (GetStringFromIndex without StrInsertTact) is rejected.
            for label, payload in (
                ("speakerless_open_slot", "[OpenMidLeft]Hi[A][X]"),
                ("speakerless_open_slot_gold", "[OpenMidLeft][G][X]"),
                ("speakerless_open_slot_tact", "[OpenMidLeft][Tact][X]"),
            ):
                d = _copy_text_dir(root_tmp / label)
                b = json.loads((d / "bindings.json").read_text(encoding="utf-8"))
                for seg in b["segments"]:
                    if seg["segment_id"] == "SCN-WM-CH00.PART1":
                        seg["renderer"] = "talk_dialogue_240"
                        break
                (d / "bindings.json").write_text(json.dumps(b, ensure_ascii=False), encoding="utf-8")
                for loc in ("en", "ja", "zh-Hans"):
                    cat = json.loads((d / f"catalog.{loc}.json").read_text(encoding="utf-8"))
                    cat["strings"]["SCN-WM-CH00.PART1"] = payload
                    (d / f"catalog.{loc}.json").write_text(json.dumps(cat, ensure_ascii=False), encoding="utf-8")
                with self.assertRaisesRegex(GradoNarrativeError, r"requires an active loaded face"):
                    self.adapter.validate_grado_bindings(d, repo_root=ROOT)

            d = _copy_text_dir(root_tmp / "system_tact")
            for loc in ("en", "ja", "zh-Hans"):
                cat = json.loads((d / f"catalog.{loc}.json").read_text(encoding="utf-8"))
                cat["strings"]["UI-TITLE-CH-00"] = "[Tact][X]"
                (d / f"catalog.{loc}.json").write_text(json.dumps(cat, ensure_ascii=False), encoding="utf-8")
            with self.assertRaisesRegex(GradoNarrativeError, r"extended control 0x80 0x20 is unsupported"):
                self.adapter.validate_grado_bindings(d, repo_root=ROOT)


@unittest.skipUnless(
    shutil.which("arm-none-eabi-gcc"),
    "arm-none-eabi-gcc is required for compiled ARM selected-text admission tests",
)
class GradoNarrativeNativeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.adapter = _load_grado_adapter()
        cls.compiler = shutil.which("arm-none-eabi-gcc")

    def test_native_arm_admission_trilingual_build_and_width_controls(self):
        assert self.compiler is not None
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            out_a = work / "emit_a"
            files_a = self.adapter.emit_grado_build_inputs(GRADO_TEXT_DIR, out_a, repo_root=ROOT)
            subprocess.run(
                [
                    sys.executable,
                    str(ROOT / "scripts/texttools/textprocess.py"),
                    str(files_a["texts"]),
                    str(GRADO_TEXT_DIR / "textdefs.txt"),
                    str(out_a / "msg_data.c"),
                    str(out_a / "msg.h"),
                    "utf8",
                ],
                cwd=ROOT,
                check=True,
                capture_output=True,
            )
            ctx = _write_compile_context(
                out_a,
                compiler=self.compiler,
                consumers_c=files_a["consumers_c"],
            )
            en_report = admit_english_catalog(
                english_texts_path=files_a["texts"],
                english_definitions_path=GRADO_TEXT_DIR / "textdefs.txt",
                target_header_path=out_a / "msg.h",
                compile_context_path=ctx,
                event_root_path=out_a,
                fixed_width_aliases_path=files_a["aliases_json"],
            )
            self.assertEqual(en_report["target_count"], 1006)
            self.assertEqual(en_report["reference_admission"]["event_message_count"], 348)
            self.assertEqual(en_report["reference_admission"]["event_continuation_target_count"], 348)
            self.assertEqual(en_report["reference_admission"]["direct_call_count"], 446)
            self.assertEqual(len(en_report["reference_admission"]["character_name_targets"]), 48)
            helpbox_targets = {
                rec["target_id"]
                for rec in en_report["width_validation"]["en"]["records"]
                if any(req.get("renderer") == "helpbox" for req in rec.get("requirements", ()))
            }
            self.assertEqual(
                helpbox_targets,
                {
                "0x007A", "0x007B", "0x007C", "0x007D", "0x007E", "0x007F", "0x0080", "0x0081", "0x0082", "0x00D1", "0x00D2", "0x00D3", "0x00D4", "0x00D5", "0x00D6", "0x00EA", "0x00EB", "0x00EC", "0x00ED", "0x00EE", "0x00EF", "0x00F0", "0x00F1", "0x00F2", "0x014D", "0x015A", "0x015B", "0x015C", "0x015D", "0x01A5", "0x01A6", "0x01A7", "0x01F9", "0x01FA", "0x01FB", "0x0205", "0x023F", "0x0240", "0x0241", "0x0242", "0x0243"
            },
            )

            # Negative control for #326 font boundary: unmodified stock CJK runtime atlas
            # MUST fail loudly on missing CH00/CH02 Grado glyphs (e.g. U+846C '葬').
            with self.assertRaisesRegex(GameCatalogError, r"U\+[0-9A-F]{4} is absent from the runtime font"):
                build_game_catalog(
                    english_texts_path=files_a["texts"],
                    english_definitions_path=GRADO_TEXT_DIR / "textdefs.txt",
                    target_header_path=out_a / "msg.h",
                    mapping_path=files_a["mapping"],
                    authored_paths={
                        "ja": files_a["authored_ja"],
                        "zh-Hans": files_a["authored_zh_hans"],
                    },
                    compile_context_path=ctx,
                    event_root_path=out_a,
                    fixed_width_aliases_path=files_a["aliases_json"],
                    enabled_locales=("ja", "zh-Hans"),
                )

            # Positive trilingual compilation & deterministic C emission with real #326 Grado font metrics.
            font_metrics = _grado_committed_font_metrics()
            build = build_game_catalog(
                english_texts_path=files_a["texts"],
                english_definitions_path=GRADO_TEXT_DIR / "textdefs.txt",
                target_header_path=out_a / "msg.h",
                mapping_path=files_a["mapping"],
                authored_paths={
                    "ja": files_a["authored_ja"],
                    "zh-Hans": files_a["authored_zh_hans"],
                },
                compile_context_path=ctx,
                event_root_path=out_a,
                fixed_width_aliases_path=files_a["aliases_json"],
                font_metrics=font_metrics,
                enabled_locales=("ja", "zh-Hans"),
            )
            self.assertEqual(build.target_count, 1006)
            self.assertEqual([b.locale for b in build.locales], ["ja", "zh-Hans"])
            for bundle in build.locales:
                self.assertEqual(len(bundle.entries), 1006)
                self.assertTrue(all(e.present for e in bundle.entries))
                self.assertTrue(all(e.fallback_kind == "none" for e in bundle.entries))

            gen_a = work / "generated_c_a"
            gen_b = work / "generated_c_b"
            written_a = write_build(build, output_dir=gen_a)
            written_b = write_build(build, output_dir=gen_b)
            self.assertEqual(set(written_a.keys()), set(written_b.keys()))
            for key in sorted(written_a.keys()):
                self.assertEqual(
                    written_a[key].read_bytes(),
                    written_b[key].read_bytes(),
                    f"non-deterministic write_build output {key}",
                )
            rep_json = json.loads((gen_a / "game_localization_report.json").read_text(encoding="utf-8"))
            self.assertEqual(rep_json["target_count"], 1006)

            # Overwide English (>40px) AND localized JA (>40px) character names fail real #375 admission.
            d = _copy_text_dir(work / "overwide_name")
            cat = json.loads((d / "catalog.en.json").read_text(encoding="utf-8"))
            cat["strings"]["UI-NAME-BOSS-CH00-RAIDER"] = "Banner Captain[X]"
            (d / "catalog.en.json").write_text(json.dumps(cat, ensure_ascii=False), encoding="utf-8")
            out = work / "overwide_emit"
            files = self.adapter.emit_grado_build_inputs(d, out, repo_root=ROOT)
            subprocess.run(
                [
                    sys.executable,
                    str(ROOT / "scripts/texttools/textprocess.py"),
                    str(files["texts"]),
                    str(GRADO_TEXT_DIR / "textdefs.txt"),
                    str(out / "msg_data.c"),
                    str(out / "msg.h"),
                    "utf8",
                ],
                cwd=ROOT,
                check=True,
                capture_output=True,
            )
            ctx_en = _write_compile_context(out, compiler=self.compiler, consumers_c=files["consumers_c"])
            with self.assertRaisesRegex(GameCatalogError, "exceeds 40px"):
                admit_english_catalog(
                    english_texts_path=files["texts"],
                    english_definitions_path=GRADO_TEXT_DIR / "textdefs.txt",
                    target_header_path=out / "msg.h",
                    compile_context_path=ctx_en,
                    event_root_path=out,
                    fixed_width_aliases_path=files["aliases_json"],
                )

            d_ja = _copy_text_dir(work / "overwide_ja_name")
            cat_ja = json.loads((d_ja / "catalog.ja.json").read_text(encoding="utf-8"))
            cat_ja["strings"]["UI-NAME-BOSS-CH00-RAIDER"] = "旧帝国親衛護旗大隊長[X]"
            (d_ja / "catalog.ja.json").write_text(json.dumps(cat_ja, ensure_ascii=False), encoding="utf-8")
            out_ja = work / "overwide_ja_emit"
            files_ja = self.adapter.emit_grado_build_inputs(d_ja, out_ja, repo_root=ROOT)
            subprocess.run(
                [
                    sys.executable,
                    str(ROOT / "scripts/texttools/textprocess.py"),
                    str(files_ja["texts"]),
                    str(GRADO_TEXT_DIR / "textdefs.txt"),
                    str(out_ja / "msg_data.c"),
                    str(out_ja / "msg.h"),
                    "utf8",
                ],
                cwd=ROOT,
                check=True,
                capture_output=True,
            )
            ctx_ja = _write_compile_context(out_ja, compiler=self.compiler, consumers_c=files_ja["consumers_c"])
            font_metrics_ja = _grado_committed_font_metrics()
            with self.assertRaisesRegex(GameCatalogError, "exceeds 40px|display alias"):
                build_game_catalog(
                    english_texts_path=files_ja["texts"],
                    english_definitions_path=GRADO_TEXT_DIR / "textdefs.txt",
                    target_header_path=out_ja / "msg.h",
                    mapping_path=files_ja["mapping"],
                    authored_paths={
                        "ja": files_ja["authored_ja"],
                        "zh-Hans": files_ja["authored_zh_hans"],
                    },
                    compile_context_path=ctx_ja,
                    event_root_path=out_ja,
                    fixed_width_aliases_path=files_ja["aliases_json"],
                    font_metrics=font_metrics_ja,
                    enabled_locales=("ja", "zh-Hans"),
                )


if __name__ == "__main__":
    unittest.main()
