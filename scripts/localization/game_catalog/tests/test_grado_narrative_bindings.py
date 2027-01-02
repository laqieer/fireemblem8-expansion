"""End-to-end validation for Restoration of Grado typed narrative bindings (#316 / TC-GRADO-NARRATIVE-001)."""

from __future__ import annotations

import importlib.util
import json
import os
import re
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
        self.assertEqual(info["target_count"], 1066)
        self.assertEqual(info["segment_count"], 1065)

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
                files_a["texts"], GRADO_TEXT_DIR / "textdefs.txt", target_count=1066
            )
            ret_entries = load_english_source_entries(
                ret_files["texts"], GRADO_TEXT_DIR / "textdefs.txt", target_count=1066
            )
            self.assertEqual(len(ret_entries), 1066)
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
            self.assertIn("#define MSG_COUNT 0x042A", ret_hdr)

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
                cat["strings"]["SCN-WM-CH00.PART1"] = "[G][A][X]"
                p.write_text(json.dumps(cat, ensure_ascii=False), encoding="utf-8")
            self.adapter.validate_grado_bindings(d, repo_root=ROOT)

            # English [TAB] emits native 0x81 0x40 matching tokenize_payload(..., native_english=True).
            d = _copy_text_dir(root_tmp / "en_tab_spacing")
            cat = json.loads((d / "catalog.en.json").read_text(encoding="utf-8"))
            cat["strings"]["SCN-CH00-RETREAT-DUESSEL"] = "[OpenMidRight][LoadFace][FID_Duessel][TAB]Hello[A][X]"
            (d / "catalog.en.json").write_text(json.dumps(cat, ensure_ascii=False), encoding="utf-8")
            self.adapter.validate_grado_bindings(d, repo_root=ROOT)

            # Unsupported internal [.] (0x1F) in Talk must be rejected (use [....]..[.......]).
            d = _copy_text_dir(root_tmp / "talk_dot_pause")
            cat = json.loads((d / "catalog.en.json").read_text(encoding="utf-8"))
            cat["strings"]["SCN-CH00-RETREAT-DUESSEL"] = "[OpenMidRight][LoadFace][FID_Duessel]Wait.[.]Go.[A][X]"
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
                cat["strings"]["SCN-CH00-OPEN-01"] = (
                    "[OpenFarLeft][LoadFace][FID_Duessel]"
                    "[MoveMidLeft][OpenFarLeft][Wink]Empty[A][BreakTalk]Done[A][X]"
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
            self.assertEqual(len(parsed_msgs), 1066)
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
            cat["strings"]["SCN-CH00-OPEN-01"] = (
                cat["strings"]["SCN-CH00-OPEN-01"][:-3] + "[NL2][Yes][X]"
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
            #     on map talk_dialogue_240 before its main switch (src/scene.c:749-770).
            d = _copy_text_dir(root_tmp / "talk_normal_print")
            for loc in ("en", "ja", "zh-Hans"):
                cat = json.loads((d / f"catalog.{loc}.json").read_text(encoding="utf-8"))
                cat["strings"]["SCN-CH00-OPEN-01"] = (
                    "[OpenMidRight][LoadFace][FID_Duessel][NormalPrint]Hello[A][BreakTalk]Done[A][X]"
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

    def test_chapter_objectives_enforce_64px_goal_window_width_across_all_locales(self):
        GradoNarrativeError = self.adapter.GradoNarrativeError
        info = self.adapter.validate_grado_bindings(GRADO_TEXT_DIR, repo_root=ROOT)
        obj_segs = [
            seg for seg in info["bindings"]["segments"]
            if seg["segment_id"].startswith("UI-OBJ-CH-")
        ]
        self.assertEqual(len(obj_segs), 22)
        for seg in obj_segs:
            self.assertEqual(seg["renderer"], "goal_window_64")
            self.assertEqual(seg["short_ui_surface"], "chapter_objective_text")
        obj_res = [
            r for r in info["bindings"]["short_ui_resources"]
            if r["segment_id"].startswith("UI-OBJ-CH-")
        ]
        self.assertEqual(len(obj_res), 22)
        self.assertTrue(all(r.get("max_width_px") == 64 for r in obj_res))

        with tempfile.TemporaryDirectory() as tmp:
            root_tmp = Path(tmp)
            # Negative controls: >64px objective strings must fail closed in EN, JA, and ZH-Hans.
            for loc, seg_id, oversized in (
                ("en", "UI-OBJ-CH-00", "Defeat the captain[X]"),
                ("ja", "UI-OBJ-CH-02", "議事堂の壇を制圧[X]"),
                ("zh-Hans", "UI-OBJ-CH-02", "制压议事厅裁决台[X]"),
            ):
                d = _copy_text_dir(root_tmp / f"goal_overwide_{loc}")
                cat = json.loads((d / f"catalog.{loc}.json").read_text(encoding="utf-8"))
                cat["strings"][seg_id] = oversized
                (d / f"catalog.{loc}.json").write_text(json.dumps(cat, ensure_ascii=False), encoding="utf-8")
                with self.assertRaisesRegex(GradoNarrativeError, r"exceeds 64px limit for 'goal_window_64'"):
                    self.adapter.validate_grado_bindings(d, repo_root=ROOT)

            # Actual-glyph boundary negative controls: 64px-advance strings whose committed
            # glyph bitmaps extend their trailing outline onto x=64 (tile 8) must fail closed.
            for loc, seg_id, boundary_overflow in (
                ("en", "UI-OBJ-CH-12", "Defeat shadow[X]"),
                ("en", "UI-OBJ-CH-13", "Defeat all foes[X]"),
                ("en", "UI-OBJ-CH-FINAL", "Seal the Dream[X]"),
                ("ja", "UI-OBJ-CH-17", "幻影を全滅させよ[X]"),
            ):
                d = _copy_text_dir(root_tmp / f"goal_ink_overflow_{loc}_{seg_id}")
                cat = json.loads((d / f"catalog.{loc}.json").read_text(encoding="utf-8"))
                cat["strings"][seg_id] = boundary_overflow
                (d / f"catalog.{loc}.json").write_text(json.dumps(cat, ensure_ascii=False), encoding="utf-8")
                with self.assertRaisesRegex(
                    GradoNarrativeError,
                    r"glyph bitmap reaches x=64 \(extent 65px, advance 64px\), exceeding 64px limit for 'goal_window_64'",
                ):
                    self.adapter.validate_grado_bindings(d, repo_root=ROOT)

            # Multiline [NL] is forbidden inside the single-line Goal Window slot.
            d = _copy_text_dir(root_tmp / "goal_multiline")
            for loc in ("en", "ja", "zh-Hans"):
                cat = json.loads((d / f"catalog.{loc}.json").read_text(encoding="utf-8"))
                cat["strings"]["UI-OBJ-CH-00"] = "Line 1[NL]Line 2[X]"
                (d / f"catalog.{loc}.json").write_text(json.dumps(cat, ensure_ascii=False), encoding="utf-8")
            with self.assertRaisesRegex(GradoNarrativeError, r"single-byte control 0x01 is unsupported by renderer 'goal_window_64'"):
                self.adapter.validate_grado_bindings(d, repo_root=ROOT)

            # Weakening renderer or max_width_px in bindings.json must fail closed.
            d = _copy_text_dir(root_tmp / "goal_renderer_drift")
            b = json.loads((d / "bindings.json").read_text(encoding="utf-8"))
            for seg in b["segments"]:
                if seg["segment_id"] == "UI-OBJ-CH-00":
                    seg["renderer"] = "system_default_240"
                    break
            (d / "bindings.json").write_text(json.dumps(b, ensure_ascii=False), encoding="utf-8")
            with self.assertRaisesRegex(GradoNarrativeError, "requires kind='ui_objective', renderer='goal_window_64'"):
                self.adapter.validate_grado_bindings(d, repo_root=ROOT)

            d = _copy_text_dir(root_tmp / "goal_max_width_drift")
            b = json.loads((d / "bindings.json").read_text(encoding="utf-8"))
            for res in b["short_ui_resources"]:
                if res["segment_id"] == "UI-OBJ-CH-00":
                    res["max_width_px"] = 240
                    break
            (d / "bindings.json").write_text(json.dumps(b, ensure_ascii=False), encoding="utf-8")
            with self.assertRaisesRegex(GradoNarrativeError, "must declare max_width_px=64"):
                self.adapter.validate_grado_bindings(d, repo_root=ROOT)

    def test_battle_and_defeat_quotes_enforce_single_fight_event_face_slot_and_combatant_sides(self):
        """TC-GRADO-BATTLE-FACE-001: all 110 battle/defeat segments enforce <=1 loaded face and banim sides (#640)."""
        GradoNarrativeError = self.adapter.GradoNarrativeError
        info = self.adapter.validate_grado_bindings(GRADO_TEXT_DIR, repo_root=ROOT)
        battle_macros = info["battle_talk_macros"]
        self.assertEqual(len(battle_macros), 110)
        cats = info["catalogs"]

        # Verify CH-00 boss battle & defeat quotes place Boss on OpenMidLeft, clear face, then Amelia on OpenMidRight.
        for seg_id in ("SCN-CH00-BATTLE-RAIDER.AMELIA", "SCN-CH00-END-01.PART1"):
            for loc in ("en", "ja", "zh-Hans"):
                val = cats[loc][seg_id]
                self.assertTrue(val.startswith("[OpenMidLeft][LoadFace][FID_ONeill]"), (loc, seg_id, val))
                self.assertIn("[A][ClearFace][OpenMidRight][LoadFace][FID_Amelia]", val, (loc, seg_id, val))

        with tempfile.TemporaryDirectory(prefix="grado-battle-face-neg-") as tmp:
            root_tmp = Path(tmp)

            # 1. Pre-fix missing [ClearFace] on CH-00 boss battle quote fails closed.
            d = _copy_text_dir(root_tmp / "missing_clear_battle")
            for loc in ("en", "ja", "zh-Hans"):
                p = d / f"catalog.{loc}.json"
                cat = json.loads(p.read_text(encoding="utf-8"))
                cat["strings"]["SCN-CH00-BATTLE-RAIDER.AMELIA"] = (
                    "[OpenMidLeft][LoadFace][FID_ONeill]Stand![A]"
                    "[OpenMidRight][LoadFace][FID_Amelia]Never![A][X]"
                )
                p.write_text(json.dumps(cat, ensure_ascii=False), encoding="utf-8")
            with self.assertRaisesRegex(GradoNarrativeError, r"exceeds 1 physical FightEvent face slot"):
                self.adapter.validate_grado_bindings(d, repo_root=ROOT)

            # 2. Pre-fix upfront dual-[LoadFace] on M5/M6 battle quote fails closed.
            d = _copy_text_dir(root_tmp / "upfront_dual_battle")
            for loc in ("en", "ja", "zh-Hans"):
                p = d / f"catalog.{loc}.json"
                cat = json.loads(p.read_text(encoding="utf-8"))
                cat["strings"]["SCN-CHFINAL-BATTLE-DREAM-AMELIA"] = (
                    "[OpenMidRight][LoadFace][FID_Amelia]"
                    "[OpenMidLeft][LoadFace][FID_GradoDream]Dream![A][OpenMidRight]Tomorrow![A][X]"
                )
                p.write_text(json.dumps(cat, ensure_ascii=False), encoding="utf-8")
            with self.assertRaisesRegex(GradoNarrativeError, r"exceeds 1 physical FightEvent face slot"):
                self.adapter.validate_grado_bindings(d, repo_root=ROOT)

            # 3. Missing [ClearFace] on indirect gDefeatTalkList EventScr segment fails closed.
            d = _copy_text_dir(root_tmp / "missing_clear_retreat_eventscr")
            for loc in ("en", "ja", "zh-Hans"):
                p = d / f"catalog.{loc}.json"
                cat = json.loads(p.read_text(encoding="utf-8"))
                cat["strings"]["SCN-CH02-RETREAT-DUESSEL"] = (
                    "[OpenMidRight][LoadFace][FID_Duessel]Orders![A]"
                    "[OpenMidLeft][LoadFace][FID_GradoIngrid]Understood![A][X]"
                )
                p.write_text(json.dumps(cat, ensure_ascii=False), encoding="utf-8")
            with self.assertRaisesRegex(GradoNarrativeError, r"exceeds 1 physical FightEvent face slot"):
                self.adapter.validate_grado_bindings(d, repo_root=ROOT)

            # 4. Reversing enemy/player banim combatant sides fails closed even when [ClearFace] is present,
            #    including placing a second distinct ally on OpenMidLeft in a non-ally-defeat battle quote.
            d = _copy_text_dir(root_tmp / "reversed_banim_sides")
            for loc in ("en", "ja", "zh-Hans"):
                p = d / f"catalog.{loc}.json"
                cat = json.loads(p.read_text(encoding="utf-8"))
                cat["strings"]["SCN-CH00-BATTLE-RAIDER.AMELIA"] = (
                    "[OpenMidRight][LoadFace][FID_ONeill]Stand![A][ClearFace]"
                    "[OpenMidLeft][LoadFace][FID_Amelia]Never![A][X]"
                )
                p.write_text(json.dumps(cat, ensure_ascii=False), encoding="utf-8")
            with self.assertRaisesRegex(GradoNarrativeError, r"must use slot 1 \(\[OpenMidLeft\]\) to match banim combatant side"):
                self.adapter.validate_grado_bindings(d, repo_root=ROOT)

            d = _copy_text_dir(root_tmp / "second_ally_left_in_battle_quote")
            b = json.loads((d / "bindings.json").read_text(encoding="utf-8"))
            for seg in b["segments"]:
                if seg["segment_id"] == "SCN-CH00-BATTLE-RAIDER.AMELIA":
                    seg["speakers"] = ["BOSS-CH00-RAIDER", "CHAR-AMELIA", "CHAR-DUESSEL"]
                    break
            (d / "bindings.json").write_text(json.dumps(b, ensure_ascii=False), encoding="utf-8")
            for loc in ("en", "ja", "zh-Hans"):
                p = d / f"catalog.{loc}.json"
                cat = json.loads(p.read_text(encoding="utf-8"))
                cat["strings"]["SCN-CH00-BATTLE-RAIDER.AMELIA"] = (
                    "[OpenMidRight][LoadFace][FID_Amelia]Ready![A][ClearFace]"
                    "[OpenMidLeft][LoadFace][FID_Duessel]Steady![A][X]"
                )
                p.write_text(json.dumps(cat, ensure_ascii=False), encoding="utf-8")
            with self.assertRaisesRegex(GradoNarrativeError, r"must use slot 4 \(\[OpenMidRight\]\) to match banim combatant side, got slot 1"):
                self.adapter.validate_grado_bindings(d, repo_root=ROOT)

            # 5. [Move*] controls in battle/defeat dialogue fail closed directly (MoveTalkFace
            #    does not flip portrait orientation across banim combatant sides).
            d = _copy_text_dir(root_tmp / "move_bypass_banim_side")
            for loc in ("en", "ja", "zh-Hans"):
                p = d / f"catalog.{loc}.json"
                cat = json.loads(p.read_text(encoding="utf-8"))
                cat["strings"]["SCN-CH00-BATTLE-RAIDER.OTHER"] = (
                    "[OpenMidLeft][LoadFace][FID_ONeill][MoveMidRight]Traitors![A][X]"
                )
                p.write_text(json.dumps(cat, ensure_ascii=False), encoding="utf-8")
            with self.assertRaisesRegex(GradoNarrativeError, r"face move control 0x80 0x0E is unsupported in battle/defeat dialogue"):
                self.adapter.validate_grado_bindings(d, repo_root=ROOT)

            # 6. Positive controls: same-speaker reload on OpenMidRight and 3-turn ally defeat
            #    exchange (Amelia -> Duessel -> Amelia) both pass, while fallen ally returning on
            #    OpenMidLeft fails closed.
            d = _copy_text_dir(root_tmp / "same_speaker_and_3turn_ally_defeat")
            for loc in ("en", "ja", "zh-Hans"):
                p = d / f"catalog.{loc}.json"
                cat = json.loads(p.read_text(encoding="utf-8"))
                cat["strings"]["SCN-CH01-GAMEOVER-AMELIA"] = (
                    "[OpenMidRight][LoadFace][FID_Amelia]Hold on...[A][ClearFace]"
                    "[OpenMidRight][LoadFace][FID_Amelia]Not yet...[A][X]"
                )
                cat["strings"]["SCN-CH02-RETREAT-DUESSEL"] = (
                    "[OpenMidRight][LoadFace][FID_Duessel]Ingrid...[A][ClearFace]"
                    "[OpenMidLeft][LoadFace][FID_GradoIngrid]General![A][ClearFace]"
                    "[OpenMidRight][LoadFace][FID_Duessel]Go on![A][X]"
                )
                p.write_text(json.dumps(cat, ensure_ascii=False), encoding="utf-8")
            self.adapter.validate_grado_bindings(d, repo_root=ROOT)

            for loc in ("en", "ja", "zh-Hans"):
                p = d / f"catalog.{loc}.json"
                cat = json.loads(p.read_text(encoding="utf-8"))
                cat["strings"]["SCN-CH02-RETREAT-DUESSEL"] = (
                    "[OpenMidRight][LoadFace][FID_Duessel]Ingrid...[A][ClearFace]"
                    "[OpenMidLeft][LoadFace][FID_GradoIngrid]General![A][ClearFace]"
                    "[OpenMidLeft][LoadFace][FID_Duessel]Go on![A][X]"
                )
                p.write_text(json.dumps(cat, ensure_ascii=False), encoding="utf-8")
            with self.assertRaisesRegex(GradoNarrativeError, r"must use slot 4 \(\[OpenMidRight\]\) to match banim combatant side, got slot 1"):
                self.adapter.validate_grado_bindings(d, repo_root=ROOT)

            # 7. Over-width (>144px) line in any battle/defeat segment fails closed across en/ja/zh-Hans,
            #    including bare [A] without [NL]/[NL2] (CHFE_L_A only waits for input without resetting x).
            for loc, overlong in (
                ("en", "[OpenMidLeft][LoadFace][FID_ONeill]Stand aside, daughter of Grado.[A][X]"),
                ("en", "[OpenMidLeft][LoadFace][FID_ONeill]" + ("A" * 16) + "[A]" + ("A" * 16) + "[A][X]"),
                ("ja", "[OpenMidLeft][LoadFace][FID_ONeill]この旗に触れる者は、すべて逆賊だ！[A][X]"),
                ("zh-Hans", "[OpenMidLeft][LoadFace][FID_ONeill]陛下的旗……不能……倒……[A][X]"),
            ):
                d = _copy_text_dir(root_tmp / f"overwidth_banim_{loc}_{len(overlong)}")
                p = d / f"catalog.{loc}.json"
                cat = json.loads(p.read_text(encoding="utf-8"))
                cat["strings"]["SCN-CH00-BATTLE-RAIDER.OTHER"] = overlong
                p.write_text(json.dumps(cat, ensure_ascii=False), encoding="utf-8")
                with self.assertRaisesRegex(GradoNarrativeError, r"exceeds 144px inner speech-bubble Win0 limit"):
                    self.adapter.validate_grado_bindings(d, repo_root=ROOT)

            # 8. Map-only bubble-resize/close controls ([CloseSpeechFast] / [CloseSpeechSlow] /
            #    [NormalPrint]) and 240px choice menus ([Yes]/[No]) fail closed in battle/defeat
            #    dialogue because PutTalkBubble fixes a 20x6 (144px inner) window in banim.
            for case_name, bad_en, expected_op in (
                (
                    "csf_disallowed_in_banim",
                    "[OpenMidLeft][LoadFace][FID_ONeill]Hi[A][CloseSpeechFast]Bye[A][X]",
                    "0x14",
                ),
                (
                    "css_disallowed_in_banim",
                    "[OpenMidLeft][LoadFace][FID_ONeill]Hi[A][CloseSpeechSlow]Bye[A][X]",
                    "0x15",
                ),
                (
                    "normalprint_disallowed_in_banim",
                    "[OpenMidLeft][LoadFace][FID_ONeill]Hi[NormalPrint]Bye[A][X]",
                    "0x12",
                ),
                (
                    "yes_choice_disallowed_in_banim",
                    "[OpenMidLeft][LoadFace][FID_ONeill]Yield?[Yes][X]",
                    "0x18",
                ),
            ):
                d = _copy_text_dir(root_tmp / case_name)
                p = d / "catalog.en.json"
                cat = json.loads(p.read_text(encoding="utf-8"))
                cat["strings"]["SCN-CH00-BATTLE-RAIDER.OTHER"] = bad_en
                p.write_text(json.dumps(cat, ensure_ascii=False), encoding="utf-8")
                with self.assertRaisesRegex(
                    GradoNarrativeError,
                    rf"single-byte control {expected_op} is unsupported in battle/defeat dialogue",
                    msg=case_name,
                ):
                    self.adapter.validate_grado_bindings(d, repo_root=ROOT)

    def test_tc_grado_defeat_quotes_001_all_playable_and_named_officers_covered(self):
        """TC-GRADO-DEFEAT-QUOTES-001 (#687): all 26 playable allies and all named portrait-bearing
        bosses/officers have non-duplicate gDefeatTalkList entries with valid banim combatant sides."""
        GradoNarrativeError = self.adapter.GradoNarrativeError
        info = self.adapter.validate_grado_bindings(GRADO_TEXT_DIR, repo_root=ROOT)
        cats = info["catalogs"]

        bq_src = (ROOT / "examples/restoration-of-grado/providers/data_battlequotes.c").read_text(encoding="utf-8")
        defeat_section = bq_src.split("gDefeatTalkList[]", 1)[1]
        parsed_entries: list[tuple[str, str, str, str]] = []
        seen_pid_chapter: set[tuple[str, str]] = set()
        for entry_m in re.finditer(r"\{([^{}]+)\}", defeat_section):
            body = entry_m.group(1)
            pid_m = re.search(r"\.pid\s*=\s*(GRADO_CHAR_[A-Z0-9_]+)", body)
            if not pid_m:
                continue
            ch_m = re.search(r"\.chapter\s*=\s*([^,\s}]+)", body)
            msg_m = re.search(r"\.msg\s*=\s*([^,\s}]+)", body)
            ev_m = re.search(r"\.event\s*=\s*([^,\s}]+)", body)
            pid = pid_m.group(1)
            ch = ch_m.group(1) if ch_m else ""
            msg = msg_m.group(1) if msg_m else "0"
            ev = ev_m.group(1) if ev_m else ""
            self.assertNotIn(
                (pid, ch),
                seen_pid_chapter,
                f"duplicate dead DefeatTalkEnt for ({pid}, {ch})",
            )
            seen_pid_chapter.add((pid, ch))
            self.assertTrue(msg != "0" or bool(ev), f"empty DefeatTalkEnt for ({pid}, {ch})")
            parsed_entries.append((pid, ch, msg, ev))

        wildcard_pids = {pid for pid, ch, _msg, _ev in parsed_entries if ch == "0xFF"}
        all_defeat_pids = {pid for pid, _ch, _msg, _ev in parsed_entries}

        # Every one of the 26 playable characters MUST have a wildcard 0xFF entry (covers CH-07 and all 22 chapters).
        playable_26 = {
            "GRADO_CHAR_AMELIA", "GRADO_CHAR_DUESSEL", "GRADO_CHAR_NATASHA",
            "GRADO_CHAR_KNOLL", "GRADO_CHAR_CORMAG",
            "GRADO_CHAR_ODO", "GRADO_CHAR_PERRIN", "GRADO_CHAR_REVA",
            "GRADO_CHAR_REIN", "GRADO_CHAR_ELNA", "GRADO_CHAR_FALK",
            "GRADO_CHAR_VERA", "GRADO_CHAR_HALRIC",
            "GRADO_CHAR_VANESSA", "GRADO_CHAR_FRANZ", "GRADO_CHAR_NEIMI",
            "GRADO_CHAR_COLM", "GRADO_CHAR_GERIK", "GRADO_CHAR_TETHYS",
            "GRADO_CHAR_MARISA", "GRADO_CHAR_ARTUR", "GRADO_CHAR_SALEH",
            "GRADO_CHAR_EWAN", "GRADO_CHAR_TANA", "GRADO_CHAR_LARACHEL",
            "GRADO_CHAR_DOZLA",
        }
        self.assertEqual(playable_26 - wildcard_pids, set())

        # Every character with CA_BOSS and a real talking portrait (img != '0') MUST be in gDefeatTalkList.
        roster_src = (ROOT / "examples/restoration-of-grado/include/grado_roster.h").read_text(encoding="utf-8")
        enum_m = re.search(r"enum GradoCharacterId\s*\{(.*?)\};", roster_src, re.S)
        assert enum_m is not None
        roster_map = dict(re.findall(r"(GRADO_CHAR_[A-Z0-9_]+)\s*=\s*([^,\s]+)", enum_m.group(1)))
        chars_doc = json.loads((ROOT / "examples/restoration-of-grado/data/characters.json").read_text(encoding="utf-8"))
        by_char = {r["character"]: r for r in chars_doc["characters"] if "character" in r}
        by_cid = {r["characterId"]: r for r in chars_doc["characters"] if "characterId" in r}
        preg = json.loads((ROOT / "assets/portrait_registry.json").read_text(encoding="utf-8"))
        prows = {r["id"]: r for r in (preg.get("entries") or preg.get("portraits"))}

        portrait_bosses: set[str] = set()
        for gname, val in roster_map.items():
            row = by_char.get(val) if val.startswith("CHARACTER_") else by_cid.get(int(val, 16))
            if not row or "CA_BOSS" not in row.get("attributes", []):
                continue
            pid_num = row.get("portrait", 0)
            pinfo = prows.get(pid_num, {})
            if pid_num != 0 and pinfo.get("img") not in (None, "0", 0):
                portrait_bosses.add(gname)
        self.assertIn("GRADO_CHAR_NPC_CH03_KAHN", portrait_bosses)
        self.assertIn("GRADO_CHAR_NPC_CH07_ORAN", portrait_bosses)
        self.assertEqual(portrait_bosses - all_defeat_pids, set())

        # Verify all 13 returning allies open on OpenMidRight and Kahn/Oran open on OpenMidLeft in en/ja/zh-Hans.
        returning_ally_segs = (
            "SCN-M3-DEATH-VANESSA", "SCN-M3-DEATH-FRANZ", "SCN-M3-DEATH-NEIMI", "SCN-M3-DEATH-COLM",
            "SCN-M3-DEATH-GERIK", "SCN-M3-DEATH-TETHYS", "SCN-M3-DEATH-MARISA",
            "SCN-M4-DEATH-ARTUR", "SCN-M4-DEATH-SALEH", "SCN-M4-DEATH-EWAN",
            "SCN-M5-DEATH-TANA", "SCN-M5-DEATH-LARACHEL", "SCN-M5-DEATH-DOZLA",
        )
        enemy_officer_segs = ("SCN-CH03-DEATH-KAHN", "SCN-CH07-DEATH-ORAN")
        for loc in ("en", "ja", "zh-Hans"):
            for seg_id in returning_ally_segs:
                self.assertTrue(cats[loc][seg_id].startswith("[OpenMidRight][LoadFace]"), (loc, seg_id))
            for seg_id in enemy_officer_segs:
                self.assertTrue(cats[loc][seg_id].startswith("[OpenMidLeft][LoadFace]"), (loc, seg_id))

        # Negative controls: reversing banim side on a returning ally (Neimi/Vanessa) or enemy officer (Oran)
        # fails adapter.py validate closed.
        with tempfile.TemporaryDirectory(prefix="grado-defeat-quotes-neg-") as tmp:
            root_tmp = Path(tmp)
            for seg_id, wrong_side, expect_msg in (
                (
                    "SCN-M3-DEATH-NEIMI",
                    "[OpenMidLeft][LoadFace][FID_Neimi]Colm...[A][X]",
                    r"must use slot 4 \(\[OpenMidRight\]\) to match banim combatant side",
                ),
                (
                    "SCN-M3-DEATH-VANESSA",
                    "[OpenMidLeft][LoadFace][FID_Vanessa]Frelia...[A][X]",
                    r"must use slot 4 \(\[OpenMidRight\]\) to match banim combatant side",
                ),
                (
                    "SCN-CH07-DEATH-ORAN",
                    "[OpenMidRight][LoadFace][FID_GradoOran]My squadron...[A][X]",
                    r"must use slot 1 \(\[OpenMidLeft\]\) to match banim combatant side",
                ),
            ):
                d = _copy_text_dir(root_tmp / f"wrong_side_{seg_id}")
                for loc in ("en", "ja", "zh-Hans"):
                    p = d / f"catalog.{loc}.json"
                    cat = json.loads(p.read_text(encoding="utf-8"))
                    cat["strings"][seg_id] = wrong_side
                    p.write_text(json.dumps(cat, ensure_ascii=False), encoding="utf-8")
                with self.assertRaisesRegex(GradoNarrativeError, expect_msg, msg=seg_id):
                    self.adapter.validate_grado_bindings(d, repo_root=ROOT)

    def test_tc_grado_returning_join_001_all_13_returning_allies_have_pre_prep_join_scenes(self):
        """TC-GRADO-RETURNING-JOIN-001 (#691): all 13 returning FE8 allies have trilingual
        pre-prep opening join/spotlight conversations, explicit UI-NOTICE join notices,
        and parsed preprocessed EventScr bytecode (LOAD1/ENUN, MUSS/MURE, BEQ-guarded
        CAMERA_CAHR/CUMO_CHAR/STAL/CURE, and TEXTSHOW) strictly before EventScr_CommonPrep."""
        from scripts.localization.game_catalog.tests.test_grado_presentation_bgm import (
            _eval_event_word,
            _generate_msg_header,
            _load_c_enum_constants,
            _parse_msg_header_ids,
        )

        GradoNarrativeError = self.adapter.GradoNarrativeError
        info = self.adapter.validate_grado_bindings(GRADO_TEXT_DIR, repo_root=ROOT)
        cats = info["catalogs"]
        segs = {s["segment_id"]: s for s in info["bindings"]["segments"]}
        short_ui = {r["segment_id"]: r for r in info["bindings"]["short_ui_resources"]}
        speakers = info["bindings"]["speakers"]

        chapter_specs = (
            (
                "ch06_events.c",
                "EventScr_GradoCh06_Opening",
                True,
                ("SCN-CH06-OPEN-01.TALK", "SCN-CH06-JOIN-ENVOYS"),
                ("CHAR-FRANZ", "CHAR-VANESSA", "CHAR-NEIMI", "CHAR-COLM"),
                "UI-NOTICE-CH06-JOIN-ENVOYS",
                "sGradoCh06EnvoysJoin",
                "GRADO_CHAR_FRANZ",
            ),
            (
                "ch08_events.c",
                "EventScr_GradoCh08_Opening",
                True,
                ("SCN-CH08-JOIN-MERCS",),
                ("CHAR-GERIK", "CHAR-MARISA", "CHAR-TETHYS"),
                "UI-NOTICE-CH08-JOIN-MERCS",
                "sGradoCh08MercJoin",
                "GRADO_CHAR_GERIK",
            ),
            (
                "ch09_events.c",
                "EventScr_GradoCh09_Opening",
                False,
                ("SCN-CH09-OPEN-ARTUR",),
                ("CHAR-ARTUR",),
                "UI-NOTICE-SCN-CH09-TALK-ARTUR",
                None,
                "GRADO_CHAR_ARTUR",
            ),
            (
                "ch12_events.c",
                "EventScr_GradoCh12_Opening",
                True,
                ("SCN-CH12-JOIN-MAGES",),
                ("CHAR-SALEH", "CHAR-EWAN"),
                "UI-NOTICE-CH12-JOIN-MAGES",
                "sGradoCh12SalehEwanJoin",
                "GRADO_CHAR_SALEH",
            ),
            (
                "ch13_events.c",
                "EventScr_GradoCh13_Opening",
                True,
                ("SCN-CH13-JOIN-TANA",),
                ("CHAR-TANA",),
                "UI-NOTICE-CH13-JOIN-TANA",
                "sGradoCh13TanaJoin",
                "GRADO_CHAR_TANA",
            ),
            (
                "ch15_events.c",
                "EventScr_GradoCh15_Opening",
                True,
                ("SCN-CH15-JOIN-RAUSTEN",),
                ("CHAR-LARACHEL", "CHAR-DOZLA"),
                "UI-NOTICE-CH15-JOIN-RAUSTEN",
                "sGradoCh15RaustenJoin",
                "GRADO_CHAR_LARACHEL",
            ),
        )

        env = _load_c_enum_constants(
            ROOT / "include/event.h",
            ROOT / "include/eventscript.h",
            ROOT / "include/constants/characters.h",
            ROOT / "include/constants/songs.h",
            ROOT / "examples/restoration-of-grado/include/grado_roster.h",
        )
        cc = shutil.which("gcc") or shutil.which("cc")
        self.assertIsNotNone(cc, "host C preprocessor required for EventScr bytecode audit")
        assert cc is not None

        def _parse_preprocessed_event_ops(
            pp_text: str, sym: str
        ) -> list[tuple[int, int, int, int | None, str | None]]:
            m = re.search(rf"\b{sym}\s*\[\s*\]\s*=\s*\{{(.*?)\}};", pp_text, re.S)
            self.assertIsNotNone(m, f"missing preprocessed EventScr array {sym}")
            assert m is not None
            raw_items = [tok.strip() for tok in m.group(1).split(",") if tok.strip()]
            words = [_eval_event_word(tok, env) for tok in raw_items]
            ops: list[tuple[int, int, int, int | None, str | None]] = []
            pc = 0
            while pc < len(words):
                w = words[pc]
                if w is None:
                    pc += 1
                    continue
                cmd = (w >> 8) & 0xFF
                len_half = (w >> 4) & 0xF
                sub = w & 0xF
                arg0 = (w >> 16) & 0xFFFF
                stride = (len_half // 2) if len_half >= 2 else 1
                arg1_int = words[pc + 1] if (stride >= 2 and pc + 1 < len(words)) else None
                arg1_raw = raw_items[pc + 1] if (stride >= 2 and pc + 1 < len(raw_items)) else None
                ops.append((cmd, sub, arg0, arg1_int, arg1_raw))
                if cmd == env["EV_CMD_END"]:
                    break
                pc += stride
            return ops

        def _has_beq_guarded_focus(
            ops: list[tuple[int, int, int, int | None, str | None]], focus_pid: int
        ) -> bool:
            ev_sval = env["EV_CMD_SVAL"]
            ev_asmc = env["EV_CMD_ASMC"]
            ev_branch = env["EV_CMD_BRANCH"]
            sub_beq = env["EVSUBCMD_BEQ"]
            ev_cam = env["EV_CMD_CAMERACONTROL"]
            sub_cam_char = env["EVSUBCMD_CAMERA_CHAR"]
            ev_cur = env["EV_CMD_DISPLAYCURSOR"]
            sub_cur_unit = env["EVSUBCMD_CURSOR_UNIT"]
            sub_cure = env["EVSUBCMD_CURE"]
            ev_stal = env["EV_CMD_STALL"]
            ev_label = env["EV_CMD_LABEL"]
            expected_branch_slots = env["EVT_SLOT_C"] | (env["EVT_SLOT_0"] << 16)
            for i in range(len(ops) - 7):
                c0, _, a0, v0, _ = ops[i]
                c1, s1, _, _, raw1 = ops[i + 1]
                c2, s2, lbl, slots2, _ = ops[i + 2]
                c3, s3, a3, _, _ = ops[i + 3]
                c4, s4, a4, _, _ = ops[i + 4]
                c5, _, a5, _, _ = ops[i + 5]
                c6, s6, _, _, _ = ops[i + 6]
                c7, _, a7, _, _ = ops[i + 7]
                if (
                    c0 == ev_sval and a0 == env["EVT_SLOT_2"] and v0 == focus_pid
                    and c1 == ev_asmc and s1 == 0 and raw1 is not None
                    and re.search(r"\bGrado_SlotCIsUnitVisibleOnMap\b", raw1)
                    and c2 == ev_branch and s2 == sub_beq and slots2 == expected_branch_slots
                    and c3 == ev_cam and s3 == sub_cam_char and a3 == focus_pid
                    and c4 == ev_cur and s4 == sub_cur_unit and a4 == focus_pid
                    and c5 == ev_stal and a5 == 45
                    and c6 == ev_cur and s6 == sub_cure
                    and c7 == ev_label and a7 == lbl
                ):
                    return True
            return False

        def _preprocess_c(c_path: Path, inc_root: Path) -> str:
            cp = subprocess.run(
                [
                    cc,
                    "-E",
                    "-P",
                    "-DMODERN=1",
                    "-I", str(inc_root / "include"),
                    "-I", str(ROOT / "include"),
                    "-I", str(ROOT),
                    str(c_path),
                ],
                cwd=ROOT,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(cp.returncode, 0, f"gcc -E failed on {c_path}: {cp.stderr}")
            return cp.stdout

        seen_returning_allies: set[str] = set()
        with tempfile.TemporaryDirectory(prefix="grado-returning-join-pp-") as td_s:
            td = Path(td_s)
            msg_h = _generate_msg_header(td)
            macro_to_release_id = {mac: mid for mid, mac in _parse_msg_header_ids(msg_h).items()}

            for c_file, open_sym, auto_join, talk_sids, expected_allies, notice_sid, load_arr, focus_char in chapter_specs:
                # 1. Verify notice segment is bound & registered in short_ui_resources.
                self.assertIn(notice_sid, segs)
                self.assertEqual(segs[notice_sid]["kind"], "ui_notice")
                self.assertEqual(segs[notice_sid]["renderer"], "box_dialogue_192")
                self.assertIn(notice_sid, short_ui)
                self.assertEqual(short_ui[notice_sid]["surface"], "event_popup_notice")
                self.assertFalse(short_ui[notice_sid]["graphic_carrier"])

                # 2. Verify every returning ally in this chapter is bound as a speaker AND has [LoadFace][FID_*]
                #    in en/ja/zh-Hans pre-prep dialogue segments.
                for ally in expected_allies:
                    seen_returning_allies.add(ally)
                    fid_tok = speakers[ally]["fid_token"]
                    self.assertTrue(
                        any(ally in segs[sid]["speakers"] for sid in talk_sids),
                        f"{c_file}: {ally} missing from speakers of {talk_sids}",
                    )
                    for loc in ("en", "ja", "zh-Hans"):
                        self.assertTrue(
                            any(f"[LoadFace][{fid_tok}]" in cats[loc][sid] for sid in talk_sids),
                            f"{loc}:{c_file}: [LoadFace][{fid_tok}] missing from {talk_sids}",
                        )

                # 3. Decode REAL preprocessed 32-bit FE8 EventScr bytecode strictly before CALL(EventScr_CommonPrep).
                c_path = ROOT / "examples/restoration-of-grado/src" / c_file
                pp_out = _preprocess_c(c_path, td)
                open_ops = _parse_preprocessed_event_ops(pp_out, open_sym)
                prep_pos = next(
                    (
                        idx
                        for idx, (cmd, _sub, _a0, _a1i, a1r) in enumerate(open_ops)
                        if cmd == env["EV_CMD_CALL"] and a1r is not None and re.search(r"\bEventScr_CommonPrep\b", a1r)
                    ),
                    -1,
                )
                self.assertGreater(prep_pos, 0, f"{open_sym} missing EV_CMD_CALL(EventScr_CommonPrep)")
                pre_prep_ops = open_ops[:prep_pos]

                focus_pid = env[focus_char]
                self.assertTrue(
                    _has_beq_guarded_focus(pre_prep_ops, focus_pid),
                    f"{open_sym}: missing visibility-guarded Grado_SlotCIsUnitVisibleOnMap/CAMERA_CAHR/CUMO_CHAR/STAL(45)/CURE for {focus_char}",
                )

                shown_msg_ids = {
                    a0
                    for cmd, sub, a0, _a1i, _a1r in pre_prep_ops
                    if cmd == env["EV_CMD_DISPLAYTEXT"] and sub == env["EVSUBCMD_TEXTSHOW"]
                }
                for sid in talk_sids:
                    expected_mid = macro_to_release_id[segs[sid]["macro"]]
                    self.assertIn(expected_mid, shown_msg_ids, f"{open_sym} missing TEXTSHOW({sid})")

                notice_mid = macro_to_release_id[segs[notice_sid]["macro"]]
                if auto_join:
                    if c_file == "ch08_events.c":
                        self.assertTrue(
                            any(
                                cmd == env["EV_CMD_BGMOVERWRITE"]
                                and sub == env["EVSUBCMD_MUSS"]
                                and a0 == env["SONG_COMRADES"]
                                for cmd, sub, a0, _a1i, _a1r in pre_prep_ops
                            ),
                            f"{open_sym}: missing MUSS(SONG_COMRADES) before EventScr_CommonPrep",
                        )
                        self.assertTrue(
                            any(
                                cmd == env["EV_CMD_BGMOVERWRITE"] and sub == env["EVSUBCMD_MURE"]
                                for cmd, sub, _a0, _a1i, _a1r in pre_prep_ops
                            ),
                            f"{open_sym}: missing MURE before EventScr_CommonPrep",
                        )
                    else:
                        # BGM1 (ms=0) opening songs must transition via MUSC(SONG_COMRADES) -> MUSC(<open_song>),
                        # never MUSS/MURE (which only pause/resume gMPlayInfo_BGM2 and silence BGM1 on MURE).
                        musc_songs = [
                            a0
                            for cmd, _sub, a0, _a1i, _a1r in pre_prep_ops
                            if cmd == env["EV_CMD_BGMCHANGE_12"]
                        ]
                        self.assertEqual(
                            len(musc_songs),
                            3,
                            f"{open_sym}: expected [openSong, SONG_COMRADES, openSong] MUSC sequence, got {musc_songs}",
                        )
                        self.assertEqual(musc_songs[1], env["SONG_COMRADES"])
                        self.assertEqual(musc_songs[0], musc_songs[2])
                        self.assertFalse(
                            any(cmd == env["EV_CMD_BGMOVERWRITE"] for cmd, *_ in pre_prep_ops),
                            f"{open_sym}: unexpected MUSS/MURE on BGM1 (ms=0) opening",
                        )
                    self.assertFalse(
                        any(cmd == env["EV_CMD_BGMCHANGE_13"] for cmd, *_ in pre_prep_ops),
                        f"{open_sym}: unexpected EV_CMD_BGMCHANGE_13 before EventScr_CommonPrep",
                    )
                    assert load_arr is not None
                    self.assertTrue(
                        any(
                            pre_prep_ops[i][0] == env["EV_CMD_LOADUNIT"]
                            and pre_prep_ops[i][1] == env["EVSUBCMD_LOAD1"]
                            and pre_prep_ops[i][2] == 0
                            and pre_prep_ops[i][4] is not None
                            and re.search(rf"\b{load_arr}\b", pre_prep_ops[i][4])
                            and i + 1 < len(pre_prep_ops)
                            and pre_prep_ops[i + 1][0] == env["EV_CMD_ENUN"]
                            for i in range(len(pre_prep_ops))
                        ),
                        f"{open_sym}: missing LOAD1(0x0, {load_arr}) + ENUN before EventScr_CommonPrep",
                    )
                    self.assertIn(notice_mid, shown_msg_ids, f"{open_sym} missing notice TEXTSHOW({notice_sid})")
                else:
                    talk_ops = _parse_preprocessed_event_ops(pp_out, "EventScr_GradoCh09_TalkArtur")
                    talk_msgs = {
                        a0
                        for cmd, sub, a0, _a1i, _a1r in talk_ops
                        if cmd == env["EV_CMD_DISPLAYTEXT"] and sub == env["EVSUBCMD_TEXTSHOW"]
                    }
                    self.assertTrue(
                        any(
                            cmd == env["EV_CMD_BGMOVERWRITE"]
                            and sub == env["EVSUBCMD_MUSS"]
                            and a0 == env["SONG_COMRADES"]
                            for cmd, sub, a0, _a1i, _a1r in talk_ops
                        )
                    )
                    self.assertTrue(
                        any(
                            cmd == env["EV_CMD_BGMOVERWRITE"] and sub == env["EVSUBCMD_MURE"]
                            for cmd, sub, _a0, _a1i, _a1r in talk_ops
                        )
                    )
                    self.assertIn(notice_mid, talk_msgs)

            # Bytecode-audit controls:
            # (a) Semantics-preserving whitespace formatting `CALL ( EventScr_CommonPrep )` still passes.
            ch06_src = (ROOT / "examples/restoration-of-grado/src/ch06_events.c").read_text(encoding="utf-8")
            reformatted = td / "ch06_reformatted.c"
            reformatted.write_text(
                ch06_src
                .replace('#include "../include/', '#include "examples/restoration-of-grado/include/')
                .replace("CALL(EventScr_CommonPrep)", "CALL ( EventScr_CommonPrep )"),
                encoding="utf-8",
            )
            rf_ops = _parse_preprocessed_event_ops(_preprocess_c(reformatted, td), "EventScr_GradoCh06_Opening")
            rf_prep = next(
                (
                    idx
                    for idx, (cmd, _sub, _a0, _a1i, a1r) in enumerate(rf_ops)
                    if cmd == env["EV_CMD_CALL"] and a1r is not None and re.search(r"\bEventScr_CommonPrep\b", a1r)
                ),
                -1,
            )
            self.assertGreater(rf_prep, 0)
            self.assertTrue(_has_beq_guarded_focus(rf_ops[:rf_prep], env["GRADO_CHAR_FRANZ"]))

            # (b) Negative controls: dropping the BEQ guard OR weakening to CHECK_ALIVE MUST fail!
            unguarded = td / "ch06_unguarded.c"
            unguarded.write_text(
                ch06_src
                .replace('#include "../include/', '#include "examples/restoration-of-grado/include/')
                .replace("BEQ(0x30, EVT_SLOT_C, EVT_SLOT_0)", ""),
                encoding="utf-8",
            )
            ug_ops = _parse_preprocessed_event_ops(_preprocess_c(unguarded, td), "EventScr_GradoCh06_Opening")
            self.assertFalse(_has_beq_guarded_focus(ug_ops, env["GRADO_CHAR_FRANZ"]))

            weak_alive = td / "ch06_weak_alive.c"
            weak_alive.write_text(
                ch06_src
                .replace('#include "../include/', '#include "examples/restoration-of-grado/include/')
                .replace(
                    "SVAL(EVT_SLOT_2, GRADO_CHAR_FRANZ)\n    ASMC(Grado_SlotCIsUnitVisibleOnMap)",
                    "CHECK_ALIVE(GRADO_CHAR_FRANZ)",
                ),
                encoding="utf-8",
            )
            wa_ops = _parse_preprocessed_event_ops(_preprocess_c(weak_alive, td), "EventScr_GradoCh06_Opening")
            self.assertFalse(_has_beq_guarded_focus(wa_ops, env["GRADO_CHAR_FRANZ"]))

            # (c) Exhaustive all-22-chapters EventScr bytecode audit (TC-GRADO-CURSOR-VISIBLE-001):
            #     EVERY CUMO_CHAR instruction across ALL 22 Grado chapter files MUST be directly guarded
            #     by SVAL(EVT_SLOT_2, pid) -> ASMC(Grado_SlotCIsUnitVisibleOnMap) -> BEQ(lbl, C, 0)
            #     -> CAMERA_CAHR(pid) -> CUMO_CHAR(pid) -> STAL(...) -> CURE -> LABEL(lbl)!
            total_cumo_char_sites = 0
            ev_sval = env["EV_CMD_SVAL"]
            ev_asmc = env["EV_CMD_ASMC"]
            ev_branch = env["EV_CMD_BRANCH"]
            sub_beq = env["EVSUBCMD_BEQ"]
            ev_cam = env["EV_CMD_CAMERACONTROL"]
            sub_cam_char = env["EVSUBCMD_CAMERA_CHAR"]
            ev_cur = env["EV_CMD_DISPLAYCURSOR"]
            sub_cur_unit = env["EVSUBCMD_CURSOR_UNIT"]
            sub_cur_flash_unit = env["EVSUBCMD_CURSOR_FLASHING_UNIT"]
            sub_cure = env["EVSUBCMD_CURE"]
            ev_stal = env["EV_CMD_STALL"]
            ev_label = env["EV_CMD_LABEL"]
            expected_branch_slots = env["EVT_SLOT_C"] | (env["EVT_SLOT_0"] << 16)
            for c_path in sorted((ROOT / "examples/restoration-of-grado/src").glob("ch*_events.c")):
                pp_all = _preprocess_c(c_path, td)
                for m_arr in re.finditer(r"\b(EventScr_\w+)\s*\[\s*\]\s*=\s*\{", pp_all):
                    scr_sym = m_arr.group(1)
                    ops = _parse_preprocessed_event_ops(pp_all, scr_sym)
                    for idx, (cmd, sub, a0, _a1i, _a1r) in enumerate(ops):
                        if cmd == ev_cur and sub in (sub_cur_unit, sub_cur_flash_unit):
                            total_cumo_char_sites += 1
                            self.assertGreaterEqual(idx, 4, f"{c_path.name}:{scr_sym} unguarded CUMO_CHAR({a0})")
                            self.assertLess(idx + 3, len(ops), f"{c_path.name}:{scr_sym} truncated CUMO_CHAR({a0})")
                            c0, _, s2_slot, s2_val, _ = ops[idx - 4]
                            c1, s1, _, _, raw1 = ops[idx - 3]
                            c2, s2, lbl, slots2, _ = ops[idx - 2]
                            c3, s3, cam_pid, _, _ = ops[idx - 1]
                            c5, _, stal_frames, _, _ = ops[idx + 1]
                            c6, s6, _, _, _ = ops[idx + 2]
                            c7, _, lbl_end, _, _ = ops[idx + 3]
                            self.assertTrue(
                                c0 == ev_sval and s2_slot == env["EVT_SLOT_2"] and s2_val == a0
                                and c1 == ev_asmc and s1 == 0 and raw1 is not None
                                and re.search(r"\bGrado_SlotCIsUnitVisibleOnMap\b", raw1)
                                and c2 == ev_branch and s2 == sub_beq and slots2 == expected_branch_slots
                                and c3 == ev_cam and s3 == sub_cam_char and cam_pid == a0
                                and c5 == ev_stal and stal_frames > 0
                                and c6 == ev_cur and s6 == sub_cure
                                and c7 == ev_label and lbl_end == lbl,
                                f"{c_path.name}:{scr_sym} CUMO_CHAR({a0}) missing Grado_SlotCIsUnitVisibleOnMap visibility guard",
                            )
            self.assertEqual(total_cumo_char_sites, 16)

        self.assertEqual(
            seen_returning_allies,
            {
                "CHAR-FRANZ", "CHAR-VANESSA", "CHAR-NEIMI", "CHAR-COLM",
                "CHAR-GERIK", "CHAR-MARISA", "CHAR-TETHYS",
                "CHAR-ARTUR", "CHAR-SALEH", "CHAR-EWAN",
                "CHAR-TANA", "CHAR-LARACHEL", "CHAR-DOZLA",
            },
        )

        # Negative control: omitting a joining speaker's portrait binding fails adapter validation closed.
        with tempfile.TemporaryDirectory(prefix="grado-returning-join-neg-") as tmp:
            d = _copy_text_dir(Path(tmp) / "missing_speaker")
            bdoc = json.loads((d / "bindings.json").read_text(encoding="utf-8"))
            for seg in bdoc["segments"]:
                if seg["segment_id"] == "SCN-CH08-JOIN-MERCS":
                    seg["speakers"] = ["CHAR-AMELIA", "CHAR-GERIK", "CHAR-TETHYS"]
                    break
            (d / "bindings.json").write_text(json.dumps(bdoc, ensure_ascii=False), encoding="utf-8")
            with self.assertRaisesRegex(GradoNarrativeError, "not bound by segment speakers"):
                self.adapter.validate_grado_bindings(d, repo_root=ROOT)

    def test_tc_grado_hidden_treasure_opening_hint_001(self):
        """TC-GRADO-HIDDEN-TREASURE-HINT-001 (#729): every Restoration of Grado chapter with
        buried/hidden-treasure AREA events plays a pre-prep opening dialogue reminding players
        of buried treasures and thief exploration across en/ja/zh-Hans without adding new CJK glyphs."""
        GradoNarrativeError = self.adapter.GradoNarrativeError
        info = self.adapter.validate_grado_bindings(GRADO_TEXT_DIR, repo_root=ROOT)
        segs_by_id = {s["segment_id"]: s for s in info["bindings"]["segments"]}
        segs_by_macro = {s["macro"]: s for s in info["bindings"]["segments"]}
        catalogs = {
            loc: json.loads((GRADO_TEXT_DIR / f"catalog.{loc}.json").read_text(encoding="utf-8"))["strings"]
            for loc in ("en", "ja", "zh-Hans")
        }

        def _extract_c_func_body(clean: str, fn_name: str) -> str:
            """Extract the full balanced-brace body of a C function definition in `clean`."""
            for m in re.finditer(rf"\b{re.escape(fn_name)}\s*\([^;{{}}]*\)\s*\{{", clean):
                start = m.end() - 1
                depth = 0
                i = start
                n = len(clean)
                in_quote: str | None = None
                while i < n:
                    ch = clean[i]
                    if in_quote is not None:
                        if ch == "\\" and i + 1 < n:
                            i += 2
                            continue
                        if ch == in_quote:
                            in_quote = None
                    elif ch in ('"', "'"):
                        in_quote = ch
                    elif ch == "{":
                        depth += 1
                    elif ch == "}":
                        depth -= 1
                        if depth == 0:
                            return clean[start + 1 : i]
                    i += 1
            return ""

        def _collect_reachable_c_bodies(clean: str, roots: list[str]) -> str:
            """Follow same-file C helper calls transitively from `roots` using balanced braces."""
            visited: set[str] = set()
            queue = list(roots)
            chunks: list[str] = []
            while queue:
                fn = queue.pop(0)
                if fn in visited:
                    continue
                visited.add(fn)
                body = _extract_c_func_body(clean, fn)
                if not body:
                    continue
                chunks.append(body)
                for callee in re.findall(r"\b([A-Za-z_][A-Za-z0-9_]*)\s*\(", body):
                    if callee not in visited and callee not in ("if", "for", "while", "switch", "return", "sizeof"):
                        queue.append(callee)
            return "\n".join(chunks)

        def _audit_hidden_treasure_chapters(chapter_sources: dict[str, str]) -> dict[str, list[str]]:
            """Return {filename: [pre-prep thief-hint segment IDs]} for every chapter containing
            hidden-treasure AREA events, failing closed if any such chapter lacks a pre-prep hint."""
            found: dict[str, list[str]] = {}
            for fname, raw_src in sorted(chapter_sources.items()):
                clean = re.sub(r"/\*.*?\*/", "", raw_src, flags=re.S)
                clean = re.sub(r"//[^\n]*", "", clean)
                area_scripts = re.findall(
                    r"\bAREA\s*\([^,]+,\s*(\w+)\s*,",
                    clean,
                )
                has_hidden_treasure_area = False
                for scr_name in area_scripts:
                    # Collect the AREA script and any same-file CALL(...) sub-scripts.
                    scr_queue = [scr_name]
                    scr_visited: set[str] = set()
                    combined_scr: list[str] = []
                    while scr_queue:
                        cur_scr = scr_queue.pop(0)
                        if cur_scr in scr_visited:
                            continue
                        scr_visited.add(cur_scr)
                        sm = re.search(
                            rf"EventScr\s+{re.escape(cur_scr)}\s*\[\s*\]\s*=\s*\{{(.*?)\}};",
                            clean,
                            re.S,
                        )
                        if not sm:
                            continue
                        sbody = sm.group(1)
                        combined_scr.append(sbody)
                        for sub_scr in re.findall(r"\bCALL\s*\(\s*(\w+)\s*\)", sbody):
                            if sub_scr not in scr_visited:
                                scr_queue.append(sub_scr)
                    full_scr = "\n".join(combined_scr)
                    if not re.search(r"\bGIVEITEMTO\s*\(", full_scr):
                        continue
                    asmcs = re.findall(r"\bASMC\s*\(\s*(\w+)\s*\)", full_scr)
                    reachable_c = _collect_reachable_c_bodies(clean, asmcs)
                    if any(
                        tok in reachable_c
                        for tok in ("CA_THIEF", "CLASS_THIEF", "CLASS_ROGUE", "NextRN_100")
                    ):
                        has_hidden_treasure_area = True
                        break
                if not has_hidden_treasure_area:
                    continue

                open_m = re.search(
                    r"EventScr\s+EventScr_Grado\w+_Opening\s*\[\s*\]\s*=\s*\{(.*?)\};",
                    clean,
                    re.S,
                )
                if not open_m:
                    raise AssertionError(f"{fname}: hidden-treasure chapter missing Opening EventScr")
                open_body = open_m.group(1)
                prep_m = re.search(r"\bCALL\s*\(\s*EventScr_CommonPrep\s*\)", open_body)
                if prep_m is None:
                    raise AssertionError(f"{fname}: hidden-treasure chapter missing CALL(EventScr_CommonPrep)")
                pre_prep_macros = re.findall(r"\bTEXTSHOW\s*\(\s*(GRADO_MSG_[A-Z0-9_]+)\s*\)", open_body[:prep_m.start()])
                hint_sids: list[str] = []
                for mac in pre_prep_macros:
                    seg = segs_by_macro.get(mac)
                    if not seg or seg["renderer"] != "talk_dialogue_240":
                        continue
                    sid = seg["segment_id"]
                    en_txt = catalogs["en"][sid].lower()
                    ja_txt = catalogs["ja"][sid]
                    zh_txt = catalogs["zh-Hans"][sid]
                    if (
                        "thief" in en_txt
                        and ("sand" in en_txt or "buried" in en_txt or "treasure" in en_txt)
                        and "盗賊" in ja_txt
                        and ("砂" in ja_txt or "財宝" in ja_txt)
                        and "盗贼" in zh_txt
                        and ("沙" in zh_txt or "宝" in zh_txt)
                    ):
                        hint_sids.append(sid)
                if not hint_sids:
                    raise AssertionError(
                        f"{fname}: hidden-treasure chapter lacks pre-prep trilingual thief-search opening dialogue"
                    )
                found[fname] = hint_sids
            return found

        src_dir = ROOT / "examples/restoration-of-grado/src"
        all_chapters = {p.name: p.read_text(encoding="utf-8") for p in sorted(src_dir.glob("ch*_events.c"))}
        self.assertEqual(len(all_chapters), 22)

        audited = _audit_hidden_treasure_chapters(all_chapters)
        self.assertEqual(audited, {"ch08_events.c": ["SCN-CH08-OPEN-TREASURE-HINT"]})

        # Verify CH-08 segment metadata, speaker bindings, ordering, and zero new CJK glyphs.
        seg = segs_by_id["SCN-CH08-OPEN-TREASURE-HINT"]
        self.assertEqual(seg["chapter"], "CH-08")
        self.assertEqual(seg["renderer"], "talk_dialogue_240")
        self.assertEqual(seg["speakers"], ["CHAR-AMELIA", "CHAR-GERIK"])
        ch08_src = all_chapters["ch08_events.c"]
        ch08_open = re.search(
            r"EventScr\s+EventScr_GradoCh08_Opening\s*\[\s*\]\s*=\s*\{(.*?)\};",
            ch08_src,
            re.S,
        )
        assert ch08_open is not None
        open_body = ch08_open.group(1)
        m_notice = re.search(r"\bTEXTSHOW\s*\(\s*GRADO_MSG_UI_NOTICE_CH08_JOIN_MERCS\s*\)", open_body)
        m_hint = re.search(r"\bTEXTSHOW\s*\(\s*GRADO_MSG_SCN_CH08_OPEN_TREASURE_HINT\s*\)", open_body)
        m_prep = re.search(r"\bCALL\s*\(\s*EventScr_CommonPrep\s*\)", open_body)
        assert m_notice is not None and m_hint is not None and m_prep is not None
        self.assertLess(m_notice.start(), m_hint.start())
        self.assertLess(m_hint.start(), m_prep.start())

        # Whitespace-only positive control: reformatting EventScr macros with extra spaces/newlines
        # preserves acceptance of CH-08 without falsely flagging missing Prep or missing hint.
        mut_ws_valid = dict(all_chapters)
        ws_ch08 = re.sub(
            r"\bCALL\s*\(\s*EventScr_CommonPrep\s*\)",
            "CALL ( EventScr_CommonPrep )",
            ch08_src,
        )
        ws_ch08 = re.sub(
            r"\bGIVEITEMTO\s*\(\s*CHAR_EVT_ACTIVE_UNIT\s*\)",
            "GIVEITEMTO (\n        CHAR_EVT_ACTIVE_UNIT\n    )",
            ws_ch08,
        )
        ws_ch08 = re.sub(
            r"\bTEXTSHOW\s*\(\s*GRADO_MSG_SCN_CH08_OPEN_TREASURE_HINT\s*\)",
            "TEXTSHOW ( GRADO_MSG_SCN_CH08_OPEN_TREASURE_HINT )",
            ws_ch08,
        )
        mut_ws_valid["ch08_events.c"] = ws_ch08
        self.assertEqual(
            _audit_hidden_treasure_chapters(mut_ws_valid),
            {"ch08_events.c": ["SCN-CH08-OPEN-TREASURE-HINT"]},
        )

        # Zero new CJK glyphs required against committed talk font corpora.
        for loc in ("ja", "zh-Hans"):
            corpus_chars = set(
                (ROOT / f"examples/restoration-of-grado/fonts/corpora/{loc}.talk.txt").read_text(encoding="utf-8")
            )
            visible = re.sub(r"\[[^\]]+\]", "", catalogs[loc]["SCN-CH08-OPEN-TREASURE-HINT"])
            missing = sorted({c for c in visible if ord(c) > 0x7F and c not in corpus_chars})
            self.assertEqual(missing, [], f"{loc} introduced missing talk glyphs: {missing}")

        # Release providers stay cleanly in sync.
        rel_info = self.adapter.check_grado_release_providers(GRADO_TEXT_DIR, repo_root=ROOT)
        self.assertEqual(rel_info["release_target_count"], 4479)

        # Negative control 1: removing CH-08's hint TEXTSHOW (including whitespace-reformatted form)
        # fails the 22-chapter audit closed.
        mut_removed = dict(all_chapters)
        removed_src, n_removed = re.subn(
            r"\bTEXTSHOW\s*\(\s*GRADO_MSG_SCN_CH08_OPEN_TREASURE_HINT\s*\)",
            "",
            ws_ch08,
        )
        self.assertGreaterEqual(n_removed, 1)
        mut_removed["ch08_events.c"] = removed_src
        with self.assertRaisesRegex(AssertionError, "lacks pre-prep trilingual thief-search opening dialogue"):
            _audit_hidden_treasure_chapters(mut_removed)

        # Negative control 2: moving CH-08's hint TEXTSHOW after EventScr_CommonPrep fails closed
        # independently of formatting/indentation.
        mut_post_prep = dict(all_chapters)
        post_prep_src, n_swapped = re.subn(
            r"(TEXTSTART\s+TEXTSHOW\s*\(\s*GRADO_MSG_SCN_CH08_OPEN_TREASURE_HINT\s*\)\s+TEXTEND\s+REMA)"
            r"(\s+)"
            r"(CALL\s*\(\s*EventScr_CommonPrep\s*\))",
            r"\3\2\1",
            ws_ch08,
        )
        self.assertEqual(n_swapped, 1)
        mut_post_prep["ch08_events.c"] = post_prep_src
        with self.assertRaisesRegex(AssertionError, "lacks pre-prep trilingual thief-search opening dialogue"):
            _audit_hidden_treasure_chapters(mut_post_prep)

        # Negative control 3: a second chapter gaining a hidden-treasure AREA event via a
        # wrapper ASMC calling a braced chapter-local helper (matching GradoCh08_TryFindDesertTreasure's
        # nested-brace shape) with whitespace-spaced GIVEITEMTO / CALL macros without a pre-prep hint
        # still fails closed.
        mut_extra_ch = dict(all_chapters)
        mut_extra_ch["ch09_events.c"] = (
            re.sub(
                r"\bCALL\s*\(\s*EventScr_CommonPrep\s*\)",
                "CALL ( EventScr_CommonPrep )",
                all_chapters["ch09_events.c"],
            )
            + "\nstatic int Synth_TryFindBuried(u16 flag) {\n"
            + "    if (gActiveUnit == NULL) { ClearFlag(flag); return 0; }\n"
            + "    if ((UNIT_CATTRIBUTES(gActiveUnit) & CA_THIEF) != 0 || NextRN_100() < 10) { return 1; }\n"
            + "    ClearFlag(flag); return 0;\n"
            + "}\n"
            + "static void Synth_CheckHiddenWrapper(void) { Synth_TryFindBuried(EVFLAG_TMP(30)); }\n"
            + "static CONST_DATA EventScr EventScr_SynthHidden[] = { ASMC ( Synth_CheckHiddenWrapper ) GIVEITEMTO ( CHAR_EVT_ACTIVE_UNIT ) ENDA };\n"
            + "AREA ( EVFLAG_TMP(30), EventScr_SynthHidden, 1, 1, 2, 2 )\n"
        )
        with self.assertRaisesRegex(AssertionError, r"ch09_events\.c: hidden-treasure chapter lacks pre-prep"):
            _audit_hidden_treasure_chapters(mut_extra_ch)

        # Negative control 4: omitting CHAR-GERIK from SCN-CH08-OPEN-TREASURE-HINT speakers fails adapter closed.
        with tempfile.TemporaryDirectory(prefix="grado-treasure-hint-neg-") as tmp:
            d = _copy_text_dir(Path(tmp) / "missing_gerik")
            bdoc = json.loads((d / "bindings.json").read_text(encoding="utf-8"))
            for s in bdoc["segments"]:
                if s["segment_id"] == "SCN-CH08-OPEN-TREASURE-HINT":
                    s["speakers"] = ["CHAR-AMELIA"]
                    break
            (d / "bindings.json").write_text(json.dumps(bdoc, ensure_ascii=False), encoding="utf-8")
            with self.assertRaisesRegex(GradoNarrativeError, "not bound by segment speakers"):
                self.adapter.validate_grado_bindings(d, repo_root=ROOT)

    def test_tc_grado_char_desc_001_all_character_names_and_descriptions_are_consistent(self):
        """TC-GRADO-CHAR-DESC-001 (#701): verify every GRADO_CHAR_* slot across all 22 chapters
        has consistent, non-empty, role-accurate names and descriptions across en/ja/zh-Hans."""
        import copy
        from scripts.localization.game_catalog.english_source import load_english_source_entries
        from scripts.localization.game_locales.parsers import parse_hash_indexed

        # 1. Parse all GRADO_CHAR_* IDs from grado_roster.h and CHARACTER_* constants.
        char_h = (ROOT / "include/constants/characters.h").read_text(encoding="utf-8")
        const_to_cid = {
            m.group(1): int(m.group(2), 0)
            for m in re.finditer(r"(CHARACTER_[A-Za-z0-9_]+)\s*=\s*(0x[0-9A-Fa-f]+|\d+)", char_h)
        }
        roster_h = (ROOT / "examples/restoration-of-grado/include/grado_roster.h").read_text(encoding="utf-8")
        grado_chars: dict[int, str] = {}
        for m in re.finditer(
            r"(GRADO_CHAR_[A-Z0-9_]+)\s*=\s*(CHARACTER_[A-Za-z0-9_]+|0x[0-9A-Fa-f]+|\d+)",
            roster_h,
        ):
            val = m.group(2)
            cid = const_to_cid[val] if val.startswith("CHARACTER_") else int(val, 0)
            grado_chars[cid] = m.group(1)
        self.assertEqual(len(grado_chars), 102)

        # 2. Load committed characters.json and verify build_grado_characters.py matches it exactly.
        chars_doc = json.loads(
            (ROOT / "examples/restoration-of-grado/data/characters.json").read_text(encoding="utf-8")
        )
        builder_spec = importlib.util.spec_from_file_location(
            "build_grado_characters",
            ROOT / "examples/restoration-of-grado/data/build_grado_characters.py",
        )
        assert builder_spec is not None and builder_spec.loader is not None
        builder_mod = importlib.util.module_from_spec(builder_spec)
        builder_spec.loader.exec_module(builder_mod)
        rebuilt_doc = builder_mod.build_characters_document(ROOT)
        self.assertEqual(chars_doc, rebuilt_doc, "characters.json drifted from build_grado_characters.py")

        # 3. Resolve all release message IDs across en, ja, and zh-Hans.
        bindings = json.loads((GRADO_TEXT_DIR / "bindings.json").read_text(encoding="utf-8"))
        en_entries = load_english_source_entries(
            GRADO_TEXT_DIR / "release_texts.txt",
            GRADO_TEXT_DIR / "textdefs.txt",
            target_count=3414 + len(bindings["segments"]),
        )
        en_by_id = {e.target_id: e.message_text.strip() for e in en_entries}
        ja_idx = {
            m.id: m.text.strip()
            for m in parse_hash_indexed((ROOT / "texts/locales/ja/indexed.txt").read_text(encoding="utf-8"))
        }
        zh_idx = {
            m.id: m.text.strip()
            for m in parse_hash_indexed((ROOT / "texts/locales/zh-Hans/indexed.txt").read_text(encoding="utf-8"))
        }
        ja_auth = json.loads((GRADO_TEXT_DIR / "release_authored_ja.json").read_text(encoding="utf-8"))["strings"]
        zh_auth = json.loads((GRADO_TEXT_DIR / "release_authored_zh_hans.json").read_text(encoding="utf-8"))["strings"]
        rows_by_id: dict[int, dict] = {}
        for mp in (ROOT / "texts/locales/mapping/fe8u_target_map.json", GRADO_TEXT_DIR / "release_mapping.json"):
            for row in json.loads(mp.read_text(encoding="utf-8"))["rows"]:
                rows_by_id[int(row["target_id"], 16)] = row
        key_to_tid = {
            row["source"]["translation_key"]: int(row["target_id"], 16)
            for row in json.loads((GRADO_TEXT_DIR / "release_mapping.json").read_text(encoding="utf-8"))["rows"]
            if row["source"]["kind"] == "authored"
        }

        def _resolve_loc(tid: int, idx_map: dict[int, str], auth_map: dict[str, str]) -> str:
            row = rows_by_id.get(tid)
            if not row:
                return ""
            src = row["source"]
            if src["kind"] == "authored":
                return auth_map.get(src["translation_key"], "").strip()
            if src["kind"] in ("fe8j_id", "indexed"):
                sid = int(src.get("source_id") or src["id"], 16)
                return idx_map.get(sid, "").strip()
            return ""

        ch04_civ_cids = frozenset((0xC7, 0xC9, 0xCA, 0xCB))
        forbidden_vanilla_desc_ids = frozenset((0x02AB, 0x02AD, 0x02AE, 0x02AF, 0x02B0))
        forbidden_desc_tokens = ("Carcino", "カルチノ", "卡尔奇诺", "Binks", "ビンクス", "西克斯", "Pablo", "パブロ", "巴勃罗", "Bazba", "バズバ", "帕滋帕")
        repaired_npc_classes = {
            0x97: "CLASS_TRANSPORTER_WAGON",
            0x98: "CLASS_CIVILIAN_M1",
            0x9A: "CLASS_CIVILIAN_M1",
            0x9C: "CLASS_TRANSPORTER_WAGON",
            0xA0: "CLASS_CIVILIAN_M1",
            0xA7: "CLASS_CIVILIAN_M1",
            0xA9: "CLASS_CIVILIAN_M1",
            0xAC: "CLASS_BISHOP",
        }

        # Complete exact (nameTextId, descTextId) contract for all 102 GRADO_CHAR_* slots:
        # - 13 returning FE8 allies retain exact stock (nameTextId, descTextId) from src/data/characters.json.
        # - 5 core FE8 allies pair their Grado UI-NAME-CHAR-* with exact stock descTextId.
        # - 49 authored Grado characters/NPCs/mercenaries pair exact symbolic UI-NAME-<S> / UI-DESC-<S>.
        # - 4 CH-04 civilians, 2 CH-00 flag raiders, 5 brigands, 1 thief, 7 soldiers, 8 remnants, 8 monsters.
        stock_chars = json.loads((ROOT / "src/data/characters.json").read_text(encoding="utf-8"))["characters"]
        stock_by_cid = {
            (r["characterId"] if "characterId" in r else const_to_cid.get(r.get("character", ""), i + 1)): r
            for i, r in enumerate(stock_chars)
        }
        returning_13_cids = (0x04, 0x06, 0x08, 0x09, 0x13, 0x14, 0x15, 0x16, 0x17, 0x18, 0x19, 0x1A, 0x22)
        core_5_name_keys = {
            0x0D: "UI-NAME-CHAR-NATASHA",
            0x0E: "UI-NAME-CHAR-CORMAG",
            0x12: "UI-NAME-CHAR-AMELIA",
            0x1D: "UI-NAME-CHAR-DUESSEL",
            0x1F: "UI-NAME-CHAR-KNOLL",
        }
        authored_1to1_suffixes = {
            0x03: "CHAR-ODO",
            0x05: "CHAR-ELNA",
            0x07: "CHAR-REVA",
            0x0A: "CHAR-HALRIC",
            0x0B: "CHAR-REIN",
            0x10: "CHAR-PERRIN",
            0x11: "CHAR-FALK",
            0x21: "CHAR-VERA",
            0x41: "PHANTOM-RIEV",
            0x42: "PHANTOM-VALTER",
            0x43: "BOSS-CH09-AGITATOR",
            0x44: "PHANTOM-SELENA",
            0x46: "BOSS-CH02-DRUS",
            0x47: "BOSS-CH01-GARR",
            0x48: "BOSS-CH04-HAGEN",
            0x4A: "NPC-CH03-KAHN",
            0x4B: "BOSS-CH05-CORBIN",
            0x4C: "BOSS-CH05X-ECHO",
            0x4D: "CHAR-BALDRIC",
            0x4E: "BOSS-CH06-SELAS",
            0x4F: "CHAR-LUND",
            0x51: "NPC-CH07-ORAN",
            0x52: "BOSS-CH07-DELVIN",
            0x53: "CHAR-WEISS",
            0x57: "BOSS-NEWLYON",
            0x5A: "CHAR-KRAHL",
            0x5B: "BOSS-CH14-VOSK",
            0x68: "BOSS-CH00-RAIDER",
            0x69: "PHANTOM-GLEN",
            0x6A: "BOSS-CH15-HOLK",
            0x6B: "CHAR-RODERICH",
            0x6C: "BOSS-DREAM",
            0x6D: "PHANTOM-CAELLACH",
            0x91: "ENEMY-MERCENARY",
            0x93: "ENEMY-MERCENARY",
            0x97: "NPC-CH08-CONVOY",
            0x98: "NPC-CH09-DOCTOR",
            0x9A: "NPC-CH10-WITNESS",
            0x9B: "ENEMY-MERCENARY",
            0x9C: "NPC-CH11-WAGON",
            0xA0: "NPC-CH13-REFUGEE",
            0xA3: "NPC-ELWIN",
            0xA4: "NPC-VILLAGE-REP",
            0xA5: "NPC-ENVOY",
            0xA7: "NPC-CH16-EVACUEE",
            0xA9: "NPC-CH18-DELEGATE",
            0xAC: "NPC-CHFINAL-MEDIC",
            0xC8: "NPC-CH02-INGRID",
            0xFC: "NPC-CH00-CORTEGE",
        }
        expected_bindings: dict[int, tuple[int, int]] = {}
        for cid in returning_13_cids:
            expected_bindings[cid] = (int(stock_by_cid[cid]["nameTextId"]), int(stock_by_cid[cid]["descTextId"]))
        for cid, name_key in core_5_name_keys.items():
            expected_bindings[cid] = (key_to_tid[name_key], int(stock_by_cid[cid]["descTextId"]))
        for cid, suffix in authored_1to1_suffixes.items():
            expected_bindings[cid] = (key_to_tid[f"UI-NAME-{suffix}"], key_to_tid[f"UI-DESC-{suffix}"])
        for cid in ch04_civ_cids:
            expected_bindings[cid] = (key_to_tid["UI-NAME-NPC-CH04-CIVILIAN"], key_to_tid["UI-DESC-NPC-CH04-CIV"])
        for cid in (0x66, 0x67):
            expected_bindings[cid] = (0x024D, key_to_tid["UI-DESC-ENEMY-CH00-RAIDER"])
        for cid in (0x86, 0x88, 0x96, 0x99, 0x9D):
            expected_bindings[cid] = (0x02DE, key_to_tid["UI-DESC-ENEMY-BRIGAND"])
        expected_bindings[0x85] = (0x02C5, 0x02AC)
        for cid in (0x80, 0x83, 0x87, 0x8C, 0x95, 0xA6, 0xAA):
            expected_bindings[cid] = (0x024D, 0x02A9)
        for cid in (0x89, 0x8A, 0x8D, 0x8E, 0x8F, 0x94, 0x9F, 0xA2):
            expected_bindings[cid] = (0x024E, 0x02AA)
        for cid in (0x8B, 0x90, 0x92, 0x9E, 0xA1, 0xA8, 0xAB, 0xAD):
            expected_bindings[cid] = (0x0255, 0x02B1)
        self.assertEqual(
            set(expected_bindings.keys()),
            set(grado_chars.keys()),
            "expected_bindings must cover every GRADO_CHAR_* slot in grado_roster.h",
        )

        def _audit_character_rows(rows: list[dict]) -> list[str]:
            errors: list[str] = []
            by_cid = {
                (r["characterId"] if "characterId" in r else const_to_cid.get(r.get("character", ""), i + 1)): r
                for i, r in enumerate(rows)
            }
            desc_to_names: dict[int, set[tuple[int, int, str]]] = {}

            for cid, sym in sorted(grado_chars.items()):
                row = by_cid.get(cid)
                if row is None:
                    errors.append(f"0x{cid:02X} ({sym}): missing row in characters.json")
                    continue
                nt = int(row.get("nameTextId", 0))
                dt = int(row.get("descTextId", 0))
                if nt <= 0 or dt <= 0:
                    errors.append(f"0x{cid:02X} ({sym}): zero text id name=0x{nt:04X} desc=0x{dt:04X}")
                    continue

                for loc_label, ntxt, dtxt in (
                    ("en", en_by_id.get(nt, ""), en_by_id.get(dt, "")),
                    ("ja", _resolve_loc(nt, ja_idx, ja_auth), _resolve_loc(dt, ja_idx, ja_auth)),
                    ("zh-Hans", _resolve_loc(nt, zh_idx, zh_auth), _resolve_loc(dt, zh_idx, zh_auth)),
                ):
                    if not ntxt or ntxt in ("[X]", "[.][X]"):
                        errors.append(f"0x{cid:02X} ({sym}) [{loc_label}]: empty nameTextId 0x{nt:04X}")
                    if not dtxt or dtxt in ("[X]", "[.][X]"):
                        errors.append(f"0x{cid:02X} ({sym}) [{loc_label}]: empty descTextId 0x{dt:04X}")
                    for tok in forbidden_desc_tokens:
                        if tok in dtxt:
                            errors.append(f"0x{cid:02X} ({sym}) [{loc_label}]: vanilla leak token {tok!r} in desc 0x{dt:04X}")

                if cid not in ch04_civ_cids:
                    if nt == key_to_tid["UI-NAME-NPC-CH04-CIVILIAN"]:
                        errors.append(f"0x{cid:02X} ({sym}): CH-04 villager name reused outside CH-04")
                    if dt == key_to_tid["UI-DESC-NPC-CH04-CIV"]:
                        errors.append(f"0x{cid:02X} ({sym}): CH-04 villager desc reused outside CH-04")

                if dt in forbidden_vanilla_desc_ids:
                    errors.append(f"0x{cid:02X} ({sym}): forbidden vanilla enemy descTextId 0x{dt:04X}")

                exp_nt, exp_dt = expected_bindings[cid]
                if nt != exp_nt:
                    errors.append(f"0x{cid:02X} ({sym}): expected nameTextId 0x{exp_nt:04X}, got 0x{nt:04X}")
                if dt != exp_dt:
                    errors.append(f"0x{cid:02X} ({sym}): expected descTextId 0x{exp_dt:04X}, got 0x{dt:04X}")

                if cid in repaired_npc_classes and row.get("defaultClass") != repaired_npc_classes[cid]:
                    errors.append(
                        f"0x{cid:02X} ({sym}): expected defaultClass {repaired_npc_classes[cid]}, got {row.get('defaultClass')}"
                    )

                desc_to_names.setdefault(dt, set()).add((nt, cid, sym))

            # Structural invariant: any GRADO_CHAR_* slots sharing one descTextId must share one nameTextId.
            for dt, users in sorted(desc_to_names.items()):
                distinct_names = {nt for nt, _cid, _sym in users}
                if len(distinct_names) > 1:
                    detail = ", ".join(f"0x{c:02X}:{s}(name=0x{n:04X})" for n, c, s in sorted(users))
                    errors.append(f"shared descTextId 0x{dt:04X} spans inconsistent names: {detail}")

            return errors

        # Positive check on committed Restoration of Grado characters.json.
        self.assertEqual(_audit_character_rows(chars_doc["characters"]), [])

        # Negative controls: every regression class must fail closed.
        def _index_by_cid(rows: list[dict]) -> dict[int, dict]:
            return {
                (r["characterId"] if "characterId" in r else const_to_cid.get(r.get("character", ""), i + 1)): r
                for i, r in enumerate(rows)
            }

        # Neg 1: CH-10 Witness (0x9A) and CH-11 Grain Wagon (0x9C) regress to CH-04 villager desc (Discussion #559 #20945185).
        for reg_cid in (0x9A, 0x9C):
            mut1 = copy.deepcopy(chars_doc["characters"])
            _index_by_cid(mut1)[reg_cid]["descTextId"] = key_to_tid["UI-DESC-NPC-CH04-CIV"]
            e1 = _audit_character_rows(mut1)
            self.assertTrue(any(f"0x{reg_cid:02X}" in e and "CH-04 villager desc reused" in e for e in e1), e1)
            self.assertTrue(any("shared descTextId" in e and f"0x{reg_cid:02X}" in e for e in e1), e1)

        # Neg 2: CH-18 Delegate (0xA9) regresses to Villager name/desc or CLASS_MERCENARY.
        mut2 = copy.deepcopy(chars_doc["characters"])
        _index_by_cid(mut2)[0xA9]["nameTextId"] = key_to_tid["UI-NAME-NPC-CH04-CIVILIAN"]
        _index_by_cid(mut2)[0xA9]["defaultClass"] = "CLASS_MERCENARY"
        e2 = _audit_character_rows(mut2)
        self.assertTrue(any("0xA9" in e and "CH-04 villager name reused" in e for e in e2), e2)
        self.assertTrue(any("0xA9" in e and "defaultClass" in e for e in e2), e2)

        # Neg 3: CH-01 Brigand (0x88) leaks vanilla Carcino desc 0x02AD.
        mut3 = copy.deepcopy(chars_doc["characters"])
        _index_by_cid(mut3)[0x88]["descTextId"] = 0x02AD
        e3 = _audit_character_rows(mut3)
        self.assertTrue(any("0x88" in e and "Carcino" in e for e in e3), e3)
        self.assertTrue(any("0x88" in e and "forbidden vanilla enemy descTextId" in e for e in e3), e3)

        # Neg 4: Cross-role description sharing between Doctor (0x98) and Wagon (0x9C).
        mut4 = copy.deepcopy(chars_doc["characters"])
        _index_by_cid(mut4)[0x98]["descTextId"] = key_to_tid["UI-DESC-NPC-CH11-WAGON"]
        e4 = _audit_character_rows(mut4)
        self.assertTrue(any("shared descTextId" in e and "0x98" in e and "0x9C" in e for e in e4), e4)

        # Neg 5: Swapped descTextId pairs across every roster family (inherited returning allies,
        # core allies, authored 1:1 Grado characters, and generic enemy factions) must fail closed.
        for label, cid_a, cid_b in (
            ("returning_neimi_colm", 0x08, 0x09),
            ("core_amelia_knoll", 0x12, 0x1F),
            ("authored_odo_perrin", 0x03, 0x10),
            ("enemy_soldier_remnant", 0x80, 0x89),
        ):
            mut_swap = copy.deepcopy(chars_doc["characters"])
            idx = _index_by_cid(mut_swap)
            idx[cid_a]["descTextId"], idx[cid_b]["descTextId"] = (
                idx[cid_b]["descTextId"],
                idx[cid_a]["descTextId"],
            )
            e_swap = _audit_character_rows(mut_swap)
            self.assertTrue(
                any(f"0x{cid_a:02X}" in e and "expected descTextId" in e for e in e_swap)
                and any(f"0x{cid_b:02X}" in e and "expected descTextId" in e for e in e_swap),
                f"{label}: {e_swap}",
            )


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
            self.assertEqual(en_report["target_count"], 1066)
            self.assertEqual(en_report["reference_admission"]["event_message_count"], 376)
            self.assertEqual(en_report["reference_admission"]["event_continuation_target_count"], 376)
            self.assertEqual(en_report["reference_admission"]["direct_call_count"], 479)
            self.assertEqual(len(en_report["reference_admission"]["character_name_targets"]), 55)
            goal_target_ids = {
                seg["msg_id"].upper().replace("0X", "0x")
                for seg in self.adapter.validate_grado_bindings(GRADO_TEXT_DIR, repo_root=ROOT)["bindings"]["segments"]
                if seg["renderer"] == "goal_window_64"
            }
            admitted_goal_widths = {
                rec["target_id"]: req["max_line_width"]
                for rec in en_report["width_validation"]["en"]["records"]
                if rec["target_id"] in goal_target_ids
                for req in rec.get("requirements", ())
                if any("Text_InsertDrawString(GetStringFromIndex)" in src for src in req.get("sources", ()))
            }
            self.assertEqual(set(admitted_goal_widths), goal_target_ids)
            self.assertTrue(all(w <= 64 for w in admitted_goal_widths.values()), admitted_goal_widths)
            helpbox_targets = {
                rec["target_id"]
                for rec in en_report["width_validation"]["en"]["records"]
                if any(req.get("renderer") == "helpbox" for req in rec.get("requirements", ()))
            }
            self.assertEqual(
                helpbox_targets,
                {
                "0x007A", "0x007B", "0x007C", "0x007D", "0x007E", "0x007F", "0x0080", "0x0081", "0x0082", "0x00D1", "0x00D2", "0x00D3", "0x00D4", "0x00D5", "0x00D6", "0x00EA", "0x00EB", "0x00EC", "0x00ED", "0x00EE", "0x00EF", "0x00F0", "0x00F1", "0x00F2", "0x014D", "0x015A", "0x015B", "0x015C", "0x015D", "0x01A5", "0x01A6", "0x01A7", "0x01F9", "0x01FA", "0x01FB", "0x0205", "0x023F", "0x0240", "0x0241", "0x0242", "0x0243", "0x03F4", "0x03F5", "0x03F6", "0x03F8", "0x03F9", "0x03FB", "0x0417", "0x0418", "0x0419", "0x041B", "0x041D", "0x041F", "0x0421", "0x0422"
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
            self.assertEqual(build.target_count, 1066)
            self.assertEqual([b.locale for b in build.locales], ["ja", "zh-Hans"])
            for bundle in build.locales:
                self.assertEqual(len(bundle.entries), 1066)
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
            self.assertEqual(rep_json["target_count"], 1066)

            # Verify compiled-C 64px Goal Window consumer (InitText(&goalText, 8) +
            # Text_InsertDrawString(..., GetStringTextCenteredPos(64, ...))) independently
            # rejects an >64px objective even if adapter validation is bypassed.
            overwide_goal_texts = work / "overwide_goal_texts.txt"
            overwide_goal_texts.write_text(
                files_a["texts"].read_text(encoding="utf-8").replace(
                    "## GRADO_MSG_UI_OBJ_CH_00\nDefeat boss[X]",
                    "## GRADO_MSG_UI_OBJ_CH_00\nDefeat the captain[X]",
                    1,
                ),
                encoding="utf-8",
            )
            with self.assertRaisesRegex(GameCatalogError, r"64px|exceeds"):
                admit_english_catalog(
                    english_texts_path=overwide_goal_texts,
                    english_definitions_path=GRADO_TEXT_DIR / "textdefs.txt",
                    target_header_path=out_a / "msg.h",
                    compile_context_path=ctx,
                    event_root_path=out_a,
                    fixed_width_aliases_path=files_a["aliases_json"],
                )

            # Overwide English (>40px) AND localized JA (>40px) character names fail real #375 admission.
            d = _copy_text_dir(work / "overwide_name")
            cat = json.loads((d / "catalog.en.json").read_text(encoding="utf-8"))
            cat["strings"]["UI-NAME-BOSS-CH02-DRUS"] = "Banner Captain[X]"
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
            cat_ja["strings"]["UI-NAME-BOSS-CH02-DRUS"] = "旧帝国親衛護旗大隊長[X]"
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

    def test_terminology_consistency_and_negative_controls(self):
        """TC-GRADO-TEXT-CONSISTENCY-001: boss/goal parity, roster parity, and drift negative controls (#623)."""
        report = self.adapter.validate_grado_bindings(GRADO_TEXT_DIR, repo_root=ROOT)
        cats = report["catalogs"]

        # 1. Exact CH-00, CH-07, CH-12, CH-FINAL boss unit-card <-> objective/notice parity.
        self.assertEqual(cats["zh-Hans"]["UI-NAME-BOSS-CH00-RAIDER"], "护旗队长[X]")
        self.assertEqual(cats["zh-Hans"]["UI-OBJ-CH-00"], "击破护旗队长[X]")
        self.assertIn("击破护旗队长", cats["zh-Hans"]["SCN-CH00-OPEN-01.OBJECTIVE_NOTICE"])
        self.assertIn("護旗隊長", cats["ja"]["UI-OBJ-CH-00"])
        self.assertIn("護旗隊長", cats["ja"]["SCN-CH00-OPEN-01.OBJECTIVE_NOTICE"])
        self.assertIn("captain", cats["en"]["SCN-CH00-OPEN-01.OBJECTIVE_NOTICE"].lower())
        self.assertEqual(cats["zh-Hans"]["UI-NAME-BOSS-NEWLYON"], "王子之影[X]")
        self.assertIn("王子之影", cats["zh-Hans"]["UI-OBJ-CH-12"])
        self.assertIn("Shadow", cats["en"]["UI-OBJ-CH-12"])
        self.assertEqual(cats["ja"]["UI-OBJ-CH-02"], "裁決壇を制圧[X]")
        self.assertEqual(cats["zh-Hans"]["UI-NAME-NPC-CH04-CIVILIAN"], "村民[X]")
        self.assertEqual(cats["zh-Hans"]["UI-NAME-BOSS-CH09-AGITATOR"], "暴徒首领[X]")

        # 2. Exact parity between m7_reviewed_corpus.json and trilingual catalogs.
        corpus = json.loads(
            (ROOT / "examples/restoration-of-grado/data/m7_reviewed_corpus.json").read_text(encoding="utf-8")
        )
        for seg in corpus["segments"]:
            sid = seg["segment_id"]
            for loc in ("en", "ja", "zh-Hans"):
                self.assertEqual(seg[loc], cats[loc][sid], f"m7_reviewed_corpus drift on {loc}:{sid}")

        # 3. Exact parity between build_grado_supports.PLAYABLE_ROSTER and live in-game unit-card names
        #    resolved from characters.json + Grado release_mapping / base FE8 indexed tables.
        sup_spec = importlib.util.spec_from_file_location(
            "build_grado_supports_consistency",
            ROOT / "examples/restoration-of-grado/data/build_grado_supports.py",
        )
        sup_mod = importlib.util.module_from_spec(sup_spec)
        assert sup_spec is not None and sup_spec.loader is not None
        sup_spec.loader.exec_module(sup_mod)

        chars_by_id = {
            row["character"]: row
            for row in json.loads(
                (ROOT / "examples/restoration-of-grado/data/characters.json").read_text(encoding="utf-8")
            )["characters"]
            if "character" in row
        }
        rm = json.loads((GRADO_TEXT_DIR / "release_mapping.json").read_text(encoding="utf-8"))
        grado_key_by_mid = {int(r["target_id"], 16): r["source"]["translation_key"] for r in rm["rows"]}
        tmap_by_mid = {
            int(r["target_id"], 16): r["source"]
            for r in json.loads((ROOT / "texts/locales/mapping/fe8u_target_map.json").read_text(encoding="utf-8"))["rows"]
        }

        def _parse_indexed_table(path: Path) -> dict[int, str]:
            out: dict[int, str] = {}
            cur: int | None = None
            buf: list[str] = []
            for line in path.read_text(encoding="utf-8").splitlines():
                if line.startswith("#0x"):
                    if cur is not None:
                        out[cur] = "\n".join(buf).strip()
                    cur = int(line.split()[0][1:], 16)
                    buf = []
                elif cur is not None:
                    buf.append(line)
            if cur is not None:
                out[cur] = "\n".join(buf).strip()
            return out

        base_idx = {
            "ja": _parse_indexed_table(ROOT / "texts/locales/ja/indexed.txt"),
            "zh-Hans": _parse_indexed_table(ROOT / "texts/locales/zh-Hans/indexed.txt"),
        }
        base_auth = {
            loc: json.loads((ROOT / f"texts/locales/authored/catalog.{loc}.json").read_text(encoding="utf-8"))["strings"]
            for loc in ("ja", "zh-Hans")
        }
        for _slug, fe8_char, _sym, _role, _fid, _en_n, ja_n, zh_n, _ch in sup_mod.PLAYABLE_ROSTER:
            nid = int(chars_by_id[fe8_char]["nameTextId"])
            for loc, expected in (("ja", ja_n), ("zh-Hans", zh_n)):
                if nid in grado_key_by_mid:
                    actual = cats[loc][grado_key_by_mid[nid]].removesuffix("[X]")
                else:
                    src = tmap_by_mid[nid]
                    if src["kind"] == "indexed":
                        actual = base_idx[loc][int(src["id"], 16)]
                    else:
                        actual = base_auth[loc][src["translation_key"]].removesuffix("[X]")
                self.assertEqual(
                    expected,
                    actual,
                    f"PLAYABLE_ROSTER {fe8_char} ({loc}) {expected!r} != live unit card {actual!r}",
                )

        # 4. Negative controls: injecting pre-fix boss/goal mismatch or any drifted entity/item spelling fails closed.
        with tempfile.TemporaryDirectory(prefix="grado-terminology-neg-") as tmp:
            work = Path(tmp)
            negative_cases = [
                ("zh_ch00_reported_bug", "zh-Hans", "UI-OBJ-CH-00", "击破护旗首领[X]", "does not match boss unit-card name"),
                ("zh_ch00_arbitrary_boss_mismatch", "zh-Hans", "UI-OBJ-CH-00", "击破蒙面将领[X]", "does not match boss unit-card name"),
                ("zh_ch00_notice_mismatch", "zh-Hans", "SCN-CH00-OPEN-01.OBJECTIVE_NOTICE", "目标：击破护旗首领。[NL]护住送葬队列可获战后奖励。[A][X]", "does not match boss unit-card name"),
                ("ja_ch00_notice_mismatch", "ja", "SCN-CH00-OPEN-01.OBJECTIVE_NOTICE", "軍旗を守る兵の隊長を倒せ。[NL]葬列を守り抜けば報酬を得られる。[A][X]", "does not match boss unit-card name"),
                ("en_ch00_notice_mismatch", "en", "SCN-CH00-OPEN-01.OBJECTIVE_NOTICE", "Defeat the banner guard's leader.[A][NL2]Protect the funeral procession[NL]to earn a survival reward.[A][X]", "does not match boss unit-card name"),
                ("zh_ch04_civ_mismatch", "zh-Hans", "UI-NAME-NPC-CH04-CIVILIAN", "平民[X]", "inconsistent with description"),
                ("zh_ch02_dais_npc_persuade", "zh-Hans", "SCN-CH02-OPEN-01.PART4", "目标：制压议事厅裁决台。[NL]可与奥多、佩兰对话招降。[A][X]", "inconsistent translation '招降'"),
                ("ja_ch02_dais_mismatch", "ja", "UI-OBJ-CH-02", "議事堂を制圧[X]", "CH-02 dais wording"),
                ("zh_amelia_typo", "zh-Hans", "UI-DESC-NPC-ELWIN", "阿米莉亚故乡的村中青年。[X]", "inconsistent translation '阿米莉亚'"),
                ("zh_cormag_drift", "zh-Hans", "UI-DESC-CHAR-FALK", "只愿追随库格归队的[NL]格伦旧部飞龙骑士。[X]", "inconsistent translation '库格'"),
                ("zh_lyon_drift", "zh-Hans", "SCN-CH18X-OPEN-01-TALK", "[OpenMidLeft][LoadFace][FID_Knoll][OpenMidRight][LoadFace][FID_Amelia][OpenMidLeft]记住，这只是里昂[NL]愿望的残响，并非活着的灵魂。[A][OpenMidRight]即便如此……[NL]我们仍可以用活下去的方式回应。[A][X]", "inconsistent translation '里昂'"),
                ("zh_baldric_drift", "zh-Hans", "SCN-CH13-BATTLE-BALDRIC-OTHER", "[OpenMidLeft][LoadFace][FID_GradoBaldric]我巴尔德里克绝不投降！[A][X]", "inconsistent translation '巴尔德里克'"),
                ("zh_returning_char_drift", "zh-Hans", "SCN-CH06-CHOICE-RENAIS.PROMPT_NO_FRANZ", "驿站已经守住，但弗兰兹[NL]倒在了护送途中。[A][X]", "inconsistent translation '弗兰兹'"),
                ("zh_item_drift", "zh-Hans", "SCN-CH12-CHEST-SEAL", "从东北侧宝箱取得大师之证。[A][X]", "inconsistent translation '大师之证'"),
                ("ja_reva_drift", "ja", "UI-NOTICE-SCN-CH01-TALK-REVA", "レヴァが仲間になった。[A][X]", "inconsistent translation 'レヴァ'"),
                ("ja_roderich_drift", "ja", "SCN-CH17-END-01", "五将の幻影は霧散した。[NL]ロデリヒは制憲議場へ向かう。[A][X]", "inconsistent translation 'ロデリヒ'"),
                ("ja_baldric_drift", "ja", "SCN-CH13-BATTLE-BALDRIC-OTHER", "[OpenMidLeft][LoadFace][FID_GradoBaldric]バルドリックは降伏などせぬ！[A][X]", "inconsistent translation 'バルドリック'"),
                ("ja_saleh_drift", "ja", "SCN-CH12-OPEN-01.TALK", None, "inconsistent translation 'サレハ'"),
                ("zh_oathsworn_drift", "zh-Hans", "END-PAIR-SUP-047", "为了挽回誓言军毁坏的古拉德军誉。[X]", "inconsistent translation '誓言军'"),
                ("ja_oathsworn_drift", "ja", "END-PAIR-SUP-047", "誓約軍が傷つけた軍の名誉を取り戻した。[X]", "inconsistent translation '誓約軍'"),
            ]
            for case_name, loc, seg_id, bad_val, expected_re in negative_cases:
                case_dir = _copy_text_dir(work / case_name)
                cpath = case_dir / f"catalog.{loc}.json"
                cdoc = json.loads(cpath.read_text(encoding="utf-8"))
                if case_name == "ja_saleh_drift":
                    cdoc["strings"][seg_id] = cdoc["strings"][seg_id].replace("サレフ", "サレハ", 1)
                else:
                    cdoc["strings"][seg_id] = bad_val
                cpath.write_text(json.dumps(cdoc, ensure_ascii=False), encoding="utf-8")
                with self.assertRaisesRegex(self.adapter.GradoNarrativeError, expected_re, msg=case_name):
                    self.adapter.validate_grado_bindings(case_dir, repo_root=ROOT)

    def test_narrative_hygiene_polish_and_negative_controls(self):
        """TC-GRADO-TEXT-POLISH-001 (#712): enforce deterministic narrative-hygiene guards
        (zero screenplay speaker prefixes in talk_dialogue_240 bubbles, CH-17/18/18X left-portrait
        activation, and [NL]-normalized anachronistic jargon / Oathsworn terminology bans) plus
        fail-closed negative controls and non-speaker colon positive controls."""
        report = self.adapter.validate_grado_bindings(GRADO_TEXT_DIR, repo_root=ROOT)
        segs_by_id = {seg["segment_id"]: seg for seg in report["bindings"]["segments"]}
        catalogs = report["catalogs"]

        # Positive controls on representative fixed scenes & talk bubbles.
        for seg_id in ("SCN-CH17-OPEN-01-TALK", "SCN-CH18-OPEN-01-TALK", "SCN-CH18X-OPEN-01-TALK"):
            for loc in ("en", "ja", "zh-Hans"):
                self.assertRegex(
                    catalogs[loc][seg_id],
                    r"^\[OpenMidLeft\]\[LoadFace\]\[[^\]]+\]\[OpenMidRight\]\[LoadFace\]\[[^\]]+\]\[OpenMidLeft\]",
                    f"{loc}:{seg_id} must activate left portrait before left speaker's line",
                )
        speaker_prefix_patterns = self.adapter._build_speaker_prefix_patterns(catalogs)
        for seg_id, seg in segs_by_id.items():
            if seg["renderer"] == "talk_dialogue_240":
                for loc, pat in speaker_prefix_patterns.items():
                    self.assertIsNone(
                        pat.search(catalogs[loc][seg_id]),
                        f"{loc}:{seg_id} contains leaked screenplay speaker prefix",
                    )

        # Fail-closed negative controls for every deterministic narrative-hygiene guard.
        with tempfile.TemporaryDirectory(prefix="grado-polish-neg-") as tmp:
            work = Path(tmp)
            negative_cases = [
                (
                    "zh_speaker_leak",
                    "zh-Hans",
                    "SCN-CH13-BATTLE-BALDRIC-OTHER",
                    "[OpenMidLeft][LoadFace][FID_GradoBaldric]巴德里克：绝不投降！[A][X]",
                    "leaked screenplay speaker prefix",
                ),
                (
                    "en_speaker_leak",
                    "en",
                    "SCN-CH13-BATTLE-BALDRIC-OTHER",
                    "[OpenMidLeft][LoadFace][FID_GradoBaldric]Baldric: Never surrender![A][X]",
                    "leaked screenplay speaker prefix",
                ),
                (
                    "en_speaker_leak_no_space",
                    "en",
                    "SCN-CH13-BATTLE-BALDRIC-OTHER",
                    "[OpenMidLeft][LoadFace][FID_GradoBaldric]Baldric:Never surrender![A][X]",
                    "leaked screenplay speaker prefix",
                ),
                (
                    "en_speaker_leak_leading_ws",
                    "en",
                    "SCN-CH13-BATTLE-BALDRIC-OTHER",
                    "[OpenMidLeft][LoadFace][FID_GradoBaldric] Baldric : Never surrender![A][X]",
                    "leaked screenplay speaker prefix",
                ),
                (
                    "en_speaker_leak_nl",
                    "en",
                    "SCN-CH13-BATTLE-BALDRIC-OTHER",
                    "[OpenMidLeft][LoadFace][FID_GradoBaldric]Baldric:[NL]Never surrender![A][X]",
                    "leaked screenplay speaker prefix",
                ),
                (
                    "ja_speaker_leak",
                    "ja",
                    "SCN-CH13-BATTLE-BALDRIC-OTHER",
                    "[OpenMidLeft][LoadFace][FID_GradoBaldric]バルド：降伏などせぬ！[A][X]",
                    "leaked screenplay speaker prefix",
                ),
                (
                    "ja_speaker_leak_ascii_no_space",
                    "ja",
                    "SCN-CH13-BATTLE-BALDRIC-OTHER",
                    "[OpenMidLeft][LoadFace][FID_GradoBaldric]バルド:降伏などせぬ！[A][X]",
                    "leaked screenplay speaker prefix",
                ),
                (
                    "zh_anachronism",
                    "zh-Hans",
                    "SCN-ENDING-CENTRAL-INTRO",
                    "这份读数十分异常。[A][X]",
                    "inconsistent translation '这份读数'",
                ),
                (
                    "zh_anachronism_nl_split",
                    "zh-Hans",
                    "SCN-ENDING-CENTRAL-INTRO",
                    "这份读[NL]数几乎没有变化。[A][X]",
                    "inconsistent translation '这份读数'",
                ),
                (
                    "en_anachronism",
                    "en",
                    "SCN-ENDING-CENTRAL-INTRO",
                    "Early choices shaped this version of Grado.[A][X]",
                    "inconsistent translation 'this version of'",
                ),
                (
                    "en_anachronism_nl_split",
                    "en",
                    "SCN-ENDING-CENTRAL-INTRO",
                    "Early choices shaped this version[NL]of Grado.[A][X]",
                    "inconsistent translation 'this version of'",
                ),
                (
                    "ja_anachronism",
                    "ja",
                    "SCN-ENDING-CENTRAL-INTRO",
                    "この測定値は皆で見守るべきだ。[A][X]",
                    "inconsistent translation '測定値'",
                ),
            ]
            for case_name, loc, seg_id, bad_val, expected_re in negative_cases:
                case_dir = _copy_text_dir(work / case_name)
                cpath = case_dir / f"catalog.{loc}.json"
                cdoc = json.loads(cpath.read_text(encoding="utf-8"))
                cdoc["strings"][seg_id] = bad_val
                cpath.write_text(json.dumps(cdoc, ensure_ascii=False), encoding="utf-8")
                with self.assertRaisesRegex(self.adapter.GradoNarrativeError, expected_re, msg=case_name):
                    self.adapter.validate_grado_bindings(case_dir, repo_root=ROOT)

            # Positive controls proving ordinary non-speaker colons do NOT false-positive.
            ok_pos_dir = _copy_text_dir(work / "hygiene_positive_controls")
            for loc, updates in (
                (
                    "en",
                    {
                        "SCN-CH13-BATTLE-BALDRIC-OTHER": "[OpenMidLeft][LoadFace][FID_GradoBaldric]Remember: hold[NL]the gate![A][X]",
                    },
                ),
                (
                    "zh-Hans",
                    {
                        "SCN-CH13-BATTLE-BALDRIC-OTHER": "[OpenMidLeft][LoadFace][FID_GradoBaldric]记住：守住大门！[A][X]",
                        "SCN-ENDING-CENTRAL-INTRO": "克诺鲁解读数百年前的碑文。[A][X]",
                        "SCN-ENDING-AUTONOMY-INTRO": "克诺鲁阅读数本古书。[A][X]",
                    },
                ),
                (
                    "ja",
                    {
                        "SCN-CH13-BATTLE-BALDRIC-OTHER": "[OpenMidLeft][LoadFace][FID_GradoBaldric]注意：門を守れ！[A][X]",
                    },
                ),
            ):
                p_path = ok_pos_dir / f"catalog.{loc}.json"
                p_doc = json.loads(p_path.read_text(encoding="utf-8"))
                p_doc["strings"].update(updates)
                p_path.write_text(json.dumps(p_doc, ensure_ascii=False), encoding="utf-8")
            self.adapter.validate_grado_bindings(ok_pos_dir, repo_root=ROOT)

    def test_generic_enemy_slots_do_not_leak_vanilla_binks_or_pablo_descriptions(self):
        chars = json.loads((ROOT / "examples/restoration-of-grado/data/characters.json").read_text(encoding="utf-8"))["characters"]
        rel_map = json.loads((GRADO_TEXT_DIR / "release_mapping.json").read_text(encoding="utf-8"))["rows"]
        key_to_tid = {r["source"]["translation_key"]: int(r["target_id"], 16) for r in rel_map}
        by_cid = {c.get("characterId", i): c for i, c in enumerate(chars, start=1)}
        for cid in (0x66, 0x67, 0xFC, *range(0x80, 0xAE)):
            if cid in by_cid:
                self.assertNotIn(by_cid[cid].get("descTextId"), (0x02AB, 0x02AD, 0x02AE, 0x02AF, 0x02B0), msg=f"cid=0x{cid:02X}")
        for cid in (0x91, 0x93, 0x9B):
            self.assertEqual(by_cid[cid]["nameTextId"], key_to_tid["UI-NAME-ENEMY-MERCENARY"])
            self.assertEqual(by_cid[cid]["descTextId"], key_to_tid["UI-DESC-ENEMY-MERCENARY"])
        for cid in (0x86, 0x88, 0x96, 0x99, 0x9D):
            self.assertEqual(by_cid[cid]["nameTextId"], 0x02DE)
            self.assertEqual(by_cid[cid]["descTextId"], key_to_tid["UI-DESC-ENEMY-BRIGAND"])

    def test_npc_protect_reward_dialogues_all_chapters_and_trilingual_parity(self):
        """TC-GRADO-NPC-REWARD-TALK-001 (#643): every NPC protection reward has trilingual
        NPC thank-you and gift-handover dialogue using existing talk-font glyphs."""
        info = self.adapter.validate_grado_bindings(GRADO_TEXT_DIR, repo_root=ROOT)
        segs_by_id = {seg["segment_id"]: seg for seg in info["bindings"]["segments"]}
        catalogs = info["catalogs"]

        ja_talk_chars = set(
            (ROOT / "examples/restoration-of-grado/fonts/corpora/ja.talk.txt").read_text(encoding="utf-8")
        )
        zh_talk_chars = set(
            (ROOT / "examples/restoration-of-grado/fonts/corpora/zh-Hans.talk.txt").read_text(encoding="utf-8")
        )

        expected_rewards = {
            "SCN-CH00-END-01.CORTEGE_INTACT": {
                "chapter": "CH-00",
                "speakers": ["NPC-HERALD", "CHAR-AMELIA"],
                "gift": {"en": "Elixir", "ja": "とっこうやく", "zh-Hans": "特效药"},
            },
            "SCN-CH00-END-01.CORTEGE_PARTIAL": {
                "chapter": "CH-00",
                "speakers": ["NPC-HERALD", "CHAR-AMELIA"],
                "gift": {"en": "Vulnerary", "ja": "きずぐすり", "zh-Hans": "伤药"},
            },
            "SCN-CH04-END-01.REWARD_HIGH": {
                "chapter": "CH-04",
                "speakers": ["NPC-CH04-CIVILIAN", "CHAR-AMELIA"],
                "gift": {"en": "Elixir", "ja": "とっこうやく", "zh-Hans": "特效药"},
            },
            "SCN-CH04-END-01.REWARD_MID": {
                "chapter": "CH-04",
                "speakers": ["NPC-CH04-CIVILIAN", "CHAR-AMELIA"],
                "gift": {"en": "Vulnerary", "ja": "きずぐすり", "zh-Hans": "伤药"},
            },
        }

        for seg_id, spec in expected_rewards.items():
            self.assertIn(seg_id, segs_by_id)
            seg = segs_by_id[seg_id]
            self.assertEqual(seg["chapter"], spec["chapter"])
            self.assertEqual(seg["renderer"], "talk_dialogue_240")
            self.assertEqual(seg["speakers"], spec["speakers"])
            for loc, gift_term in spec["gift"].items():
                payload = catalogs[loc][seg_id]
                self.assertIn(gift_term, payload, f"{loc}:{seg_id} must name gift {gift_term!r}")
                visible = re.sub(r"\[[^\]]+\]", "", payload)
                if loc == "en":
                    self.assertTrue(all(ord(ch) < 128 for ch in visible), f"{loc}:{seg_id} non-ASCII")
                elif loc == "ja":
                    missing = sorted({ch for ch in visible if ord(ch) >= 128 and ch not in ja_talk_chars})
                    self.assertEqual(missing, [], f"{loc}:{seg_id} introduced missing JA talk glyphs: {missing}")
                else:
                    missing = sorted({ch for ch in visible if ord(ch) >= 128 and ch not in zh_talk_chars})
                    self.assertEqual(missing, [], f"{loc}:{seg_id} introduced missing ZH talk glyphs: {missing}")

        # Negative control: removing the NPC portrait from a reward dialogue fails validation closed.
        with tempfile.TemporaryDirectory(prefix="grado-npc-reward-neg-") as tmp:
            bad_dir = _copy_text_dir(Path(tmp) / "no_npc_face")
            en_path = bad_dir / "catalog.en.json"
            en_doc = json.loads(en_path.read_text(encoding="utf-8"))
            en_doc["strings"]["SCN-CH00-END-01.CORTEGE_INTACT"] = (
                "[OpenMidLeft][LoadFace][FID_Amelia]Got an Elixir.[A][X]"
            )
            en_path.write_text(json.dumps(en_doc, ensure_ascii=False), encoding="utf-8")
            with self.assertRaisesRegex(self.adapter.GradoNarrativeError, "portrait sequence"):
                self.adapter.validate_grado_bindings(bad_dir, repo_root=ROOT)

    def test_reward_popups_house_chest_scenes_and_terminal_a_wait_contract(self):
        """Regression #657 / TC-GRADO-REWARD-UX-001:
        - All 6 ui_notice segments bind to box_dialogue_192 and end with [A][X] in en/ja/zh-Hans.
        - All 6 Ch.6/Ch.8 choice_confirm prompts end with [A][X] in en/ja/zh-Hans.
        - SCN-CH01-VISIT-HOUSE (Javelin house) and SCN-CH02-CHEST (vault chest) exist and validate.
        - Negative controls: omitting [A] before [X] on ui_notice, choice_confirm, box_dialogue_192,
          or talk_dialogue_240 fails adapter.py validate closed; reverting event_popup_notice to
          system_default_240 fails closed.
        - All 22 Grado chapter scripts route all 38 non-initial gold rewards through GIVEITEMTOMAIN
          with zero EventScr calling a gold-adding ASMC directly, and every House/Village/Chest
          GIVEITEMTO displays a preceding TEXTSHOW."""
        import re

        info = self.adapter.validate_grado_bindings(GRADO_TEXT_DIR, repo_root=ROOT)
        segs_by_id = {s["segment_id"]: s for s in info["bindings"]["segments"]}
        catalogs = info["catalogs"]

        notice_ids = (
            "UI-NOTICE-SCN-CH01-TALK-REVA",
            "UI-NOTICE-SCN-CH02-TALK-ODO",
            "UI-NOTICE-SCN-CH02-TALK-PERRIN",
            "UI-NOTICE-SCN-CH02-END-KNOLL",
            "UI-NOTICE-SCN-CH04-TALK-REIN",
            "UI-NOTICE-CH05X-UNLOCKED",
        )
        for sid in notice_ids:
            self.assertEqual(segs_by_id[sid]["renderer"], "box_dialogue_192", sid)
            for loc in ("en", "ja", "zh-Hans"):
                self.assertTrue(catalogs[loc][sid].endswith("[A][X]"), f"{loc}:{sid}")

        confirm_ids = (
            "CHOICE-CH06-RENAIS-FULL-CONFIRM",
            "CHOICE-CH06-RENAIS-LIMITED-CONFIRM",
            "CHOICE-CH06-RENAIS-DECLINE-CONFIRM",
            "CHOICE-CH08-SALTROAD-SUPPRESS-CONFIRM",
            "CHOICE-CH08-SALTROAD-CONCEDE-CONFIRM",
            "CHOICE-CH08-SALTROAD-AUTONOMY-CONFIRM",
        )
        for sid in confirm_ids:
            self.assertEqual(segs_by_id[sid]["renderer"], "box_dialogue_192", sid)
            for loc in ("en", "ja", "zh-Hans"):
                self.assertTrue(catalogs[loc][sid].endswith("[A][X]"), f"{loc}:{sid}")

        self.assertEqual(segs_by_id["SCN-CH01-VISIT-HOUSE"]["renderer"], "talk_dialogue_240")
        self.assertEqual(segs_by_id["SCN-CH01-VISIT-HOUSE"]["speakers"], ["NPC-HERALD", "NPC-VISITOR"])
        self.assertEqual(segs_by_id["SCN-CH02-CHEST"]["renderer"], "box_dialogue_192")
        for sid in ("SCN-CH01-VISIT-HOUSE", "SCN-CH02-CHEST"):
            for loc in ("en", "ja", "zh-Hans"):
                self.assertTrue(catalogs[loc][sid].endswith("[A][X]"), f"{loc}:{sid}")

        # Negative controls: removing [A] before [X] fails closed across all interactive kinds.
        with tempfile.TemporaryDirectory(prefix="grado-terminal-a-neg-") as tmp:
            root_tmp = Path(tmp)
            for case_name, loc, sid in (
                ("notice_no_a_en", "en", "UI-NOTICE-SCN-CH01-TALK-REVA"),
                ("notice_no_a_ja", "ja", "UI-NOTICE-SCN-CH04-TALK-REIN"),
                ("notice_no_a_zh", "zh-Hans", "UI-NOTICE-CH05X-UNLOCKED"),
                ("confirm_no_a_ch06", "en", "CHOICE-CH06-RENAIS-FULL-CONFIRM"),
                ("confirm_no_a_ch08", "zh-Hans", "CHOICE-CH08-SALTROAD-AUTONOMY-CONFIRM"),
                ("house_no_a_en", "en", "SCN-CH01-VISIT-HOUSE"),
                ("chest_no_a_ja", "ja", "SCN-CH02-CHEST"),
                ("ending_box_no_a_en", "en", "SCN-ENDING-CENTRAL-OPEN"),
            ):
                bad_dir = _copy_text_dir(root_tmp / case_name)
                cat_path = bad_dir / f"catalog.{loc}.json"
                doc = json.loads(cat_path.read_text(encoding="utf-8"))
                self.assertTrue(doc["strings"][sid].endswith("[A][X]"))
                doc["strings"][sid] = doc["strings"][sid][:-6] + "[X]"
                cat_path.write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")
                with self.assertRaisesRegex(
                    self.adapter.GradoNarrativeError,
                    r"must end with \[A\] wait before \[X\]",
                    msg=case_name,
                ):
                    self.adapter.validate_grado_bindings(bad_dir, repo_root=ROOT)

            # Negative control: reverting ui_notice to system_default_240 fails closed.
            bad_surface = _copy_text_dir(root_tmp / "notice_system_renderer")
            b_doc = json.loads((bad_surface / "bindings.json").read_text(encoding="utf-8"))
            for seg in b_doc["segments"]:
                if seg["segment_id"] == "UI-NOTICE-SCN-CH01-TALK-REVA":
                    seg["renderer"] = "system_default_240"
                    break
            (bad_surface / "bindings.json").write_text(json.dumps(b_doc, ensure_ascii=False), encoding="utf-8")
            with self.assertRaisesRegex(
                self.adapter.GradoNarrativeError,
                r"requires kind='ui_notice', renderer='box_dialogue_192'",
            ):
                self.adapter.validate_grado_bindings(bad_surface, repo_root=ROOT)

        # Structural + compiled EventScr behavioral contract across all 22 chapters:
        # 1) Exact 38 GIVEITEMTOMAIN sites in ch*_events.c and every non-desert
        #    House/Village/Chest GIVEITEMTO preceded by TEXTSHOW;
        # 2) Compile and execute all 22 real ch*_events.c files through M10's
        #    native EventScr interpreter, asserting exact gold delta == popup
        #    total == expected gold, exact popup count, replay idempotency
        #    (including post-ResetChapterFlags and Prep-reload controls), and
        #    the transitive double-payment negative control across all 38 sites.
        src_dir = ROOT / "examples/restoration-of-grado/src"
        total_give_gold = 0
        for ch_path in sorted(src_dir.glob("ch*_events.c")):
            txt = ch_path.read_text(encoding="utf-8")
            for m in re.finditer(
                r"(?:static\s+)?CONST_DATA\s+EventScr\s+(EventScr_\w+)\[\]\s*=\s*\{(.*?)\};",
                txt,
                re.S,
            ):
                ev_name, body = m.group(1), m.group(2)
                total_give_gold += len(re.findall(r"GIVEITEMTOMAIN\(", body))
                if "GIVEITEMTO(" in body and "DesertTreasure" not in ev_name:
                    self.assertIn("TEXTSHOW(", body, f"{ch_path.name}:{ev_name} missing TEXTSHOW before GIVEITEMTO")
        self.assertEqual(total_give_gold, 38)

        m10_spec = importlib.util.spec_from_file_location(
            "grado_m10_verify_slice",
            ROOT / "examples/restoration-of-grado/m10/verify_m10_slice.py",
        )
        assert m10_spec is not None and m10_spec.loader is not None
        m10_mod = importlib.util.module_from_spec(m10_spec)
        m10_spec.loader.exec_module(m10_mod)
        m10_res = m10_mod.check_m10_native(ROOT)
        self.assertEqual(m10_res.get("compiled_gold_reward_paths_verified"), total_give_gold)
        self.assertIs(m10_res.get("transitive_double_pay_neg_control_passed"), True)
        self.assertEqual(m10_res.get("midmap_enemy_focus_events_verified"), 6)

    def test_hostile_grado_portrait_and_midmap_enemy_camera_focus_contract(self):
        """Regression #663 / TC-GRADO-PORTRAIT-FOCUS-001:
        Hostile/remnant Grado speakers must use red Grado soldier FID_Soldier2 (0x6B)
        instead of blue allied FID_Soldier1 (0x6A), and reverting to blue portraits
        must fail validate_grado_bindings closed."""
        text_dir = ROOT / "examples/restoration-of-grado/text"
        bindings = json.loads((text_dir / "bindings.json").read_text(encoding="utf-8"))
        residue_spk = bindings["speakers"]["NPC-CH01-RESIDUE"]
        self.assertEqual(residue_spk["fid_token"], "FID_Soldier2")
        self.assertEqual(residue_spk["portrait_id"], 107)

        for lang in ("en", "ja", "zh-Hans"):
            cat = json.loads((text_dir / f"catalog.{lang}.json").read_text(encoding="utf-8"))["strings"]
            self.assertIn("[LoadFace][FID_Soldier2]", cat["SCN-CH01-OMEN-WISPER"], lang)
            self.assertNotIn("[LoadFace][FID_Soldier1]", cat["SCN-CH01-OMEN-WISPER"], lang)

        # Verify actual GBA RGB555 armor palette colors (index 7..9): Soldier_2 is red (R>B), Soldier_1 is blue (B>R).
        import struct as _struct

        def _armor_rgb_sum(pal_name: str) -> tuple[int, int]:
            raw = (ROOT / "graphics/portrait" / pal_name).read_bytes()
            cols = _struct.unpack(f"<{len(raw) // 2}H", raw)
            r_sum = sum((cols[i] & 31) for i in (7, 8, 9))
            b_sum = sum(((cols[i] >> 10) & 31) for i in (7, 8, 9))
            return r_sum, b_sum

        s1_r, s1_b = _armor_rgb_sum("portrait_Soldier_1_palette.agbpal")
        s2_r, s2_b = _armor_rgb_sum("portrait_Soldier_2_palette.agbpal")
        self.assertGreater(s1_b, s1_r, "FID_Soldier1 (0x6A) is expected to be blue Renais/Frelia armor")
        self.assertGreater(s2_r, s2_b, "FID_Soldier2 (0x6B) must be red Grado Imperial armor")

        # Negative controls: reverting NPC-CH01-RESIDUE to blue FID_Soldier1 or FID_FreliaKnight fails closed.
        with tempfile.TemporaryDirectory() as td_s:
            for bad_fid, bad_pid in (("FID_Soldier1", 106), ("FID_FreliaKnight", 105)):
                bad_dir = Path(td_s) / bad_fid
                shutil.copytree(text_dir, bad_dir)
                b_doc = json.loads((bad_dir / "bindings.json").read_text(encoding="utf-8"))
                b_doc["speakers"]["NPC-CH01-RESIDUE"]["fid_token"] = bad_fid
                b_doc["speakers"]["NPC-CH01-RESIDUE"]["portrait_id"] = bad_pid
                (bad_dir / "bindings.json").write_text(
                    json.dumps(b_doc, ensure_ascii=False, indent=2), encoding="utf-8"
                )
                for lang in ("en", "ja", "zh-Hans"):
                    cp = bad_dir / f"catalog.{lang}.json"
                    cdoc = json.loads(cp.read_text(encoding="utf-8"))
                    cdoc["strings"]["SCN-CH01-OMEN-WISPER"] = cdoc["strings"]["SCN-CH01-OMEN-WISPER"].replace(
                        "[FID_Soldier2]", f"[{bad_fid}]"
                    )
                    cp.write_text(json.dumps(cdoc, ensure_ascii=False, indent=2), encoding="utf-8")
                with self.assertRaisesRegex(
                    self.adapter.GradoNarrativeError,
                    r"must not use blue allied portrait",
                    msg=bad_fid,
                ):
                    self.adapter.validate_grado_bindings(bad_dir, repo_root=ROOT)

    def test_map_talk_bubble_width_limit_enforced_across_all_locales(self):
        """Regression #665 / TC-TALK-BUBBLE-BOUNDS-001:
        Every talk_dialogue_240 segment in en/ja/zh-Hans must fit strictly within
        <= 208px (28 tiles including [A]'s +12px in src/scene.c::GetStrTalkLenUtf8)
        so PutTalkBubble never clips off-screen or wraps WIN0H left > right."""
        text_dir = ROOT / "examples/restoration-of-grado/text"
        self.adapter.validate_grado_bindings(text_dir, repo_root=ROOT)

        # Positive controls:
        # 1) U+3000 full-width spacing (16px synthesized by LocalizedFont_Lookup) is accepted
        #    on short Japanese and Chinese map dialogues (r5066489423).
        # 2) Unchanged-width speaker switch across [NormalPrint], [FastPrint], and
        #    [CloseSpeechFast] keeps both fitting speakers valid without combining lines (r5066757402).
        with tempfile.TemporaryDirectory() as td_s:
            ok_dir = Path(td_s) / "u3000_ok"
            shutil.copytree(text_dir, ok_dir)
            for loc, sample in (
                ("ja", "[OpenMidRight][LoadFace][FID_VillagerOldMan]\u3000待ってくれ。[A][OpenMidLeft][LoadFace][FID_Active]はい。[A][X]"),
                ("zh-Hans", "[OpenMidRight][LoadFace][FID_VillagerOldMan]\u3000请留步。[A][OpenMidLeft][LoadFace][FID_Active]多谢。[A][X]"),
            ):
                cp = ok_dir / f"catalog.{loc}.json"
                doc = json.loads(cp.read_text(encoding="utf-8"))
                doc["strings"]["SCN-CH01-VISIT-HOUSE"] = sample
                cp.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
            self.adapter.validate_grado_bindings(ok_dir, repo_root=ROOT)

            # In textdefs.txt, [FastPrint] maps to 0x1D (CHFE_L_FastPrint2, no bubble resize),
            # while the three src/scene.c width-recalculation controls (0x12..0x14) are
            # [NormalPrint] (0x12), 0x13 (CHFE_L_FastPrint), and [CloseSpeechFast] (0x14).
            # Register [FastPrint0x13] = 19 in temp textdefs.txt copies to exercise 0x13 end-to-end.
            def _enable_0x13(td_copy: Path) -> None:
                td_defs = td_copy / "textdefs.txt"
                td_defs.write_text(
                    td_defs.read_text(encoding="utf-8") + "\n[FastPrint0x13] = 19\n",
                    encoding="utf-8",
                )

            # Positive control (r5066896443): NumberToStringAscii caps output at 6 digits + optional '-',
            # so 17 'M's (136px) + [G] + [A] (12px) fits cleanly within 208px (28 tiles).
            ok_gold_bound = Path(td_s) / "ok_gold_6digit_bound"
            shutil.copytree(text_dir, ok_gold_bound)
            sample_gold_bound = "[OpenMidLeft][LoadFace][FID_Active]MMMMMMMMMMMMMMMMM[G][A][X]"
            for loc in ("en", "ja", "zh-Hans"):
                cp = ok_gold_bound / f"catalog.{loc}.json"
                doc = json.loads(cp.read_text(encoding="utf-8"))
                doc["strings"]["SCN-CH01-VISIT-HOUSE"] = sample_gold_bound
                cp.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
            self.adapter.validate_grado_bindings(ok_gold_bound, repo_root=ROOT)

            # Positive control (r5066961325): fitting [Yes] choice on an already-open bubble passes.
            ok_yes_choice = Path(td_s) / "ok_yes_choice"
            shutil.copytree(text_dir, ok_yes_choice)
            sample_yes = "[OpenMidLeft][LoadFace][FID_Active]Ready?[NL][Yes][X]"
            for loc in ("en", "ja", "zh-Hans"):
                cp = ok_yes_choice / f"catalog.{loc}.json"
                doc = json.loads(cp.read_text(encoding="utf-8"))
                doc["strings"]["SCN-CH01-VISIT-HOUSE"] = sample_yes
                cp.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
            self.adapter.validate_grado_bindings(ok_yes_choice, repo_root=ROOT)

            for ctrl_slug, ctrl_tok in (
                ("normal_print", "[NormalPrint]"),
                ("fast_print_0x13", "[FastPrint0x13]"),
                ("close_speech_fast", "[CloseSpeechFast]"),
            ):
                ok_sw = Path(td_s) / f"ok_switch_{ctrl_slug}"
                shutil.copytree(text_dir, ok_sw)
                _enable_0x13(ok_sw)
                # Both speakers have identical 128px lines (18 tiles), separated by ctrl + speaker switch.
                sample = (
                    f"[OpenMidRight][LoadFace][FID_VillagerOldMan]MMMMMMMMMMMMMM[A]{ctrl_tok}"
                    "[OpenMidLeft][LoadFace][FID_Active]MMMMMMMMMMMMMM[A][X]"
                )
                for loc in ("en", "ja", "zh-Hans"):
                    cp = ok_sw / f"catalog.{loc}.json"
                    doc = json.loads(cp.read_text(encoding="utf-8"))
                    doc["strings"]["SCN-CH01-VISIT-HOUSE"] = sample
                    cp.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
                self.adapter.validate_grado_bindings(ok_sw, repo_root=ROOT)

                # Correlated positive control: max [Tact] is <= 14 tiles (80px), so a 24-tile
                # follow-up line (20 * 'M' = 160px + 12px) can never match any attainable name width.
                ok_tact = Path(td_s) / f"ok_tact_resize_{ctrl_slug}"
                shutil.copytree(text_dir, ok_tact)
                _enable_0x13(ok_tact)
                sample_tact = (
                    f"[OpenMidLeft][LoadFace][FID_Active][Tact][A]{ctrl_tok}"
                    "MMMMMMMMMMMMMMMMMMMM[A][X]"
                )
                for loc in ("en", "ja", "zh-Hans"):
                    cp = ok_tact / f"catalog.{loc}.json"
                    doc = json.loads(cp.read_text(encoding="utf-8"))
                    doc["strings"]["SCN-CH01-VISIT-HOUSE"] = sample_tact
                    cp.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
                self.adapter.validate_grado_bindings(ok_tact, repo_root=ROOT)

                # Positive control (r5066896471): GetStrTalkLenUtf8 measures [G] recursively with a
                # 24px floor (so [G][A] is >= 36px / 7 tiles even for 1-digit numbers), while M[A]
                # measures 24px (5 tiles), so all three 0x12..0x14 controls resize and clear cleanly.
                ok_gold_min = Path(td_s) / f"ok_gold_min24_{ctrl_slug}"
                shutil.copytree(text_dir, ok_gold_min)
                _enable_0x13(ok_gold_min)
                sample_gold_min = (
                    f"[OpenMidLeft][LoadFace][FID_Active][G][A]{ctrl_tok}M[A][X]"
                )
                for loc in ("en", "ja", "zh-Hans"):
                    cp = ok_gold_min / f"catalog.{loc}.json"
                    doc = json.loads(cp.read_text(encoding="utf-8"))
                    doc["strings"]["SCN-CH01-VISIT-HOUSE"] = sample_gold_min
                    cp.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
                self.adapter.validate_grado_bindings(ok_gold_min, repo_root=ROOT)

        # Negative controls:
        # 1) Plain oversized lines (>= 29 tiles / > 208px) in en, ja, zh-Hans fail closed.
        # 2) Same-speaker [OpenMidRight] reselection splitting an oversized line must NOT
        #    reset line width (r5066436429).
        # 3) Supported choice controls ([Yes], [No], [BuySell], [ShopContinue]) each add
        #    +128px in GetStrTalkLenUtf8 and must reject lines whose text + 128px > 208px (r5066436408).
        # 4) Speaker switch followed immediately by leading [G] substitution must count [G]
        #    toward the new speaker's line rather than flushing it away (r5066489404).
        # 5) Shorter attainable [Tact] names and non-maximum [G] numbers that match the
        #    follow-up bubble width across 0x12..0x14 ([NormalPrint]/[FastPrint0x13]/[CloseSpeechFast])
        #    retain the bubble and overflow its inner width (r5066805421), and [FastPrint] (0x1D)
        #    does not resize/reopen the bubble.
        oversized_samples = {
            "en_plain": ("en", "[OpenMidRight][LoadFace][FID_VillagerOldMan]This single map speech bubble line is deliberately far too long for twenty-eight tiles![A][X]"),
            "ja_plain": ("ja", "[OpenMidRight][LoadFace][FID_VillagerOldMan]これは二十八タイルを超える長すぎる会話テスト行なのですよ本当に！[A][X]"),
            "zh_plain": ("zh-Hans", "[OpenMidRight][LoadFace][FID_VillagerOldMan]你们真的是来击退山贼、保护村子的吗？[A][X]"),
            "same_speaker_split": ("en", "[OpenMidRight][LoadFace][FID_VillagerOldMan]First half of an overly long line[OpenMidRight] and second half without newline![A][X]"),
            "choice_yes": ("en", "[OpenMidRight][LoadFace][FID_VillagerOldMan]Accept this Javelin?[Yes][X]"),
            "choice_no": ("en", "[OpenMidRight][LoadFace][FID_VillagerOldMan]Accept this Javelin?[No][X]"),
            "choice_buysell": ("en", "[OpenMidRight][LoadFace][FID_VillagerOldMan]Visit the market?[BuySell][NL]Done.[A][X]"),
            "choice_shopcont": ("en", "[OpenMidRight][LoadFace][FID_VillagerOldMan]Need more supplies?[ShopContinue][NL]Done.[A][X]"),
            "speaker_switch_leading_g": ("en", "[OpenMidRight][LoadFace][FID_VillagerOldMan]Hi.[A][OpenMidLeft][LoadFace][FID_Active][G] gold for twenty-eight tiles of supplies here![A][X]"),
            "speaker_switch_before_yes": ("en", "[OpenMidRight][LoadFace][FID_VillagerOldMan]MMMMMMMMMMMMMMMMMMMMMMMM[A][OpenMidLeft][LoadFace][FID_Active][Yes][X]"),
            "tact_10byte_bound": ("en", "[OpenMidRight][LoadFace][FID_VillagerOldMan]MMMMMMMMMMMMMMMM[Tact][A][X]"),
            "fast_print_0x1d_no_resize": ("en", "[OpenMidLeft][LoadFace][FID_Active][Tact][A][FastPrint]MMMMMMMMMMMMMMMMMMMM[A][X]"),
            "recalc_normal_print": ("en", "[OpenMidRight][LoadFace][FID_VillagerOldMan]Hi.[A][OpenMidLeft][LoadFace][FID_Active][G][NormalPrint]MMMMMMMMMMMMMMMMMMMMMMMMMMMMMMM[A][X]"),
            "recalc_fast_print_0x13": ("en", "[OpenMidRight][LoadFace][FID_VillagerOldMan]Hi.[A][OpenMidLeft][LoadFace][FID_Active][G][FastPrint0x13]MMMMMMMMMMMMMMMMMMMMMMMMMMMMMMM[A][X]"),
            "recalc_close_speech_fast": ("en", "[OpenMidRight][LoadFace][FID_VillagerOldMan]Hi.[A][OpenMidLeft][LoadFace][FID_Active][G][CloseSpeechFast]MMMMMMMMMMMMMMMMMMMMMMMMMMMMMMM[A][X]"),
            "retained_cursor_tact_normal_print": ("en", "[OpenMidLeft][LoadFace][FID_Active][Tact][Tact][A][NormalPrint][Tact][Tact][A][X]"),
            "retained_cursor_tact_fast_print_0x13": ("en", "[OpenMidLeft][LoadFace][FID_Active][Tact][Tact][A][FastPrint0x13][Tact][Tact][A][X]"),
            "retained_cursor_tact_close_speech_fast": ("en", "[OpenMidLeft][LoadFace][FID_Active][Tact][Tact][A][CloseSpeechFast][Tact][Tact][A][X]"),
            "shorter_tact_match_normal_print": ("en", "[OpenMidLeft][LoadFace][FID_Active][Tact][A][NormalPrint]MMMMMMM[A][X]"),
            "shorter_tact_match_fast_print_0x13": ("en", "[OpenMidLeft][LoadFace][FID_Active][Tact][A][FastPrint0x13]MMMMMMM[A][X]"),
            "shorter_tact_match_close_speech_fast": ("en", "[OpenMidLeft][LoadFace][FID_Active][Tact][A][CloseSpeechFast]MMMMMMM[A][X]"),
            "nonmax_gold_match_normal_print": ("en", "[OpenMidLeft][LoadFace][FID_Active][G][A][NormalPrint]MMMM[A][X]"),
            "nonmax_gold_match_fast_print_0x13": ("en", "[OpenMidLeft][LoadFace][FID_Active][G][A][FastPrint0x13]MMMM[A][X]"),
            "nonmax_gold_match_close_speech_fast": ("en", "[OpenMidLeft][LoadFace][FID_Active][G][A][CloseSpeechFast]MMMM[A][X]"),
            "clearface_width_mismatch_normal_print": ("en", "[OpenMidLeft][LoadFace][FID_Active]MMMMMMM[A][NormalPrint][ClearFace][LoadFace][FID_Active][NormalPrint]MMMMMMM[A][X]"),
            "clearface_width_mismatch_fast_print_0x13": ("en", "[OpenMidLeft][LoadFace][FID_Active]MMMMMMM[A][FastPrint0x13][ClearFace][LoadFace][FID_Active][FastPrint0x13]MMMMMMM[A][X]"),
            "clearface_width_mismatch_close_speech_fast": ("en", "[OpenMidLeft][LoadFace][FID_Active]MMMMMMM[A][CloseSpeechFast][ClearFace][LoadFace][FID_Active][CloseSpeechFast]MMMMMMM[A][X]"),
            "choice_retains_narrow_tact_normal_print": ("en", "[OpenMidLeft][LoadFace][FID_Active][Tact][A][NormalPrint][Yes][X]"),
            "choice_retains_narrow_tact_fast_print_0x13": ("en", "[OpenMidLeft][LoadFace][FID_Active][Tact][A][FastPrint0x13][Yes][X]"),
            "choice_retains_narrow_tact_close_speech_fast": ("en", "[OpenMidLeft][LoadFace][FID_Active][Tact][A][CloseSpeechFast][Yes][X]"),
            "choice_retains_open_narrow_gold_normal_print": ("en", "[OpenMidLeft][LoadFace][FID_Active][G][A][NormalPrint][Yes][X]"),
            "choice_retains_open_narrow_gold_fast_print_0x13": ("en", "[OpenMidLeft][LoadFace][FID_Active][G][A][FastPrint0x13][Yes][X]"),
            "choice_retains_open_narrow_gold_close_speech_fast": ("en", "[OpenMidLeft][LoadFace][FID_Active][G][A][CloseSpeechFast][Yes][X]"),
            "choice_after_nl2_nl_keeps_cursor": ("en", "[OpenMidLeft][LoadFace][FID_Active]Hi.[NL2][Yes][NL]MMMMMMMMMMMMM[A][X]"),
            "en_tab_14x_renders_210px": ("en", "[OpenMidLeft][LoadFace][FID_Active]A" + "[TAB]" * 14 + "[A][X]"),
            "en_tab_23m_overflows_208px": ("en", "[OpenMidLeft][LoadFace][FID_Active]MMMMMMMMMMMMMMMMMMMMMMM[TAB][A][X]"),
            "choice_after_recalc_exceeds_layout_limit": (
                "en",
                "[OpenMidLeft][LoadFace][FID_Active]MMMMMMMMMMMMMMMMMMMMMM[NL]MMMMMMMMMMMMMM[A][NormalPrint][Yes][X]",
            ),
        }
        with tempfile.TemporaryDirectory() as td_s:
            for case_name, (bad_loc, bad_text) in oversized_samples.items():
                bad_dir = Path(td_s) / case_name
                shutil.copytree(text_dir, bad_dir)
                _enable_0x13(bad_dir)
                cp = bad_dir / f"catalog.{bad_loc}.json"
                doc = json.loads(cp.read_text(encoding="utf-8"))
                doc["strings"]["SCN-CH01-VISIT-HOUSE"] = bad_text
                cp.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
                expected_re = (
                    r"choice labels exceeds 40px open bubble inner width"
                    if case_name.startswith("choice_retains_open_narrow_gold_")
                    else (
                        r"choice labels exceeds 128px open bubble inner width"
                        if case_name == "choice_after_recalc_exceeds_layout_limit"
                        else r"map talk-bubble width .*exceeds.*208px"
                    )
                )
                with self.assertRaisesRegex(
                    self.adapter.GradoNarrativeError,
                    expected_re,
                    msg=case_name,
                ):
                    self.adapter.validate_grado_bindings(bad_dir, repo_root=ROOT)

            # Negative control (Review 6522316286): narrator/speakerless talk_dialogue_240
            # (speakers=["NARRATION"], declared_pids=empty) still enforces rendered-width bounds.
            sp_dir = Path(td_s) / "speakerless_en_tab_overflow"
            shutil.copytree(text_dir, sp_dir)
            bp = sp_dir / "bindings.json"
            bdoc = json.loads(bp.read_text(encoding="utf-8"))
            for seg in bdoc["segments"]:
                if seg["segment_id"] == "SCN-CH01-VISIT-HOUSE":
                    seg["speakers"] = ["NARRATION"]
                    break
            bp.write_text(json.dumps(bdoc, ensure_ascii=False, indent=2), encoding="utf-8")
            for loc in ("en", "ja", "zh-Hans"):
                cp = sp_dir / f"catalog.{loc}.json"
                doc = json.loads(cp.read_text(encoding="utf-8"))
                doc["strings"]["SCN-CH01-VISIT-HOUSE"] = (
                    "A" + "[TAB]" * 14 + "[A][X]" if loc == "en" else "はい。[A][X]"
                )
                cp.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
            with self.assertRaisesRegex(
                self.adapter.GradoNarrativeError,
                r"map talk-bubble width .*exceeds.*208px",
                msg="speakerless_en_tab_overflow",
            ):
                self.adapter.validate_grado_bindings(sp_dir, repo_root=ROOT)


_DEFAULT_PRIMARY_ROM = ROOT / "build/projects/restoration-of-grado/primary/release/aapcs/fireemblem8.gba"
_DEFAULT_PRIMARY_ELF = ROOT / "build/projects/restoration-of-grado/primary/release/aapcs/fireemblem8.elf"

_LIVE_GOAL_LIBMGBA_PROBE_C = r"""
#include <mgba/core/core.h>
#include <mgba/core/interface.h>
#include <mgba/core/log.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>

#define KEY_A     (1u << 0)
#define KEY_START (1u << 3)
#define KEY_DOWN  (1u << 7)

static uint32_t gFB[240 * 160];
static void null_log(struct mLogger *l, int c, enum mLogLevel lv, const char *f, va_list a) {
    (void)l; (void)c; (void)lv; (void)f; (void)a;
}
static struct mLogger gNullLogger = { .log = null_log };

static uint8_t rd8(struct mCore *core, uint32_t a) { return (uint8_t)core->busRead8(core, a); }
static uint16_t rd16(struct mCore *core, uint32_t a) { return (uint16_t)core->busRead16(core, a); }
static uint32_t rd32(struct mCore *core, uint32_t a) { return core->busRead32(core, a); }

static uint32_t find_proc(struct mCore *core, uint32_t proc_array, uint32_t scr) {
    for (uint32_t i = 0; i < 64; i++) {
        uint32_t p = proc_array + i * 0x6Cu;
        if (rd32(core, p) == scr)
            return p;
    }
    return 0;
}

static void step_frames(struct mCore *core, uint32_t keys, int n) {
    core->setKeys(core, keys);
    for (int i = 0; i < n; i++)
        core->runFrame(core);
    core->setKeys(core, 0);
}

static void tap(struct mCore *core, uint32_t keys, int hold, int wait) {
    step_frames(core, keys, hold);
    step_frames(core, 0, wait);
}

int main(int argc, char **argv) {
    if (argc < 9)
        return 2;
    const char *rom_path = argv[1];
    uint32_t proc_array = (uint32_t)strtoul(argv[2], NULL, 0);
    uint32_t gPlaySt = (uint32_t)strtoul(argv[3], NULL, 0);
    uint32_t goal_scr = (uint32_t)strtoul(argv[4], NULL, 0);
    uint32_t player_phase_scr = (uint32_t)strtoul(argv[5], NULL, 0);
    uint32_t gBG0TilemapBuffer = (uint32_t)strtoul(argv[6], NULL, 0);
    uint32_t gDefaultFont = (uint32_t)strtoul(argv[7], NULL, 0);
    const char *fb_out = argv[8];
    int locale_downs = (argc >= 10) ? atoi(argv[9]) : 0;
    const char *vram_out = (argc >= 11) ? argv[10] : "";

    mLogSetDefaultLogger(&gNullLogger);
    struct mCore *core = mCoreFind(rom_path);
    if (!core)
        return 3;
    core->init(core);
    mCoreInitConfig(core, NULL);
    core->setVideoBuffer(core, gFB, 240);
    if (!mCoreLoadFile(core, rom_path))
        return 4;
    core->reset(core);

    /* Proven CH-00 New Game boot sequence (blank SRAM; locale_downs=0 EN, 1 JA, 2 ZH-Hans):
     * locale select -> skip intro/title -> New Game -> Normal -> World Map OP -> CH-00 opening. */
    static const struct { int start; int end; uint32_t key; } script[] = {
        {   90,   95, KEY_A },
        {  155,  160, KEY_START },
        {  220,  225, KEY_A },
        {  285,  290, KEY_START },
        {  700,  706, KEY_A },
        {  950,  956, KEY_START },
        { 1080, 1086, KEY_A },
        { 1200, 1206, KEY_A },
        { 1300, 1306, KEY_DOWN },
        { 1340, 1346, KEY_A },
        { 1450, 1456, KEY_A },
        { 1850, 1856, KEY_START },
        { 1990, 1996, KEY_START },
    };
    int script_len = (int)(sizeof(script) / sizeof(script[0]));

    for (int f = 0; f < 2350; f++) {
        uint32_t k = 0;
        if (locale_downs >= 1 && f >= 650 && f <= 656)
            k |= KEY_DOWN;
        if (locale_downs >= 2 && f >= 675 && f <= 681)
            k |= KEY_DOWN;
        for (int s = 0; s < script_len; s++) {
            if (f >= script[s].start && f <= script[s].end) {
                k |= script[s].key;
            }
        }
        core->setKeys(core, k);
        core->runFrame(core);
    }
    core->setKeys(core, 0);

    uint32_t goal_proc = 0;
    int settled_frame = -1;
    for (int step = 0; step < 60; step++) {
        uint8_t ch = rd8(core, gPlaySt + 0x0Eu);
        uint16_t turn = rd16(core, gPlaySt + 0x10u);
        uint32_t pp = find_proc(core, proc_array, player_phase_scr);
        uint32_t gp = find_proc(core, proc_array, goal_scr);
        if (ch == 0 && turn >= 1 && pp != 0 && gp != 0) {
            /* Let GoalDisplay finish sliding onto the map screen. */
            step_frames(core, 0, 90);
            gp = find_proc(core, proc_array, goal_scr);
            if (gp != 0 && rd8(core, gp + 0x55u) == 0 && (int8_t)rd8(core, gp + 0x57u) >= 0) {
                goal_proc = gp;
                settled_frame = 2350 + step * 70 + 90;
                break;
            }
        }
        tap(core, KEY_A, 4, 66);
    }

    if (goal_proc == 0) {
        fprintf(stderr, "GoalDisplay proc did not settle on CH-00 Turn 1 Player Phase\n");
        core->deinit(core);
        return 5;
    }

    uint8_t ch = rd8(core, gPlaySt + 0x0Eu);
    uint16_t turn = rd16(core, gPlaySt + 0x10u);
    /* ARM AAPCS offsets in struct PlayerInterfaceProc (PROC_HEADER ends at 0x29; u16-aligned texts[0] starts at 0x2A). */
    uint16_t chr_pos = rd16(core, goal_proc + 0x2Au);
    uint8_t text_x = rd8(core, goal_proc + 0x2Cu);
    uint8_t color_id = rd8(core, goal_proc + 0x2Du);
    uint8_t tile_width = rd8(core, goal_proc + 0x2Eu);
    uint8_t hide_contents = rd8(core, goal_proc + 0x55u);
    int8_t window_quadrant = (int8_t)rd8(core, goal_proc + 0x57u);

    uint32_t vram_dest = rd32(core, gDefaultFont + 0x00u);
    uint16_t tileref = rd16(core, gDefaultFont + 0x10u);

    /* Inspect exact 8x2 4bpp tiles in BG0 VRAM rendered for proc->texts[0]. */
    int min_x = 64, max_x = -1, ink_pixels = 0;
    uint8_t vram_grid[16 * 64];
    for (int i = 0; i < 16 * 64; i++) vram_grid[i] = 0;
    for (int col = 0; col < 8; col++) {
        for (int half = 0; half < 2; half++) {
            uint32_t tile_addr = vram_dest + (uint32_t)(chr_pos + col) * 64u + (uint32_t)half * 32u;
            for (int py = 0; py < 8; py++) {
                int gy = half * 8 + py;
                for (int px = 0; px < 8; px += 2) {
                    uint8_t b = rd8(core, tile_addr + (uint32_t)(py * 4 + px / 2));
                    uint8_t p0 = b & 0x0Fu;
                    uint8_t p1 = (b >> 4) & 0x0Fu;
                    int gx0 = col * 8 + px;
                    int gx1 = gx0 + 1;
                    vram_grid[gy * 64 + gx0] = p0;
                    vram_grid[gy * 64 + gx1] = p1;
                    if (p0 != 0) {
                        ink_pixels++;
                        if (gx0 < min_x) min_x = gx0;
                        if (gx0 > max_x) max_x = gx0;
                    }
                    if (p1 != 0) {
                        ink_pixels++;
                        if (gx1 < min_x) min_x = gx1;
                        if (gx1 > max_x) max_x = gx1;
                    }
                }
            }
        }
    }
    if (vram_out[0] != '\0') {
        FILE *vfp = fopen(vram_out, "wb");
        if (!vfp) {
            core->deinit(core);
            return 7;
        }
        fwrite(vram_grid, 1, sizeof(vram_grid), vfp);
        fclose(vfp);
    }

    /* Locate proc->texts[0] consecutive 8-tile span inside live gBG0TilemapBuffer. */
    uint16_t first_tile = (uint16_t)((tileref & 0x3FFu) + chr_pos * 2u);
    int bg0_tx = -1, bg0_ty = -1, matched_cols = 0;
    for (int ty = 0; ty < 19 && bg0_tx < 0; ty++) {
        for (int tx = 0; tx <= 22; tx++) {
            uint16_t entry = rd16(core, gBG0TilemapBuffer + (uint32_t)((ty * 32 + tx) * 2));
            if ((entry & 0x3FFu) == first_tile) {
                int m = 0;
                for (int c = 0; c < 8; c++) {
                    uint16_t top = rd16(core, gBG0TilemapBuffer + (uint32_t)((ty * 32 + tx + c) * 2));
                    uint16_t bot = rd16(core, gBG0TilemapBuffer + (uint32_t)(((ty + 1) * 32 + tx + c) * 2));
                    if ((top & 0x3FFu) == (uint16_t)(first_tile + c * 2u) &&
                        (bot & 0x3FFu) == (uint16_t)(first_tile + c * 2u + 1u)) {
                        m++;
                    }
                }
                if (m == 8) {
                    bg0_tx = tx;
                    bg0_ty = ty;
                    matched_cols = m;
                    break;
                }
            }
        }
    }

    if (fb_out[0] != '\0') {
        FILE *fp = fopen(fb_out, "wb");
        if (!fp) {
            core->deinit(core);
            return 6;
        }
        fwrite(gFB, sizeof(uint32_t), 240 * 160, fp);
        fclose(fp);
    }

    printf("{\"chapter\": %u, \"turn\": %u, \"settled_frame\": %d, "
           "\"chr_position\": %u, \"text_x\": %u, \"color_id\": %u, \"tile_width\": %u, "
           "\"hide_contents\": %u, \"window_quadrant\": %d, "
           "\"vram_dest\": \"0x%08X\", \"tileref\": %u, "
           "\"vram_min_x\": %d, \"vram_max_x\": %d, \"vram_ink_pixels\": %d, "
           "\"bg0_tile_x\": %d, \"bg0_tile_y\": %d, \"bg0_matched_cols\": %d}\n",
           (unsigned)ch, (unsigned)turn, settled_frame,
           (unsigned)chr_pos, (unsigned)text_x, (unsigned)color_id, (unsigned)tile_width,
           (unsigned)hide_contents, (int)window_quadrant,
           (unsigned)vram_dest, (unsigned)tileref,
           min_x, max_x, ink_pixels,
           bg0_tx, bg0_ty, matched_cols);

    core->deinit(core);
    return 0;
}
"""


class GradoNarrativeLiveGoalWindowTests(unittest.TestCase):
    """Live headless libmGBA verification of CH-00 English Goal Window rendering (#601)."""

    def test_ch00_english_goal_window_renders_centered_without_clipping(self):
        require_live = os.environ.get("GRADO_REQUIRE_LIVE_ROM", "0") == "1"
        if not _DEFAULT_PRIMARY_ROM.is_file() or not _DEFAULT_PRIMARY_ELF.is_file():
            if require_live:
                self.fail(
                    f"GRADO_REQUIRE_LIVE_ROM=1 but primary ROM/ELF missing: {_DEFAULT_PRIMARY_ROM}"
                )
            self.skipTest("primary Restoration of Grado release ROM/ELF not built")
        if shutil.which("gcc") is None or shutil.which("arm-none-eabi-nm") is None:
            if require_live:
                self.fail("gcc and arm-none-eabi-nm are required for live Goal Window probe")
            self.skipTest("gcc or arm-none-eabi-nm unavailable")

        nm_out = subprocess.check_output(
            ["arm-none-eabi-nm", str(_DEFAULT_PRIMARY_ELF)],
            text=True,
        )
        syms: dict[str, int] = {}
        for line in nm_out.splitlines():
            parts = line.split()
            if len(parts) == 3:
                syms[parts[2]] = int(parts[0], 16)
        required_syms = (
            "sProcArray",
            "gPlaySt",
            "gProcScr_GoalDisplay",
            "gProcScr_PlayerPhase",
            "gBG0TilemapBuffer",
            "gDefaultFont",
        )
        for sym in required_syms:
            self.assertIn(sym, syms, f"missing ELF symbol {sym}")

        work_root = ROOT / "build"
        work_root.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=work_root, prefix="grado-goal-mgba-") as td_s:
            td = Path(td_s)
            src_c = td / "goal_probe.c"
            exe = td / "goal_probe"
            fb_raw = td / "ch00_goal.rgba32"
            src_c.write_text(_LIVE_GOAL_LIBMGBA_PROBE_C, encoding="utf-8")
            cc = subprocess.run(
                ["gcc", "-O2", str(src_c), "-lmgba", "-o", str(exe)],
                cwd=ROOT,
                capture_output=True,
                text=True,
                check=False,
            )
            if cc.returncode != 0:
                if require_live:
                    self.fail(f"failed to compile libmGBA Goal Window probe:\n{cc.stderr}")
                self.skipTest(f"libmGBA unavailable: {cc.stderr.strip()}")

            res = subprocess.run(
                [
                    str(exe),
                    str(_DEFAULT_PRIMARY_ROM),
                    hex(syms["sProcArray"]),
                    hex(syms["gPlaySt"]),
                    hex(syms["gProcScr_GoalDisplay"]),
                    hex(syms["gProcScr_PlayerPhase"]),
                    hex(syms["gBG0TilemapBuffer"]),
                    hex(syms["gDefaultFont"]),
                    str(fb_raw),
                ],
                cwd=ROOT,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(res.returncode, 0, f"probe failed (rc={res.returncode}):\n{res.stderr}\n{res.stdout}")
            report = json.loads(res.stdout)

            # Verify live CH-00 Turn 1 GoalDisplay proc state & 8-tile (64px) allocation.
            self.assertEqual(report["chapter"], 0)
            self.assertGreaterEqual(report["turn"], 1)
            self.assertEqual(report["tile_width"], 8)
            self.assertEqual(report["hide_contents"], 0)
            self.assertGreaterEqual(report["window_quadrant"], 0)

            # "Defeat boss" measures 52px in TextGlyphs_System:
            # centered start_x = (64 - 52) / 2 = 6, final text->x = 6 + 52 = 58 <= 64.
            self.assertEqual(report["text_x"], 58)
            self.assertGreaterEqual(report["vram_min_x"], 6)
            self.assertLessEqual(report["vram_max_x"], 58)
            self.assertGreater(report["vram_ink_pixels"], 80)

            # Confirm all 8 consecutive Goal Window text tile columns are placed on live BG0.
            self.assertEqual(report["bg0_matched_cols"], 8)
            self.assertGreaterEqual(report["bg0_tile_x"], 0)
            self.assertGreaterEqual(report["bg0_tile_y"], 0)

            # Optionally export crisp 240x160 PNG screenshot for visual inspection.
            screenshot_out = os.environ.get("GRADO_GOAL_SCREENSHOT_OUT", "").strip()
            if screenshot_out:
                from PIL import Image

                raw = fb_raw.read_bytes()
                self.assertEqual(len(raw), 240 * 160 * 4)
                # libmGBA's default COLOR_ABGR8888 (XBGR8888) stores R, G, B, X bytes in memory.
                rgb = bytearray(240 * 160 * 3)
                rgb[0::3] = raw[0::4]
                rgb[1::3] = raw[1::4]
                rgb[2::3] = raw[2::4]
                out_path = Path(screenshot_out)
                out_path.parent.mkdir(parents=True, exist_ok=True)
                Image.frombytes("RGB", (240, 160), bytes(rgb)).save(out_path)

    def test_ch00_zh_hans_goal_window_renders_boss_name_consistently(self):
        """TC-GRADO-TEXT-CONSISTENCY-001: live CH-00 zh-Hans Goal Window renders '击破护旗队长' pixel-accurately (#623)."""
        import struct

        require_live = os.environ.get("GRADO_REQUIRE_LIVE_ROM", "0") == "1"
        if not _DEFAULT_PRIMARY_ROM.is_file() or not _DEFAULT_PRIMARY_ELF.is_file():
            if require_live:
                self.fail(
                    f"GRADO_REQUIRE_LIVE_ROM=1 but primary ROM/ELF missing: {_DEFAULT_PRIMARY_ROM}"
                )
            self.skipTest("primary Restoration of Grado release ROM/ELF not built")
        if shutil.which("gcc") is None or shutil.which("arm-none-eabi-nm") is None:
            if require_live:
                self.fail("gcc and arm-none-eabi-nm are required for live Goal Window probe")
            self.skipTest("gcc or arm-none-eabi-nm unavailable")

        nm_out = subprocess.check_output(
            ["arm-none-eabi-nm", str(_DEFAULT_PRIMARY_ELF)],
            text=True,
        )
        syms: dict[str, int] = {}
        for line in nm_out.splitlines():
            parts = line.split()
            if len(parts) == 3:
                syms[parts[2]] = int(parts[0], 16)
        for sym in (
            "sProcArray",
            "gPlaySt",
            "gProcScr_GoalDisplay",
            "gProcScr_PlayerPhase",
            "gBG0TilemapBuffer",
            "gDefaultFont",
        ):
            self.assertIn(sym, syms, f"missing ELF symbol {sym}")

        work_root = ROOT / "build"
        work_root.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=work_root, prefix="grado-goal-zh-mgba-") as td_s:
            td = Path(td_s)
            src_c = td / "goal_probe.c"
            exe = td / "goal_probe"
            fb_raw = td / "ch00_goal_zh.rgba32"
            vram_raw = td / "ch00_goal_zh.vram"
            src_c.write_text(_LIVE_GOAL_LIBMGBA_PROBE_C, encoding="utf-8")
            cc = subprocess.run(
                ["gcc", "-O2", str(src_c), "-lmgba", "-o", str(exe)],
                cwd=ROOT,
                capture_output=True,
                text=True,
                check=False,
            )
            if cc.returncode != 0:
                if require_live:
                    self.fail(f"failed to compile libmGBA Goal Window probe:\n{cc.stderr}")
                self.skipTest(f"libmGBA unavailable: {cc.stderr.strip()}")

            res = subprocess.run(
                [
                    str(exe),
                    str(_DEFAULT_PRIMARY_ROM),
                    hex(syms["sProcArray"]),
                    hex(syms["gPlaySt"]),
                    hex(syms["gProcScr_GoalDisplay"]),
                    hex(syms["gProcScr_PlayerPhase"]),
                    hex(syms["gBG0TilemapBuffer"]),
                    hex(syms["gDefaultFont"]),
                    str(fb_raw),
                    "2",  # locale index 2 = zh-Hans
                    str(vram_raw),
                ],
                cwd=ROOT,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(res.returncode, 0, f"probe failed (rc={res.returncode}):\n{res.stderr}\n{res.stdout}")
            report = json.loads(res.stdout)

            # "击破护旗队长" measures 58px advance in zh-Hans.system:
            # centered start_x = (64 - 58) / 2 = 3, final text->x = 3 + 58 = 61 <= 64.
            self.assertEqual(report["chapter"], 0)
            self.assertGreaterEqual(report["turn"], 1)
            self.assertEqual(report["tile_width"], 8)
            self.assertEqual(report["hide_contents"], 0)
            self.assertEqual(report["text_x"], 61)
            self.assertGreaterEqual(report["vram_min_x"], 3)
            self.assertLessEqual(report["vram_max_x"], 61)
            self.assertEqual(report["bg0_matched_cols"], 8)

            # Exact 16x64 BG0 VRAM ink-mask proof against committed zh-Hans.system 2bpp bitmaps:
            # live VRAM MUST match "击破护旗队长" pixel-for-pixel and reject pre-fix "击破护旗首领".
            font_dir = ROOT / "graphics/fonts/grado"
            cp_bytes = (font_dir / "zh-Hans.system.codepoints.u32le").read_bytes()
            w_bytes = (font_dir / "zh-Hans.system.widths.u8").read_bytes()
            tile_bytes = (font_dir / "zh-Hans.system.glyphs.2bpp").read_bytes()
            cps = struct.unpack(f"<{len(w_bytes)}I", cp_bytes)
            glyph_map = {
                cp: (int(w), struct.unpack_from("<16I", tile_bytes, i * 64))
                for i, (cp, w) in enumerate(zip(cps, w_bytes))
            }

            def _render_mask(text: str) -> bytes:
                adv = sum(glyph_map[ord(ch)][0] for ch in text)
                x = max(0, (64 - adv) // 2)
                mask = bytearray(16 * 64)
                for ch in text:
                    w, rows = glyph_map[ord(ch)]
                    for gy in range(16):
                        row = rows[gy]
                        for gx in range(16):
                            if ((row >> (gx * 2)) & 0x3) != 0 and 0 <= x + gx < 64:
                                mask[gy * 64 + x + gx] = 1
                    x += w
                return bytes(mask)

            live_grid = vram_raw.read_bytes()
            self.assertEqual(len(live_grid), 16 * 64)
            live_mask = bytes(1 if b != 0 else 0 for b in live_grid)
            expected_mask = _render_mask("击破护旗队长")
            buggy_mask = _render_mask("击破护旗首领")
            self.assertEqual(live_mask, expected_mask, "live CH-00 zh-Hans Goal Window VRAM != '击破护旗队长'")
            self.assertNotEqual(live_mask, buggy_mask, "live CH-00 zh-Hans Goal Window still renders '击破护旗首领'")


_LIVE_BATTLE_FACE_LIBMGBA_PROBE_C = r"""
#include <mgba/core/core.h>
#include <mgba/core/log.h>
#include <mgba/gba/interface.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static void NullLog(struct mLogger *l, int c, enum mLogLevel lv, const char *f, va_list a) {
    (void)l; (void)c; (void)lv; (void)f; (void)a;
}
static struct mLogger gNullLogger = { .log = NullLog };
static uint32_t gFB[240 * 160];

enum {
    KEY_A = 1 << 0, KEY_B = 1 << 1, KEY_SELECT = 1 << 2, KEY_START = 1 << 3,
    KEY_RIGHT = 1 << 4, KEY_LEFT = 1 << 5, KEY_UP = 1 << 6, KEY_DOWN = 1 << 7,
};

static uint8_t rd8(struct mCore *c, uint32_t a) { return (uint8_t)c->busRead8(c, a); }
static uint16_t rd16(struct mCore *c, uint32_t a) { return (uint16_t)c->busRead16(c, a); }
static uint32_t rd32(struct mCore *c, uint32_t a) { return (uint32_t)c->busRead32(c, a); }
static void wr8(struct mCore *c, uint32_t a, uint8_t v) { c->busWrite8(c, a, v); }
static void wr32(struct mCore *c, uint32_t a, uint32_t v) { c->busWrite32(c, a, v); }

static uint32_t find_proc(struct mCore *c, uint32_t proc_array, uint32_t scr) {
    for (int i = 0; i < 64; i++) {
        uint32_t p = proc_array + (uint32_t)(i * 0x6C);
        if (rd32(c, p) == scr) return p;
    }
    return 0;
}

static int count_procs(struct mCore *c, uint32_t proc_array, uint32_t scr) {
    int count = 0;
    for (int i = 0; i < 64; i++) {
        uint32_t p = proc_array + (uint32_t)(i * 0x6C);
        if (rd32(c, p) == scr) count++;
    }
    return count;
}

static void step(struct mCore *c, uint32_t k, int n) {
    c->setKeys(c, k);
    for (int i = 0; i < n; i++) c->runFrame(c);
    c->setKeys(c, 0);
}

/* Decompress GBA UnpackRaw (.fk, type 0x00, size = (hdr>>8)-4) or LZ77 (.lz, type 0x10) from ROM. */
static uint32_t lz77_decomp_rom(struct mCore *c, uint32_t src, uint8_t *dst, uint32_t cap) {
    uint32_t hdr = rd32(c, src);
    if ((hdr & 0xF0u) == 0x00u) {
        uint32_t raw_len = (hdr >> 8);
        if (raw_len <= 4u || raw_len - 4u > cap) return 0;
        raw_len -= 4u;
        for (uint32_t i = 0; i < raw_len; i++) dst[i] = rd8(c, src + 4u + i);
        return raw_len;
    }
    uint32_t out_len = hdr >> 8;
    if (out_len == 0 || out_len > cap || (hdr & 0xF0u) != 0x10u) return 0;
    uint32_t pos = src + 4, w = 0;
    while (w < out_len) {
        uint8_t flags = rd8(c, pos++);
        for (int bit = 7; bit >= 0 && w < out_len; bit--) {
            if ((flags >> bit) & 1u) {
                uint8_t b0 = rd8(c, pos++);
                uint8_t b1 = rd8(c, pos++);
                uint32_t count = (uint32_t)(b0 >> 4) + 3u;
                uint32_t disp = (((uint32_t)(b0 & 0x0Fu) << 8) | (uint32_t)b1) + 1u;
                if (disp > w) return 0;
                for (uint32_t k = 0; k < count && w < out_len; k++) {
                    dst[w] = dst[w - disp];
                    w++;
                }
            } else {
                dst[w++] = rd8(c, pos++);
            }
        }
    }
    return w;
}

/* Compare all 120 non-mouth 4bpp tiles (3840 bytes: head + half-blink + closed-blink)
 * in FightEvent OBJ VRAM 0x06010800..0x060117FF, excluding only dynamic mouth tiles 28..31 and 60..63. */
static int match_head_and_eye_tiles(struct mCore *c, const uint8_t *expected_4k) {
    for (int t = 0; t < 128; t++) {
        if ((t >= 28 && t < 32) || (t >= 60 && t < 64)) continue;
        uint32_t off = (uint32_t)(t * 32);
        for (uint32_t b = 0; b < 32; b++) {
            if (rd8(c, 0x06010800u + off + b) != expected_4k[off + b]) return 0;
        }
    }
    return 1;
}

/* Verify OAM eye-blink overlay sprites (palette 3, tile 0x58/0x5A half or 0x98/0x9A closed). */
static void check_eye_oam(struct mCore *c, int expected_tile, int expected_y, int forbidden_y,
                          int *matched_out, int *forbidden_out) {
    int matched = 0, forbidden = 0;
    for (int i = 0; i < 128; i++) {
        uint16_t a0 = rd16(c, 0x07000000u + (uint32_t)(i * 8));
        uint16_t a2 = rd16(c, 0x07000004u + (uint32_t)(i * 8));
        if ((a0 & 0x0300u) == 0x0200u || ((a2 >> 12) & 0xFu) != 3u) continue;
        int tile = a2 & 0x03FFu;
        if (tile == 0x58 || tile == 0x5A || tile == 0x98 || tile == 0x9A) {
            int y = a0 & 0xFFu;
            if (tile == expected_tile && y == expected_y) matched++;
            if (y == forbidden_y) forbidden++;
        }
    }
    *matched_out = matched;
    *forbidden_out = forbidden;
}

/* Check banim speech-bubble Win0 width (144px = 18 tiles in gLCDControlBuffer) and ensure
 * zero BG0 ink bytes are drawn past column 18 (tiles 18..29) on either talk line. */
static void check_bubble_unclipped_bg0(struct mCore *c, uint32_t lcd_buf, uint32_t sTalkState_ptr, uint32_t bg0_tm,
                                       int *win0_w_out, int *visible_ink_out, int *clipped_ink_out) {
    *win0_w_out = (int)rd8(c, lcd_buf + 0x2Cu) - (int)rd8(c, lcd_buf + 0x2Du);
    uint32_t ts = rd32(c, sTalkState_ptr);
    int x_text = rd8(c, ts + 0x0Cu);
    int y_text = rd8(c, ts + 0x0Du);
    uint16_t bg0cnt = rd16(c, 0x04000008u);
    uint32_t char_base = 0x06000000u + (uint32_t)(((bg0cnt >> 2) & 3u) * 0x4000u);
    int vis = 0, clip = 0;
    for (int row = 0; row < 4; row++) {
        for (int col = 0; col < 28; col++) {
            int tx = x_text + col;
            int ty = y_text + row;
            if (tx < 0 || tx >= 32 || ty < 0 || ty >= 32) continue;
            uint16_t entry = rd16(c, bg0_tm + (uint32_t)((ty * 32 + tx) * 2));
            uint32_t tile_idx = entry & 0x03FFu;
            if (tile_idx == 0) continue;
            for (uint32_t b = 0; b < 32; b++) {
                if (rd8(c, char_base + tile_idx * 32u + b) != 0) {
                    if (col < 18) vis++;
                    else clip++;
                }
            }
        }
    }
    *visible_ink_out = vis;
    *clipped_ink_out = clip;
}

/* Match 2D OBJ VRAM mouth tiles at tile 0x5C (0x06010B80 top 4 tiles + 0x06010F80 bottom 4 tiles)
 * against any of the 6 8-tile (256-byte) frames in portrait_data[fid - 1].imgMouth (offset +12). */
static int match_mouth_frame(struct mCore *c, uint32_t img_mouth) {
    static const int offsets[6] = { 0, 8, 16, 24, 32, 40 };
    for (int f = 0; f < 6; f++) {
        uint32_t base = img_mouth + (uint32_t)(offsets[f] * 32);
        int ok = 1;
        for (int b = 0; b < 128; b++) {
            if (rd8(c, 0x06010B80u + (uint32_t)b) != rd8(c, base + (uint32_t)b) ||
                rd8(c, 0x06010F80u + (uint32_t)b) != rd8(c, base + 128u + (uint32_t)b)) {
                ok = 0;
                break;
            }
        }
        if (ok) return offsets[f];
    }
    return -1;
}

static int count_active_faces(struct mCore *c, uint32_t gFaces, uint32_t *sole_face_out) {
    int count = 0;
    uint32_t sole = 0;
    for (int i = 0; i < 4; i++) {
        uint32_t fp = rd32(c, gFaces + (uint32_t)(i * 4));
        if (fp != 0) {
            count++;
            sole = fp;
        }
    }
    if (sole_face_out) *sole_face_out = sole;
    return count;
}

int main(int argc, char **argv) {
    if (argc < 16) return 2;
    const char *rom_path = argv[1];
    uint32_t proc_array = strtoul(argv[2], NULL, 0);
    uint32_t gPlaySt = strtoul(argv[3], NULL, 0);
    uint32_t player_phase_scr = strtoul(argv[4], NULL, 0);
    uint32_t talk_scr = strtoul(argv[5], NULL, 0);
    uint32_t unit_blue = strtoul(argv[6], NULL, 0);
    uint32_t unit_red = strtoul(argv[7], NULL, 0);
    uint32_t gFaces = strtoul(argv[8], NULL, 0);
    uint32_t bdeamon = strtoul(argv[9], NULL, 0);
    uint32_t portrait_data = strtoul(argv[10], NULL, 0);
    uint32_t bm_map_unit = strtoul(argv[11], NULL, 0);
    uint32_t blink_scr = strtoul(argv[12], NULL, 0);
    uint32_t sTalkState_sym = strtoul(argv[13], NULL, 0);
    uint32_t bg0_tm = strtoul(argv[14], NULL, 0);
    uint32_t lcd_buf = strtoul(argv[15], NULL, 0);
    const char *fb_out = (argc >= 17) ? argv[16] : "";

    mLogSetDefaultLogger(&gNullLogger);
    struct mCore *core = mCoreFind(rom_path);
    if (!core) return 3;
    core->init(core);
    mCoreInitConfig(core, NULL);
    core->setVideoBuffer(core, gFB, 240);
    if (!mCoreLoadFile(core, rom_path)) return 4;
    core->reset(core);

    /* Boot CH-00 in zh-Hans (2 DOWN presses at locale selector). */
    static const struct { int s, e; uint32_t k; } boot[] = {
        { 90, 95, KEY_A }, { 155, 160, KEY_START }, { 220, 225, KEY_A },
        { 285, 290, KEY_START }, { 650, 656, KEY_DOWN }, { 675, 681, KEY_DOWN },
        { 700, 706, KEY_A }, { 950, 956, KEY_START }, { 1080, 1086, KEY_A },
        { 1200, 1206, KEY_A }, { 1300, 1306, KEY_DOWN }, { 1340, 1346, KEY_A },
        { 1450, 1456, KEY_A }, { 1850, 1856, KEY_START }, { 1990, 1996, KEY_START },
    };
    for (int f = 0; f < 2350; f++) {
        uint32_t k = 0;
        for (size_t i = 0; i < sizeof(boot)/sizeof(boot[0]); i++)
            if (f >= boot[i].s && f <= boot[i].e) k |= boot[i].k;
        core->setKeys(core, k);
        core->runFrame(core);
    }
    core->setKeys(core, 0);

    for (int s = 0; s < 60; s++) {
        if (rd8(core, gPlaySt + 0x0E) == 0 && rd16(core, gPlaySt + 0x10) >= 1 &&
            find_proc(core, proc_array, player_phase_scr) != 0) break;
        step(core, KEY_A, 5);
        step(core, 0, 65);
    }
    step(core, 0, 30);

    /* Isolate Boss Raider (0x68) at 1 HP and boost Amelia's Str/Skl so both battle quote
     * (SCN-CH00-BATTLE-RAIDER.AMELIA) and defeat quote (SCN-CH00-END-01.PART1) fire in banim. */
    int boss_x = -1, boss_y = -1;
    uint32_t map_rows = rd32(core, bm_map_unit);
    for (int i = 0; i < 50; i++) {
        uint32_t u = unit_red + (uint32_t)(i * 0x48);
        uint32_t pchar = rd32(core, u + 0x00);
        if (pchar == 0) continue;
        uint8_t ux = rd8(core, u + 0x10);
        uint8_t uy = rd8(core, u + 0x11);
        if (rd8(core, pchar + 0x04) == 0x68) {
            boss_x = ux;
            boss_y = uy;
            wr8(core, u + 0x13, 1); /* curHP = 1 */
        } else {
            uint32_t row_ptr = rd32(core, map_rows + (uint32_t)(uy * 4));
            wr8(core, row_ptr + ux, 0);
            wr32(core, u + 0x0C, rd32(core, u + 0x0C) | 0x05u);
        }
    }
    if (boss_x < 0 || boss_y < 0) return 9;
    wr8(core, unit_blue + 0x14, 30); /* pow */
    wr8(core, unit_blue + 0x15, 30); /* skl */
    int am_x = (int)rd8(core, unit_blue + 0x10);
    int am_y = (int)rd8(core, unit_blue + 0x11);
    wr8(core, rd32(core, map_rows + (uint32_t)(am_y * 4)) + (uint32_t)am_x, 0);
    wr8(core, unit_blue + 0x10, (uint8_t)boss_x);
    wr8(core, unit_blue + 0x11, (uint8_t)(boss_y + 2));
    wr8(core, rd32(core, map_rows + (uint32_t)((boss_y + 2) * 4)) + (uint32_t)boss_x, rd8(core, unit_blue + 0x0B));

    while (am_x < boss_x) { step(core, KEY_RIGHT, 2); step(core, 0, 6); am_x++; }
    while (am_x > boss_x) { step(core, KEY_LEFT, 2); step(core, 0, 6); am_x--; }
    while (am_y > boss_y + 2) { step(core, KEY_UP, 2); step(core, 0, 6); am_y--; }
    while (am_y < boss_y + 2) { step(core, KEY_DOWN, 2); step(core, 0, 6); am_y++; }
    step(core, 0, 15);

    step(core, KEY_A, 4); step(core, 0, 20);
    step(core, KEY_UP, 4); step(core, 0, 20);
    step(core, KEY_A, 4); step(core, 0, 25);
    step(core, KEY_A, 4); step(core, 0, 25);
    step(core, KEY_A, 4); step(core, 0, 25);
    step(core, KEY_A, 4);

    uint32_t oneill_img = rd32(core, portrait_data + (uint32_t)((48 - 1) * 28 + 0));
    uint32_t amelia_img = rd32(core, portrait_data + (uint32_t)((25 - 1) * 28 + 0));
    uint32_t oneill_mouth = rd32(core, portrait_data + (uint32_t)((48 - 1) * 28 + 12));
    uint32_t amelia_mouth = rd32(core, portrait_data + (uint32_t)((25 - 1) * 28 + 12));
    uint32_t amelia_pal = rd32(core, portrait_data + (uint32_t)((25 - 1) * 28 + 8));
    static uint8_t oneill_tiles_4k[4096], amelia_tiles_4k[4096];
    if (lz77_decomp_rom(core, oneill_img, oneill_tiles_4k, 4096) != 4096) return 12;
    if (lz77_decomp_rom(core, amelia_img, amelia_tiles_4k, 4096) != 4096) return 13;

    /* 1. Battle quote Part 1 (Boss Raider FID_ONeill == 48 on OpenMidLeft x=32). */
    int found_bq = 0;
    for (int f = 0; f < 400; f++) {
        step(core, 0, 1);
        if (rd32(core, bdeamon) == 1 && find_proc(core, proc_array, talk_scr) != 0) {
            found_bq = 1;
            break;
        }
    }
    if (!found_bq) return 10;
    step(core, 0, 35);
    uint32_t bq1_face = 0;
    int bq1_count = count_active_faces(core, gFaces, &bq1_face);
    int bq1_fid = bq1_face ? rd16(core, bq1_face + 0x3E) : -1;
    int bq1_x = bq1_face ? (int16_t)rd16(core, bq1_face + 0x34) : -1;
    int bq1_flip = bq1_face ? (int)(rd32(core, bq1_face + 0x30) & 1u) : -1;
    int bq1_mouth = match_mouth_frame(core, oneill_mouth);
    int bq1_head_ok = match_head_and_eye_tiles(core, oneill_tiles_4k);

    /* Finish Boss line, press A -> [ClearFace] (16f) -> [OpenMidRight][LoadFace][FID_Amelia] -> Amelia talking! */
    step(core, 0, 130);
    int bq1_win0_w = 0, bq1_vis_ink = 0, bq1_clip_ink = -1;
    check_bubble_unclipped_bg0(core, lcd_buf, sTalkState_sym, bg0_tm, &bq1_win0_w, &bq1_vis_ink, &bq1_clip_ink);
    step(core, KEY_A, 4);
    step(core, 0, 32);

    int max_bq2_faces = 0;
    int amelia_frames_ok = 0;
    int oneill_contaminations = 0;
    uint32_t seen_mouth_mask = 0;
    int bq2_fid = -1, bq2_x = -1, bq2_flip = -1;
    for (int f = 0; f < 24; f++) {
        step(core, 0, 1);
        uint32_t fp = 0;
        int cnt = count_active_faces(core, gFaces, &fp);
        if (cnt > max_bq2_faces) max_bq2_faces = cnt;
        if (cnt == 1 && fp != 0) {
            bq2_fid = rd16(core, fp + 0x3E);
            bq2_x = (int16_t)rd16(core, fp + 0x34);
            bq2_flip = (int)(rd32(core, fp + 0x30) & 1u);
        }
        int am_m = match_mouth_frame(core, amelia_mouth);
        int on_m = match_mouth_frame(core, oneill_mouth);
        if (am_m >= 0) {
            amelia_frames_ok++;
            seen_mouth_mask |= (1u << (am_m / 8));
        }
        if (on_m >= 0) oneill_contaminations++;
    }
    int bq2_head_ok = match_head_and_eye_tiles(core, amelia_tiles_4k);
    int bq2_head_not_oneill = !match_head_and_eye_tiles(core, oneill_tiles_4k);
    int pal3_matches_amelia = 1;
    for (int b = 0; b < 32; b++) {
        if (rd8(core, 0x05000260u + (uint32_t)b) != rd8(core, amelia_pal + (uint32_t)b)) {
            pal3_matches_amelia = 0;
            break;
        }
    }
    if (fb_out[0] != '\0') {
        FILE *out = fopen(fb_out, "wb");
        if (out) { fwrite(gFB, 4, 240 * 160, out); fclose(out); }
    }

    /* Let Amelia's battle quote finish printing, verify Win0 unclipped BG0, and verify eye-blink OAM! */
    step(core, 0, 110);
    int bq2_win0_w = 0, bq2_vis_ink = 0, bq2_clip_ink = -1;
    check_bubble_unclipped_bg0(core, lcd_buf, sTalkState_sym, bg0_tm, &bq2_win0_w, &bq2_vis_ink, &bq2_clip_ink);
    int bq2_blink_procs = count_procs(core, proc_array, blink_scr);
    uint32_t bq2_bp = find_proc(core, proc_array, blink_scr);
    int bq2_half_eye_ok = 0, bq2_closed_eye_ok = 0, bq2_wrong_eye = 0, fq = 0;
    if (bq2_bp != 0) {
        wr32(core, bq2_bp + 0x38, 0);
        step(core, 0, 3); /* unk_34 == 0 -> half-closed tile 0x58 at y = 80 + 4*8 = 112 */
        check_eye_oam(core, 0x58, 112, 104, &bq2_half_eye_ok, &fq);
        bq2_wrong_eye += fq;
        step(core, 0, 3); /* unk_34 == 3 -> closed tile 0x98 at y = 112 */
        check_eye_oam(core, 0x98, 112, 104, &bq2_closed_eye_ok, &fq);
        bq2_wrong_eye += fq;
        step(core, 0, 8);
    }

    /* Dismiss Amelia's battle quote line so combat strike kills Boss Raider and triggers SCN-CH00-END-01.PART1! */
    step(core, KEY_A, 4);
    for (int f = 0; f < 120; f++) {
        step(core, 0, 1);
        if (find_proc(core, proc_array, talk_scr) == 0) break;
    }

    int found_dq = 0;
    for (int f = 0; f < 600; f++) {
        step(core, 0, 1);
        if (rd32(core, bdeamon) == 1 && find_proc(core, proc_array, talk_scr) != 0) {
            found_dq = 1;
            break;
        }
    }
    if (!found_dq) return 11;
    step(core, 0, 120);
    uint32_t dq1_face = 0;
    int dq1_count = count_active_faces(core, gFaces, &dq1_face);
    int dq1_fid = dq1_face ? rd16(core, dq1_face + 0x3E) : -1;
    int dq1_x = dq1_face ? (int16_t)rd16(core, dq1_face + 0x34) : -1;
    int dq1_head_ok = match_head_and_eye_tiles(core, oneill_tiles_4k);
    int dq1_win0_w = 0, dq1_vis_ink = 0, dq1_clip_ink = -1;
    check_bubble_unclipped_bg0(core, lcd_buf, sTalkState_sym, bg0_tm, &dq1_win0_w, &dq1_vis_ink, &dq1_clip_ink);

    step(core, KEY_A, 4);
    step(core, 0, 130);
    uint32_t dq2_face = 0;
    int dq2_count = count_active_faces(core, gFaces, &dq2_face);
    int dq2_fid = dq2_face ? rd16(core, dq2_face + 0x3E) : -1;
    int dq2_x = dq2_face ? (int16_t)rd16(core, dq2_face + 0x34) : -1;
    int dq2_head_ok = match_head_and_eye_tiles(core, amelia_tiles_4k);
    int dq2_amelia_mouth = match_mouth_frame(core, amelia_mouth);
    int dq2_oneill_mouth = match_mouth_frame(core, oneill_mouth);
    int dq2_p1_win0_w = 0, dq2_p1_vis_ink = 0, dq2_p1_clip_ink = -1;
    check_bubble_unclipped_bg0(core, lcd_buf, sTalkState_sym, bg0_tm, &dq2_p1_win0_w, &dq2_p1_vis_ink, &dq2_p1_clip_ink);

    int dq2_blink_procs = count_procs(core, proc_array, blink_scr);
    uint32_t dq2_bp = find_proc(core, proc_array, blink_scr);
    int dq2_half_eye_ok = 0, dq2_closed_eye_ok = 0, dq2_wrong_eye = 0;
    if (dq2_bp != 0) {
        wr32(core, dq2_bp + 0x38, 0);
        step(core, 0, 3);
        check_eye_oam(core, 0x58, 112, 104, &dq2_half_eye_ok, &fq);
        dq2_wrong_eye += fq;
        step(core, 0, 3);
        check_eye_oam(core, 0x98, 112, 104, &dq2_closed_eye_ok, &fq);
        dq2_wrong_eye += fq;
        step(core, 0, 8);
    }

    /* Advance to page 2 of Amelia's boss death quote and verify zero Win0 clipping there as well! */
    step(core, KEY_A, 4);
    step(core, 0, 100);
    int dq2_p2_win0_w = 0, dq2_p2_vis_ink = 0, dq2_p2_clip_ink = -1;
    check_bubble_unclipped_bg0(core, lcd_buf, sTalkState_sym, bg0_tm, &dq2_p2_win0_w, &dq2_p2_vis_ink, &dq2_p2_clip_ink);

    int distinct_mouth_frames = 0;
    for (int bit = 0; bit < 8; bit++) if ((seen_mouth_mask >> bit) & 1u) distinct_mouth_frames++;

    printf("{\"bq1_count\": %d, \"bq1_fid\": %d, \"bq1_x\": %d, \"bq1_flip\": %d, \"bq1_mouth\": %d, \"bq1_head_ok\": %d, "
           "\"bq1_win0_w\": %d, \"bq1_vis_ink\": %d, \"bq1_clip_ink\": %d, "
           "\"max_bq2_faces\": %d, \"bq2_fid\": %d, \"bq2_x\": %d, \"bq2_flip\": %d, \"bq2_head_ok\": %d, \"bq2_head_not_oneill\": %d, "
           "\"amelia_frames_ok\": %d, \"oneill_contaminations\": %d, \"distinct_mouth_frames\": %d, "
           "\"pal3_matches_amelia\": %d, \"bq2_win0_w\": %d, \"bq2_vis_ink\": %d, \"bq2_clip_ink\": %d, "
           "\"bq2_blink_procs\": %d, \"bq2_half_eye_ok\": %d, \"bq2_closed_eye_ok\": %d, \"bq2_wrong_eye\": %d, "
           "\"dq1_count\": %d, \"dq1_fid\": %d, \"dq1_x\": %d, \"dq1_head_ok\": %d, \"dq1_win0_w\": %d, \"dq1_vis_ink\": %d, \"dq1_clip_ink\": %d, "
           "\"dq2_count\": %d, \"dq2_fid\": %d, \"dq2_x\": %d, \"dq2_head_ok\": %d, "
           "\"dq2_amelia_mouth\": %d, \"dq2_oneill_mouth\": %d, "
           "\"dq2_p1_win0_w\": %d, \"dq2_p1_vis_ink\": %d, \"dq2_p1_clip_ink\": %d, "
           "\"dq2_p2_win0_w\": %d, \"dq2_p2_vis_ink\": %d, \"dq2_p2_clip_ink\": %d, "
           "\"dq2_blink_procs\": %d, \"dq2_half_eye_ok\": %d, \"dq2_closed_eye_ok\": %d, \"dq2_wrong_eye\": %d}\n",
           bq1_count, bq1_fid, bq1_x, bq1_flip, bq1_mouth, bq1_head_ok,
           bq1_win0_w, bq1_vis_ink, bq1_clip_ink,
           max_bq2_faces, bq2_fid, bq2_x, bq2_flip, bq2_head_ok, bq2_head_not_oneill,
           amelia_frames_ok, oneill_contaminations, distinct_mouth_frames,
           pal3_matches_amelia, bq2_win0_w, bq2_vis_ink, bq2_clip_ink,
           bq2_blink_procs, bq2_half_eye_ok, bq2_closed_eye_ok, bq2_wrong_eye,
           dq1_count, dq1_fid, dq1_x, dq1_head_ok, dq1_win0_w, dq1_vis_ink, dq1_clip_ink,
           dq2_count, dq2_fid, dq2_x, dq2_head_ok,
           dq2_amelia_mouth, dq2_oneill_mouth,
           dq2_p1_win0_w, dq2_p1_vis_ink, dq2_p1_clip_ink,
           dq2_p2_win0_w, dq2_p2_vis_ink, dq2_p2_clip_ink,
           dq2_blink_procs, dq2_half_eye_ok, dq2_closed_eye_ok, dq2_wrong_eye);
    core->deinit(core);
    return 0;
}
"""


class GradoNarrativeLiveBattleFaceTests(unittest.TestCase):
    """Live headless libmGBA verification of CH-00 zh-Hans boss battle & defeat portraits (#640)."""

    def test_ch00_zh_hans_boss_battle_and_defeat_conversations_render_single_face_and_matching_mouth(self):
        require_live = os.environ.get("GRADO_REQUIRE_LIVE_ROM", "0") == "1"
        if not _DEFAULT_PRIMARY_ROM.is_file() or not _DEFAULT_PRIMARY_ELF.is_file():
            if require_live:
                self.fail(
                    f"GRADO_REQUIRE_LIVE_ROM=1 but primary ROM/ELF missing: {_DEFAULT_PRIMARY_ROM}"
                )
            self.skipTest("primary Restoration of Grado release ROM/ELF not built")
        if shutil.which("gcc") is None or shutil.which("arm-none-eabi-nm") is None:
            if require_live:
                self.fail("gcc and arm-none-eabi-nm are required for live battle face probe")
            self.skipTest("gcc or arm-none-eabi-nm unavailable")

        nm_out = subprocess.check_output(
            ["arm-none-eabi-nm", str(_DEFAULT_PRIMARY_ELF)],
            text=True,
        )
        syms: dict[str, int] = {}
        for line in nm_out.splitlines():
            parts = line.split()
            if len(parts) == 3:
                syms[parts[2]] = int(parts[0], 16)
        for sym in (
            "sProcArray",
            "gPlaySt",
            "gProcScr_PlayerPhase",
            "gProcScr_Talk",
            "gUnitArrayBlue",
            "gUnitArrayRed",
            "gFaces",
            "gBattleDeamonActive",
            "portrait_data",
            "gBmMapUnit",
            "gProcScr_FaceBlink",
            "sTalkState",
            "gBG0TilemapBuffer",
            "gLCDControlBuffer",
        ):
            self.assertIn(sym, syms, f"missing ELF symbol {sym}")

        work_root = ROOT / "build"
        work_root.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=work_root, prefix="grado-battle-face-mgba-") as td_s:
            td = Path(td_s)
            src_c = td / "battle_face_probe.c"
            exe = td / "battle_face_probe"
            fb_raw = td / "ch00_battle_amelia.rgba32"
            src_c.write_text(_LIVE_BATTLE_FACE_LIBMGBA_PROBE_C, encoding="utf-8")
            cc = subprocess.run(
                ["gcc", "-O2", str(src_c), "-lmgba", "-o", str(exe)],
                cwd=ROOT,
                capture_output=True,
                text=True,
                check=False,
            )
            if cc.returncode != 0:
                if require_live:
                    self.fail(f"failed to compile libmGBA battle face probe:\n{cc.stderr}")
                self.skipTest(f"libmGBA unavailable: {cc.stderr.strip()}")

            res = subprocess.run(
                [
                    str(exe),
                    str(_DEFAULT_PRIMARY_ROM),
                    hex(syms["sProcArray"]),
                    hex(syms["gPlaySt"]),
                    hex(syms["gProcScr_PlayerPhase"]),
                    hex(syms["gProcScr_Talk"]),
                    hex(syms["gUnitArrayBlue"]),
                    hex(syms["gUnitArrayRed"]),
                    hex(syms["gFaces"]),
                    hex(syms["gBattleDeamonActive"]),
                    hex(syms["portrait_data"]),
                    hex(syms["gBmMapUnit"]),
                    hex(syms["gProcScr_FaceBlink"]),
                    hex(syms["sTalkState"]),
                    hex(syms["gBG0TilemapBuffer"]),
                    hex(syms["gLCDControlBuffer"]),
                    str(fb_raw),
                ],
                cwd=ROOT,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(res.returncode, 0, f"probe failed (rc={res.returncode}):\n{res.stderr}\n{res.stdout}")
            report = json.loads(res.stdout)

            # 1. SCN-CH00-BATTLE-RAIDER.AMELIA Part 1: Boss Raider (FID_ONeill == 48) alone on OpenMidLeft (x=32, flipped),
            #    exact 3,840-byte decoded head+eye tiles at 0x06010800, and unclipped 144px Win0 BG0 text.
            self.assertEqual(report["bq1_count"], 1)
            self.assertEqual(report["bq1_fid"], 48)
            self.assertEqual(report["bq1_x"], 32)
            self.assertEqual(report["bq1_flip"], 1)
            self.assertGreaterEqual(report["bq1_mouth"], 0)
            self.assertEqual(report["bq1_head_ok"], 1)
            self.assertEqual(report["bq1_win0_w"], 144)
            self.assertGreater(report["bq1_vis_ink"], 0)
            self.assertEqual(report["bq1_clip_ink"], 0)

            # 2. SCN-CH00-BATTLE-RAIDER.AMELIA Part 2: Amelia (FID_Amelia == 25) alone on OpenMidRight (x=208, unflipped),
            #    exact 3,840-byte decoded head+eye tiles, OBJ palette 3 == FID_Amelia.pal, 24/24 talking mouth frames,
            #    exact single FaceBlinkProc half-closed (0x58) + closed (0x98) OAM at y=112, and unclipped 144px BG0 text.
            self.assertEqual(report["max_bq2_faces"], 1)
            self.assertEqual(report["bq2_fid"], 25)
            self.assertEqual(report["bq2_x"], 208)
            self.assertEqual(report["bq2_flip"], 0)
            self.assertEqual(report["bq2_head_ok"], 1)
            self.assertEqual(report["bq2_head_not_oneill"], 1)
            self.assertEqual(report["amelia_frames_ok"], 24)
            self.assertEqual(report["oneill_contaminations"], 0)
            self.assertGreaterEqual(report["distinct_mouth_frames"], 2)
            self.assertEqual(report["pal3_matches_amelia"], 1)
            self.assertEqual(report["bq2_win0_w"], 144)
            self.assertGreater(report["bq2_vis_ink"], 0)
            self.assertEqual(report["bq2_clip_ink"], 0)
            self.assertEqual(report["bq2_blink_procs"], 1)
            self.assertEqual(report["bq2_half_eye_ok"], 1)
            self.assertEqual(report["bq2_closed_eye_ok"], 1)
            self.assertEqual(report["bq2_wrong_eye"], 0)

            # 3. SCN-CH00-END-01.PART1 (Boss Defeat): O'Neill alone at x=32 -> [ClearFace] -> Amelia alone at x=208,
            #    exact 3,840-byte head+eye tiles, single FaceBlinkProc at y=112, and zero Win0 clipping on both pages!
            self.assertEqual(report["dq1_count"], 1)
            self.assertEqual(report["dq1_fid"], 48)
            self.assertEqual(report["dq1_x"], 32)
            self.assertEqual(report["dq1_head_ok"], 1)
            self.assertEqual(report["dq1_win0_w"], 144)
            self.assertGreater(report["dq1_vis_ink"], 0)
            self.assertEqual(report["dq1_clip_ink"], 0)

            self.assertEqual(report["dq2_count"], 1)
            self.assertEqual(report["dq2_fid"], 25)
            self.assertEqual(report["dq2_x"], 208)
            self.assertEqual(report["dq2_head_ok"], 1)
            self.assertGreaterEqual(report["dq2_amelia_mouth"], 0)
            self.assertEqual(report["dq2_oneill_mouth"], -1)
            self.assertEqual(report["dq2_p1_win0_w"], 144)
            self.assertGreater(report["dq2_p1_vis_ink"], 0)
            self.assertEqual(report["dq2_p1_clip_ink"], 0)
            self.assertEqual(report["dq2_p2_win0_w"], 144)
            self.assertGreater(report["dq2_p2_vis_ink"], 0)
            self.assertEqual(report["dq2_p2_clip_ink"], 0)
            self.assertEqual(report["dq2_blink_procs"], 1)
            self.assertEqual(report["dq2_half_eye_ok"], 1)
            self.assertEqual(report["dq2_closed_eye_ok"], 1)
            self.assertEqual(report["dq2_wrong_eye"], 0)

            screenshot_out = os.environ.get("GRADO_BATTLE_SCREENSHOT_OUT", "").strip()
            if screenshot_out:
                from PIL import Image

                raw = fb_raw.read_bytes()
                self.assertEqual(len(raw), 240 * 160 * 4)
                rgb = bytearray(240 * 160 * 3)
                rgb[0::3] = raw[0::4]
                rgb[1::3] = raw[1::4]
                rgb[2::3] = raw[2::4]
                out_path = Path(screenshot_out)
                out_path.parent.mkdir(parents=True, exist_ok=True)
                Image.frombytes("RGB", (240, 160), bytes(rgb)).save(out_path)


_LIVE_CH01_REWARD_UX_LIBMGBA_PROBE_C = r"""
#include <mgba/core/core.h>
#include <mgba/core/interface.h>
#include <mgba/core/log.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>

static void NullLog(struct mLogger *l, int c, enum mLogLevel lv, const char *f, va_list a) {
    (void)l; (void)c; (void)lv; (void)f; (void)a;
}
static struct mLogger gNullLogger = { .log = NullLog };
static uint32_t gFB[240 * 160];

enum {
    KEY_A = 1 << 0, KEY_B = 1 << 1, KEY_SELECT = 1 << 2, KEY_START = 1 << 3,
    KEY_RIGHT = 1 << 4, KEY_LEFT = 1 << 5, KEY_UP = 1 << 6, KEY_DOWN = 1 << 7,
};

static uint8_t rd8(struct mCore *c, uint32_t a) { return (uint8_t)c->busRead8(c, a); }
static uint16_t rd16(struct mCore *c, uint32_t a) { return (uint16_t)c->busRead16(c, a); }
static uint32_t rd32(struct mCore *c, uint32_t a) { return (uint32_t)c->busRead32(c, a); }
static void wr8(struct mCore *c, uint32_t a, uint8_t v) { c->busWrite8(c, a, v); }
static void wr16(struct mCore *c, uint32_t a, uint16_t v) { c->busWrite16(c, a, v); }
static void wr32(struct mCore *c, uint32_t a, uint32_t v) { c->busWrite32(c, a, v); }

static uint32_t find_proc(struct mCore *c, uint32_t proc_array, uint32_t scr) {
    for (int i = 0; i < 64; i++) {
        uint32_t p = proc_array + (uint32_t)(i * 0x6C);
        if (rd32(c, p) == scr) return p;
    }
    return 0;
}

static void step(struct mCore *c, uint32_t k, int n) {
    c->setKeys(c, k);
    for (int i = 0; i < n; i++) c->runFrame(c);
    c->setKeys(c, 0);
}

static void move_cursor_to(struct mCore *c, uint32_t gBmSt, int tx, int ty) {
    for (int guard = 0; guard < 80; guard++) {
        int cx = (int)(int16_t)rd16(c, gBmSt + 0x14u);
        int cy = (int)(int16_t)rd16(c, gBmSt + 0x16u);
        if (cx == tx && cy == ty) break;
        if (cx < tx) { step(c, KEY_RIGHT, 2); step(c, 0, 5); }
        else if (cx > tx) { step(c, KEY_LEFT, 2); step(c, 0, 5); }
        else if (cy < ty) { step(c, KEY_DOWN, 2); step(c, 0, 5); }
        else if (cy > ty) { step(c, KEY_UP, 2); step(c, 0, 5); }
    }
    step(c, 0, 12);
}

static void place_amelia(struct mCore *c, uint32_t unit_blue, uint32_t bm_map_unit, int nx, int ny) {
    uint32_t map_rows = rd32(c, bm_map_unit);
    int ox = (int)rd8(c, unit_blue + 0x10u);
    int oy = (int)rd8(c, unit_blue + 0x11u);
    wr8(c, rd32(c, map_rows + (uint32_t)(oy * 4)) + (uint32_t)ox, 0);
    wr32(c, unit_blue + 0x0Cu, rd32(c, unit_blue + 0x0Cu) & ~0x42u); /* clear US_UNSELECTABLE | US_HAS_MOVED */
    wr8(c, unit_blue + 0x10u, (uint8_t)nx);
    wr8(c, unit_blue + 0x11u, (uint8_t)ny);
    wr8(c, rd32(c, map_rows + (uint32_t)(ny * 4)) + (uint32_t)nx, rd8(c, unit_blue + 0x0Bu));
}

static int count_amelia_item(struct mCore *c, uint32_t unit_blue, uint8_t item_id) {
    int cnt = 0;
    for (int k = 0; k < 5; k++) {
        uint16_t it = rd16(c, unit_blue + 0x1Eu + (uint32_t)(k * 2));
        if ((it & 0xFFu) == item_id) cnt++;
    }
    return cnt;
}

static int find_blue_char(struct mCore *c, uint32_t unit_blue, uint8_t char_id) {
    for (int i = 0; i < 62; i++) {
        uint32_t u = unit_blue + (uint32_t)(i * 0x48);
        uint32_t pchar = rd32(c, u);
        if (pchar != 0 && rd8(c, pchar + 4u) == char_id)
            return 1;
    }
    return 0;
}

static int count_bg0_win0_glyph_ink_pixels(
    struct mCore *core,
    uint32_t lcd_ctrl_addr,
    uint32_t bg0_tm_addr,
    uint8_t wl,
    uint8_t wr,
    uint8_t wt,
    uint8_t wb,
    int zero_referenced_tiles,
    uint16_t *backup_buf,
    uint32_t *backup_addrs,
    int *backup_count,
    int max_backup_tiles)
{
    uint16_t bg0cnt = rd16(core, lcd_ctrl_addr + 0x0Cu);
    uint32_t chr_base = 0x06000000u + (uint32_t)(((bg0cnt >> 2) & 3u) * 0x4000u);
    int tx0 = (int)wl / 8;
    int tx1 = ((int)wr + 7) / 8;
    int ty0 = (int)wt / 8;
    int ty1 = ((int)wb + 7) / 8;
    int ink_pixels = 0;
    if (tx0 < 0) tx0 = 0;
    if (tx1 > 30) tx1 = 30;
    if (ty0 < 0) ty0 = 0;
    if (ty1 > 20) ty1 = 20;
    for (int ty = ty0; ty < ty1; ty++) {
        for (int tx = tx0; tx < tx1; tx++) {
            uint16_t entry = rd16(core, bg0_tm_addr + (uint32_t)((ty * 32 + tx) * 2));
            if (entry == 0) continue;
            uint32_t tid = (uint32_t)(entry & 0x03FFu);
            uint32_t tile_addr = chr_base + tid * 32u;
            if (zero_referenced_tiles && backup_buf && backup_addrs && backup_count && *backup_count < max_backup_tiles) {
                int already = 0;
                for (int k = 0; k < *backup_count; k++) {
                    if (backup_addrs[k] == tile_addr) { already = 1; break; }
                }
                if (!already) {
                    int slot = (*backup_count)++;
                    backup_addrs[slot] = tile_addr;
                    /* GBA VRAM is 16-bit only: snapshot all 16 halfwords first, then clear with busWrite16. */
                    for (int h = 0; h < 16; h++)
                        backup_buf[slot * 16 + h] = rd16(core, tile_addr + (uint32_t)(h * 2));
                    for (int h = 0; h < 16; h++)
                        core->busWrite16(core, tile_addr + (uint32_t)(h * 2), 0);
                }
                continue;
            }
            for (int h = 0; h < 16; h++) {
                uint16_t word = rd16(core, tile_addr + (uint32_t)(h * 2));
                if ((word & 0x000Fu) != 0) ink_pixels++;
                if ((word & 0x00F0u) != 0) ink_pixels++;
                if ((word & 0x0F00u) != 0) ink_pixels++;
                if ((word & 0xF000u) != 0) ink_pixels++;
            }
        }
    }
    return ink_pixels;
}

int main(int argc, char **argv) {
    if (argc < 24) return 2;
    const char *rom_path = argv[1];
    uint32_t proc_array = strtoul(argv[2], NULL, 0);
    uint32_t gPlaySt = strtoul(argv[3], NULL, 0);
    uint32_t gBmSt = strtoul(argv[4], NULL, 0);
    uint32_t player_phase_scr = strtoul(argv[5], NULL, 0);
    uint32_t talk_scr = strtoul(argv[6], NULL, 0);
    uint32_t box_scr = strtoul(argv[7], NULL, 0);
    uint32_t box_draw_scr = strtoul(argv[8], NULL, 0);
    uint32_t wait_input_scr = strtoul(argv[9], NULL, 0);
    uint32_t popup_scr = strtoul(argv[10], NULL, 0);
    uint32_t popup_got_gold = strtoul(argv[11], NULL, 0);
    uint32_t popup_got_item = strtoul(argv[12], NULL, 0);
    uint32_t gPopupNumber = strtoul(argv[13], NULL, 0);
    uint32_t gPopupItem = strtoul(argv[14], NULL, 0);
    uint32_t unit_blue = strtoul(argv[15], NULL, 0);
    uint32_t unit_red = strtoul(argv[16], NULL, 0);
    uint32_t bm_map_unit = strtoul(argv[17], NULL, 0);
    uint32_t gFaces = strtoul(argv[18], NULL, 0);
    uint32_t cur_locale_addr = strtoul(argv[19], NULL, 0);
    uint32_t cur_locale_valid_addr = strtoul(argv[20], NULL, 0);
    uint32_t lcd_ctrl_addr = strtoul(argv[21], NULL, 0);
    uint32_t bg0_tm_addr = strtoul(argv[22], NULL, 0);
    uint32_t event_cursor_scr = strtoul(argv[23], NULL, 0);
    int locale_downs = (argc >= 25) ? atoi(argv[24]) : 0;

    mLogSetDefaultLogger(&gNullLogger);
    struct mCore *core = mCoreFind(rom_path);
    if (!core) return 3;
    core->init(core);
    mCoreInitConfig(core, NULL);
    core->setVideoBuffer(core, gFB, 240);
    if (!mCoreLoadFile(core, rom_path)) return 4;
    core->reset(core);

    /* Boot CH-00 in selected locale (0=en, 1=ja, 2=zh-Hans). */
    static const struct { int s, e; uint32_t k; } boot[] = {
        { 90, 95, KEY_A }, { 155, 160, KEY_START }, { 220, 225, KEY_A },
        { 285, 290, KEY_START }, { 700, 706, KEY_A }, { 950, 956, KEY_START },
        { 1080, 1086, KEY_A }, { 1200, 1206, KEY_A }, { 1300, 1306, KEY_DOWN },
        { 1340, 1346, KEY_A }, { 1450, 1456, KEY_A }, { 1850, 1856, KEY_START },
        { 1990, 1996, KEY_START },
    };
    for (int f = 0; f < 2350; f++) {
        uint32_t k = 0;
        if (locale_downs >= 1 && f >= 650 && f <= 656) k |= KEY_DOWN;
        if (locale_downs >= 2 && f >= 675 && f <= 681) k |= KEY_DOWN;
        for (size_t i = 0; i < sizeof(boot)/sizeof(boot[0]); i++)
            if (f >= boot[i].s && f <= boot[i].e) k |= boot[i].k;
        core->setKeys(core, k);
        core->runFrame(core);
    }
    core->setKeys(core, 0);

    for (int s = 0; s < 60; s++) {
        if (rd8(core, gPlaySt + 0x0Eu) == 0 && rd16(core, gPlaySt + 0x10u) >= 1 &&
            find_proc(core, proc_array, player_phase_scr) != 0) break;
        step(core, KEY_A, 5);
        step(core, 0, 65);
    }
    step(core, 0, 20);

    /* Fast-clear CH-00: disable combat anims (animationType=1 at gPlaySt+0x42 bits 1..2),
     * isolate Boss Raider at 1 HP, kill in 1 hit, then skip ending & CH-01 Prep to Turn 1. */
    wr8(core, gPlaySt + 0x42u, (rd8(core, gPlaySt + 0x42u) & ~0x06u) | 0x02u);
    int boss_x = -1, boss_y = -1;
    uint32_t map_rows = rd32(core, bm_map_unit);
    for (int i = 0; i < 50; i++) {
        uint32_t u = unit_red + (uint32_t)(i * 0x48);
        uint32_t pchar = rd32(core, u);
        if (pchar == 0) continue;
        uint8_t ux = rd8(core, u + 0x10u);
        uint8_t uy = rd8(core, u + 0x11u);
        if (rd8(core, pchar + 4u) == 0x68) {
            boss_x = ux; boss_y = uy;
            wr8(core, u + 0x13u, 1);
        } else {
            wr8(core, rd32(core, map_rows + (uint32_t)(uy * 4)) + ux, 0);
            wr32(core, u + 0x0Cu, rd32(core, u + 0x0Cu) | 0x05u);
        }
    }
    if (boss_x < 0) return 10;
    wr8(core, unit_blue + 0x14u, 30);
    wr8(core, unit_blue + 0x15u, 30);
    place_amelia(core, unit_blue, bm_map_unit, boss_x, boss_y + 2);
    move_cursor_to(core, gBmSt, boss_x, boss_y + 2);
    step(core, KEY_A, 4); step(core, 0, 18);
    step(core, KEY_UP, 4); step(core, 0, 18);
    step(core, KEY_A, 4); step(core, 0, 20);
    step(core, KEY_A, 4); step(core, 0, 20);
    step(core, KEY_A, 4); step(core, 0, 20);
    step(core, KEY_A, 4);

    /* Advance through CH-00 ending, Save prompt (B/A), CH-01 opening, and CH-01 Prep into Turn 1. */
    int ch01_ready = 0;
    for (int s = 0; s < 420; s++) {
        uint8_t ch = rd8(core, gPlaySt + 0x0Eu);
        uint16_t turn = rd16(core, gPlaySt + 0x10u);
        uint8_t bits = rd8(core, gPlaySt + 0x14u);
        if (ch == 1 && (bits & 0x10u) == 0 && turn >= 1 &&
            find_proc(core, proc_array, player_phase_scr) != 0) {
            ch01_ready = 1;
            break;
        }
        /* In Prep screen (bits & 0x10), START starts battle; on Save/dialogs alternate START/A/B. */
        if (ch == 1 && (bits & 0x10u) != 0) {
            step(core, KEY_START, 4); step(core, 0, 35);
            step(core, KEY_A, 4); step(core, 0, 45);
        } else {
            step(core, (s % 2 == 0) ? KEY_START : KEY_A, 4);
            step(core, 0, 35);
        }
    }
    if (!ch01_ready) {
        fprintf(stderr, "ch01_not_ready: ch=%u turn=%u bits=0x%02X pp=0x%08X\n",
                (unsigned)rd8(core, gPlaySt + 0x0Eu),
                (unsigned)rd16(core, gPlaySt + 0x10u),
                (unsigned)rd8(core, gPlaySt + 0x14u),
                (unsigned)find_proc(core, proc_array, player_phase_scr));
        return 11;
    }
    step(core, 0, 20);

    /* Set FASTEST / INSTANT text speed in config (PlaySt_OptionBits.textSpeed is bits 5..6 of gPlaySt+0x40). */
    wr8(core, gPlaySt + 0x40u, (rd8(core, gPlaySt + 0x40u) & ~0x60u) | 0x60u);
    uint8_t text_speed_cfg = (rd8(core, gPlaySt + 0x40u) >> 5) & 3u;
    uint8_t rom_locale_id = rd8(core, cur_locale_addr);
    uint8_t rom_locale_valid = rd8(core, cur_locale_valid_addr);
    uint32_t gold_initial = rd32(core, gPlaySt + 0x08u);

    /* 1. CH-01 Village 1 (5,4): must show SCN-CH01-VISIT-V1 talk then PopupScr_GotGold(1000). */
    place_amelia(core, unit_blue, bm_map_unit, 5, 5);
    move_cursor_to(core, gBmSt, 5, 5);
    step(core, KEY_A, 4); step(core, 0, 18);
    step(core, KEY_UP, 4); step(core, 0, 18);
    step(core, KEY_A, 4); step(core, 0, 22); /* opens Unit Menu with Visit at top */
    step(core, KEY_A, 4);                   /* selects Visit */

    int v1_talk_seen = 0, v1_popup_seen = 0;
    uint32_t v1_popup_def = 0, v1_popup_num = 0;
    for (int f = 0; f < 900; f++) {
        step(core, 0, 1);
        if (find_proc(core, proc_array, talk_scr) != 0) {
            v1_talk_seen = 1;
            if (find_proc(core, proc_array, wait_input_scr) != 0) {
                step(core, KEY_A, 3);
                step(core, 0, 10);
            }
        }
        uint32_t pp = find_proc(core, proc_array, popup_scr);
        if (pp != 0) {
            v1_popup_seen = 1;
            v1_popup_def = rd32(core, pp + 0x2Cu);
            v1_popup_num = rd32(core, gPopupNumber);
        }
        if (v1_popup_seen && find_proc(core, proc_array, popup_scr) == 0 &&
            find_proc(core, proc_array, player_phase_scr) != 0)
            break;
    }
    step(core, 0, 50);
    uint32_t gold_after_v1 = rd32(core, gPlaySt + 0x08u);

    /* 2. CH-01 Central House (8,5): must show SCN-CH01-VISIT-HOUSE talk (VillagerOldMan 89 + Active Amelia 25)
     *    BEFORE PopupScr_GotItem(ITEM_LANCE_JAVELIN == 0x1C). Clear slots 3..4 so Amelia always has room. */
    wr16(core, unit_blue + 0x1Eu + 6u, 0);
    wr16(core, unit_blue + 0x1Eu + 8u, 0);
    int jav_before = count_amelia_item(core, unit_blue, 0x1Cu);
    place_amelia(core, unit_blue, bm_map_unit, 8, 6);
    move_cursor_to(core, gBmSt, 8, 6);
    step(core, KEY_A, 4); step(core, 0, 18);
    step(core, KEY_UP, 4); step(core, 0, 18);
    step(core, KEY_A, 4); step(core, 0, 22);
    step(core, KEY_A, 4);

    int house_talk_before_popup = 0, house_saw_villager = 0, house_saw_amelia = 0;
    int house_popup_seen = 0;
    int house_win0_valid = 0, house_win0_left = -1, house_win0_right = -1;
    int house_bg0_ink_pixels = 0, house_bg0_page1_ink_pixels = -1, house_bg0_zeroed_neg_ctrl_pixels = -1, house_bg0_restored_ink_pixels = -1;
    uint32_t house_popup_def = 0;
    uint16_t house_popup_item = 0;
    for (int f = 0; f < 1600; f++) {
        step(core, 0, 1);
        if (find_proc(core, proc_array, talk_scr) != 0) {
            if (!house_popup_seen) house_talk_before_popup = 1;
            for (int slot = 0; slot < 4; slot++) {
                uint32_t fp = rd32(core, gFaces + (uint32_t)(slot * 4));
                if (fp != 0) {
                    uint16_t fid = rd16(core, fp + 0x3Eu);
                    if (fid == 89) house_saw_villager = 1;
                    if (fid == 25) house_saw_amelia = 1;
                }
            }
            if (find_proc(core, proc_array, wait_input_scr) != 0) {
                /* Decode actual 4bpp BG0 VRAM glyph pixels inside the live WIN0 box
                 * (gLCDControlBuffer+0x2C: win0_right, +0x2D: win0_left, +0x30: win0_bottom, +0x31: win0_top),
                 * plus a live negative control clearing VRAM glyph bytes while keeping tilemap & WIN0 intact (#665). */
                uint8_t wr = rd8(core, lcd_ctrl_addr + 0x2Cu);
                uint8_t wl = rd8(core, lcd_ctrl_addr + 0x2Du);
                uint8_t wb = rd8(core, lcd_ctrl_addr + 0x30u);
                uint8_t wt = rd8(core, lcd_ctrl_addr + 0x31u);
                if (house_saw_villager && !house_saw_amelia) {
                    house_win0_left = (int)wl;
                    house_win0_right = (int)wr;
                    if (wl >= 16 && wr <= 224 && wl < wr && wt < wb) {
                        house_win0_valid = 1;
                        int ink = count_bg0_win0_glyph_ink_pixels(
                            core, lcd_ctrl_addr, bg0_tm_addr, wl, wr, wt, wb, 0, NULL, NULL, NULL, 0);
                        if (ink > house_bg0_ink_pixels)
                            house_bg0_ink_pixels = ink;
                        if (house_bg0_zeroed_neg_ctrl_pixels < 0 && ink > 0) {
                            static uint16_t backup_buf[256 * 16];
                            static uint32_t backup_addrs[256];
                            int backup_cnt = 0;
                            house_bg0_page1_ink_pixels = ink;
                            count_bg0_win0_glyph_ink_pixels(
                                core, lcd_ctrl_addr, bg0_tm_addr, wl, wr, wt, wb, 1,
                                backup_buf, backup_addrs, &backup_cnt, 256);
                            house_bg0_zeroed_neg_ctrl_pixels = count_bg0_win0_glyph_ink_pixels(
                                core, lcd_ctrl_addr, bg0_tm_addr, wl, wr, wt, wb, 0, NULL, NULL, NULL, 0);
                            for (int k = 0; k < backup_cnt; k++) {
                                for (int h = 0; h < 16; h++)
                                    core->busWrite16(core, backup_addrs[k] + (uint32_t)(h * 2), backup_buf[k * 16 + h]);
                            }
                            house_bg0_restored_ink_pixels = count_bg0_win0_glyph_ink_pixels(
                                core, lcd_ctrl_addr, bg0_tm_addr, wl, wr, wt, wb, 0, NULL, NULL, NULL, 0);
                        }
                    }
                }
                step(core, KEY_A, 3);
                step(core, 0, 10);
            }
        }
        uint32_t pp = find_proc(core, proc_array, popup_scr);
        if (pp != 0) {
            house_popup_seen = 1;
            house_popup_def = rd32(core, pp + 0x2Cu);
            house_popup_item = rd16(core, gPopupItem);
        }
        if (house_popup_seen && find_proc(core, proc_array, popup_scr) == 0 &&
            find_proc(core, proc_array, talk_scr) == 0 &&
            find_proc(core, proc_array, player_phase_scr) != 0)
            break;
    }
    step(core, 0, 50);
    int jav_after = count_amelia_item(core, unit_blue, 0x1Cu);

    /* 3. CH-01 Village 2 (11,7) at INSTANT text speed (textSpeed==3):
     *    SCN-CH01-TALK-REVA -> UI-NOTICE-SCN-CH01-TALK-REVA MUST STAY OPEN waiting for A
     *    for 120 full idle frames (2.0s), then on KEY_A close and show PopupScr_GotGold(500)! */
    int reva_before = find_blue_char(core, unit_blue, 0x07u); /* CHARACTER_ROSS == GRADO_CHAR_REVA */
    place_amelia(core, unit_blue, bm_map_unit, 11, 8);
    move_cursor_to(core, gBmSt, 11, 8);
    step(core, KEY_A, 4); step(core, 0, 18);
    step(core, KEY_UP, 4); step(core, 0, 18);
    step(core, KEY_A, 4); step(core, 0, 22);
    step(core, KEY_A, 4);

    int v2_talk_seen = 0, reva_box_appeared = 0;
    for (int f = 0; f < 1400; f++) {
        step(core, 0, 1);
        if (find_proc(core, proc_array, talk_scr) != 0) {
            v2_talk_seen = 1;
            if (find_proc(core, proc_array, wait_input_scr) != 0) {
                step(core, KEY_A, 3);
                step(core, 0, 10);
            }
        } else if (v2_talk_seen && find_proc(core, proc_array, box_scr) != 0) {
            reva_box_appeared = 1;
            break;
        }
    }
    /* Hold ZERO keys for 120 frames (2 full seconds) at INSTANT text speed! */
    step(core, 0, 120);
    int reva_box_still_open_after_120f = (find_proc(core, proc_array, box_scr) != 0) ? 1 : 0;
    uint32_t reva_draw_proc = find_proc(core, proc_array, box_draw_scr);
    int reva_box_draw_delay = reva_draw_proc ? (int)(int16_t)rd16(core, reva_draw_proc + 0x4Cu) : -1;
    int reva_box_draw_chars = reva_draw_proc ? (int)(int16_t)rd16(core, reva_draw_proc + 0x4Eu) : -1;
    int reva_wait_input_after_120f = (find_proc(core, proc_array, wait_input_scr) != 0) ? 1 : 0;
    int v2_popup_premature = (find_proc(core, proc_array, popup_scr) != 0) ? 1 : 0;
    uint32_t gold_while_notice_open = rd32(core, gPlaySt + 0x08u);

    /* Now press A once to dismiss Reva's join notice and observe PopupScr_GotGold(500). */
    step(core, KEY_A, 4);
    int v2_popup_seen = 0;
    uint32_t v2_popup_def = 0, v2_popup_num = 0;
    for (int f = 0; f < 600; f++) {
        step(core, 0, 1);
        uint32_t pp = find_proc(core, proc_array, popup_scr);
        if (pp != 0) {
            v2_popup_seen = 1;
            v2_popup_def = rd32(core, pp + 0x2Cu);
            v2_popup_num = rd32(core, gPopupNumber);
        }
        if (v2_popup_seen && find_proc(core, proc_array, popup_scr) == 0 &&
            find_proc(core, proc_array, player_phase_scr) != 0)
            break;
    }
    step(core, 0, 60);
    uint32_t gold_after_v2 = rd32(core, gPlaySt + 0x08u);
    int reva_after = find_blue_char(core, unit_blue, 0x07u);

    /* 4. CH-01 Residue Omen (SCN-CH01-OMEN-WISPER, #663): locate live X6
     *    (GRADO_CHAR_CH01_RESIDUE_SOLDIER == 0x8A), move Amelia to Manhattan distance 2
     *    and Wait; verify ProcScr_EventDisplayCursor focuses on X6's exact (x,y) BEFORE
     *    SCN-CH01-OMEN-WISPER opens, and gFaces loads FID_Soldier2 (107 == red Grado)
     *    rather than FID_Soldier1 (106 == blue Renais). */
    int x6_x = -1, x6_y = -1;
    for (int i = 0; i < 50; i++) {
        uint32_t u = unit_red + (uint32_t)(i * 0x48u);
        uint32_t pchar = rd32(core, u);
        if (pchar == 0) continue;
        if (rd8(core, pchar + 4u) == 0x8Au && (rd32(core, u + 0x0Cu) & 0x05u) == 0) {
            x6_x = rd8(core, u + 0x10u);
            x6_y = rd8(core, u + 0x11u);
            break;
        }
    }
    int omen_cursor_before_talk = 0, omen_cursor_x = -1, omen_cursor_y = -1;
    int omen_talk_seen = 0, omen_saw_red_soldier = 0, omen_saw_blue_soldier = 0, omen_saw_amelia = 0;
    if (x6_x >= 0 && x6_y >= 0) {
        int tx = x6_x;
        int ty = x6_y + 2;
        place_amelia(core, unit_blue, bm_map_unit, tx, ty);
        move_cursor_to(core, gBmSt, tx, ty);
        step(core, 0, 20);
        step(core, KEY_A, 4); step(core, 0, 22); /* select Amelia at (13,7), dist 2 from X6 (13,5) */
        step(core, KEY_A, 4); step(core, 0, 26); /* open Unit Menu in place ([Item, Wait]) */
        step(core, KEY_UP, 4); step(core, 0, 18); /* wrap to bottom menu item: Wait */
        step(core, KEY_A, 4);
        for (int f = 0; f < 1000; f++) {
            step(core, 0, 1);
            uint32_t cp = find_proc(core, proc_array, event_cursor_scr);
            if (cp != 0 && !omen_talk_seen) {
                omen_cursor_before_talk = 1;
                omen_cursor_x = (int)(int16_t)rd16(core, cp + 0x64u);
                omen_cursor_y = (int)(int16_t)rd16(core, cp + 0x66u);
            }
            if (find_proc(core, proc_array, talk_scr) != 0) {
                omen_talk_seen = 1;
                for (int slot = 0; slot < 4; slot++) {
                    uint32_t fp = rd32(core, gFaces + (uint32_t)(slot * 4));
                    if (fp != 0) {
                        uint16_t fid = rd16(core, fp + 0x3Eu);
                        if (fid == 107) omen_saw_red_soldier = 1;
                        if (fid == 106) omen_saw_blue_soldier = 1;
                        if (fid == 25) omen_saw_amelia = 1;
                    }
                }
                if (find_proc(core, proc_array, wait_input_scr) != 0) {
                    step(core, KEY_A, 3);
                    step(core, 0, 10);
                }
            }
            if (omen_talk_seen && find_proc(core, proc_array, talk_scr) == 0 &&
                find_proc(core, proc_array, player_phase_scr) != 0)
                break;
        }
    }

    printf("{\"locale_downs\": %d, \"rom_locale_id\": %u, \"rom_locale_valid\": %u, \"text_speed_cfg\": %u, "
           "\"gold_initial\": %u, \"gold_after_v1\": %u, \"gold_while_notice_open\": %u, \"gold_after_v2\": %u, "
           "\"v1_talk_seen\": %d, \"v1_popup_seen\": %d, \"v1_popup_is_gold\": %d, \"v1_popup_num\": %u, "
           "\"house_talk_before_popup\": %d, \"house_saw_villager\": %d, \"house_saw_amelia\": %d, "
           "\"house_win0_valid\": %d, \"house_win0_left\": %d, \"house_win0_right\": %d, "
           "\"house_bg0_ink_pixels\": %d, \"house_bg0_page1_ink_pixels\": %d, \"house_bg0_zeroed_neg_ctrl_pixels\": %d, \"house_bg0_restored_ink_pixels\": %d, "
           "\"house_popup_seen\": %d, \"house_popup_is_item\": %d, \"house_popup_item\": %u, "
           "\"jav_before\": %d, \"jav_after\": %d, "
           "\"v2_talk_seen\": %d, \"reva_box_appeared\": %d, "
           "\"reva_box_still_open_after_120f\": %d, \"reva_box_draw_delay\": %d, \"reva_box_draw_chars\": %d, "
           "\"reva_wait_input_after_120f\": %d, "
           "\"v2_popup_premature\": %d, \"v2_popup_seen\": %d, \"v2_popup_is_gold\": %d, \"v2_popup_num\": %u, "
           "\"reva_before\": %d, \"reva_after\": %d, "
           "\"x6_x\": %d, \"x6_y\": %d, \"omen_cursor_before_talk\": %d, \"omen_cursor_x\": %d, \"omen_cursor_y\": %d, "
           "\"omen_talk_seen\": %d, \"omen_saw_red_soldier\": %d, \"omen_saw_blue_soldier\": %d, \"omen_saw_amelia\": %d}\n",
           locale_downs, (unsigned)rom_locale_id, (unsigned)rom_locale_valid, (unsigned)text_speed_cfg,
           gold_initial, gold_after_v1, gold_while_notice_open, gold_after_v2,
           v1_talk_seen, v1_popup_seen, (v1_popup_def == popup_got_gold) ? 1 : 0, v1_popup_num,
           house_talk_before_popup, house_saw_villager, house_saw_amelia,
           house_win0_valid, house_win0_left, house_win0_right,
           house_bg0_ink_pixels, house_bg0_page1_ink_pixels, house_bg0_zeroed_neg_ctrl_pixels, house_bg0_restored_ink_pixels,
           house_popup_seen, (house_popup_def == popup_got_item) ? 1 : 0, (unsigned)house_popup_item,
           jav_before, jav_after,
           v2_talk_seen, reva_box_appeared,
           reva_box_still_open_after_120f, reva_box_draw_delay, reva_box_draw_chars,
           reva_wait_input_after_120f,
           v2_popup_premature, v2_popup_seen, (v2_popup_def == popup_got_gold) ? 1 : 0, v2_popup_num,
           reva_before, reva_after,
           x6_x, x6_y, omen_cursor_before_talk, omen_cursor_x, omen_cursor_y,
           omen_talk_seen, omen_saw_red_soldier, omen_saw_blue_soldier, omen_saw_amelia);
    core->deinit(core);
    return 0;
}
"""


class GradoNarrativeLiveCh01RewardTests(unittest.TestCase):
    """Live headless libmGBA verification of CH-01 gold popups, house scene, and Reva notice [A] wait (#657)."""

    def test_ch01_gold_popups_house_scene_and_reva_notice_instant_speed_wait_all_locales(self):
        require_live = os.environ.get("GRADO_REQUIRE_LIVE_ROM", "0") == "1"
        if not _DEFAULT_PRIMARY_ROM.is_file() or not _DEFAULT_PRIMARY_ELF.is_file():
            if require_live:
                self.fail(
                    f"GRADO_REQUIRE_LIVE_ROM=1 but primary ROM/ELF missing: {_DEFAULT_PRIMARY_ROM}"
                )
            self.skipTest("primary Restoration of Grado release ROM/ELF not built")
        if shutil.which("gcc") is None or shutil.which("arm-none-eabi-nm") is None:
            if require_live:
                self.fail("gcc and arm-none-eabi-nm are required for live CH-01 reward probe")
            self.skipTest("gcc or arm-none-eabi-nm unavailable")

        nm_out = subprocess.check_output(
            ["arm-none-eabi-nm", str(_DEFAULT_PRIMARY_ELF)],
            text=True,
        )
        syms: dict[str, int] = {}
        for line in nm_out.splitlines():
            parts = line.split()
            if len(parts) == 3:
                syms[parts[2]] = int(parts[0], 16)
        required = (
            "sProcArray",
            "gPlaySt",
            "gBmSt",
            "gProcScr_PlayerPhase",
            "gProcScr_Talk",
            "gProcScr_BoxDialogue",
            "ProcScr_BoxDialogueDrawTextExt",
            "gProcScr_TalkWaitForInput",
            "ProcScr_Popup",
            "PopupScr_GotGold",
            "PopupScr_GotItem",
            "gPopupNumber",
            "gPopupItem",
            "gUnitArrayBlue",
            "gUnitArrayRed",
            "gBmMapUnit",
            "gFaces",
            "sCurrentLocale",
            "sCurrentLocaleValid",
            "gLCDControlBuffer",
            "gBG0TilemapBuffer",
            "ProcScr_EventDisplayCursor",
        )
        for sym in required:
            self.assertIn(sym, syms, f"missing ELF symbol {sym}")

        work_root = ROOT / "build"
        work_root.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=work_root, prefix="grado-ch01-reward-mgba-") as td_s:
            td = Path(td_s)
            src_c = td / "ch01_reward_probe.c"
            exe = td / "ch01_reward_probe"
            src_c.write_text(_LIVE_CH01_REWARD_UX_LIBMGBA_PROBE_C, encoding="utf-8")
            cc = subprocess.run(
                ["gcc", "-O2", str(src_c), "-lmgba", "-o", str(exe)],
                cwd=ROOT,
                capture_output=True,
                text=True,
                check=False,
            )
            if cc.returncode != 0:
                if require_live:
                    self.fail(f"failed to compile libmGBA CH-01 reward probe:\n{cc.stderr}")
                self.skipTest(f"libmGBA unavailable: {cc.stderr.strip()}")

            for locale_name, locale_downs, expected_locale_id in (
                ("en", 0, 0),
                ("ja", 1, 1),
                ("zh-Hans", 2, 2),
            ):
                with self.subTest(locale=locale_name):
                    res = subprocess.run(
                        [
                            str(exe),
                            str(_DEFAULT_PRIMARY_ROM),
                            *(hex(syms[s]) for s in required),
                            str(locale_downs),
                        ],
                        cwd=ROOT,
                        capture_output=True,
                        text=True,
                        check=False,
                    )
                    self.assertEqual(
                        res.returncode,
                        0,
                        f"{locale_name} probe failed (rc={res.returncode}):\n{res.stderr}\n{res.stdout}",
                    )
                    rep = json.loads(res.stdout)
                    dbg = f"{locale_name}: {rep}"
                    self.assertEqual(rep["rom_locale_valid"], 1, dbg)
                    self.assertEqual(rep["rom_locale_id"], expected_locale_id, dbg)
                    self.assertEqual(rep["text_speed_cfg"], 3, dbg)
                    # 1. Village 1: talk + Got 1000 gold popup + exact +1000G delta.
                    self.assertEqual(rep["v1_talk_seen"], 1, dbg)
                    self.assertEqual(rep["v1_popup_seen"], 1, dbg)
                    self.assertEqual(rep["v1_popup_is_gold"], 1, dbg)
                    self.assertEqual(rep["v1_popup_num"], 1000, dbg)
                    self.assertEqual(rep["gold_after_v1"], rep["gold_initial"] + 1000, dbg)
                    # 2. Central House: VillagerOldMan + Active Amelia talk BEFORE Got Javelin popup,
                    #    with valid on-screen WIN0H (16 <= left < right <= 224), non-blank decoded
                    #    4bpp BG0 VRAM glyph pixels inside WIN0, and zeroed-VRAM negative control (#665).
                    self.assertEqual(rep["house_talk_before_popup"], 1, dbg)
                    self.assertEqual(rep["house_saw_villager"], 1, dbg)
                    self.assertEqual(rep["house_saw_amelia"], 1, dbg)
                    self.assertEqual(rep["house_win0_valid"], 1, dbg)
                    self.assertGreater(rep["house_bg0_ink_pixels"], 100, dbg)
                    self.assertGreater(rep["house_bg0_page1_ink_pixels"], 100, dbg)
                    self.assertEqual(rep["house_bg0_zeroed_neg_ctrl_pixels"], 0, dbg)
                    self.assertEqual(rep["house_bg0_restored_ink_pixels"], rep["house_bg0_page1_ink_pixels"], dbg)
                    self.assertEqual(rep["house_popup_seen"], 1, dbg)
                    self.assertEqual(rep["house_popup_is_item"], 1, dbg)
                    self.assertEqual(rep["house_popup_item"], 0x1C, dbg)
                    self.assertEqual(rep["jav_after"], rep["jav_before"] + 1, dbg)
                    # 3. Village 2 at INSTANT text speed (delay=0, 128 chars/frame): Reva join notice holds
                    #    open for 120 idle frames waiting in gProcScr_TalkWaitForInput, then A closes it
                    #    and triggers Got 500 gold!
                    self.assertEqual(rep["v2_talk_seen"], 1, dbg)
                    self.assertEqual(rep["reva_box_appeared"], 1, dbg)
                    self.assertEqual(rep["reva_box_still_open_after_120f"], 1, dbg)
                    self.assertEqual(rep["reva_box_draw_delay"], 0, dbg)
                    self.assertEqual(rep["reva_box_draw_chars"], 0x80, dbg)
                    self.assertEqual(rep["reva_wait_input_after_120f"], 1, dbg)
                    self.assertEqual(rep["v2_popup_premature"], 0, dbg)
                    self.assertEqual(rep["gold_while_notice_open"], rep["gold_after_v1"], dbg)
                    self.assertEqual(rep["v2_popup_seen"], 1, dbg)
                    self.assertEqual(rep["v2_popup_is_gold"], 1, dbg)
                    self.assertEqual(rep["v2_popup_num"], 500, dbg)
                    self.assertEqual(rep["gold_after_v2"], rep["gold_after_v1"] + 500, dbg)
                    self.assertEqual(rep["reva_before"], 0, dbg)
                    self.assertEqual(rep["reva_after"], 1, dbg)
                    # 4. CH-01 Residue Omen (#663): CUMO_CHAR focuses on X6 BEFORE talk opens, and
                    #    gFaces loads red Grado soldier FID_Soldier2 (107), never blue FID_Soldier1 (106).
                    self.assertEqual(rep["omen_cursor_before_talk"], 1, dbg)
                    self.assertEqual(rep["omen_cursor_x"], rep["x6_x"], dbg)
                    self.assertEqual(rep["omen_cursor_y"], rep["x6_y"], dbg)
                    self.assertEqual(rep["omen_talk_seen"], 1, dbg)
                    self.assertEqual(rep["omen_saw_red_soldier"], 1, dbg)
                    self.assertEqual(rep["omen_saw_blue_soldier"], 0, dbg)
                    self.assertEqual(rep["omen_saw_amelia"], 1, dbg)


if __name__ == "__main__":
    unittest.main()
