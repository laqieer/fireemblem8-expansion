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
        self.assertEqual(info["target_count"], 1010)
        self.assertEqual(info["segment_count"], 1009)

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
                files_a["texts"], GRADO_TEXT_DIR / "textdefs.txt", target_count=1010
            )
            ret_entries = load_english_source_entries(
                ret_files["texts"], GRADO_TEXT_DIR / "textdefs.txt", target_count=1010
            )
            self.assertEqual(len(ret_entries), 1010)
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
            self.assertIn("#define MSG_COUNT 0x03F2", ret_hdr)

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
            self.assertEqual(len(parsed_msgs), 1010)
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
            self.assertEqual(en_report["target_count"], 1010)
            self.assertEqual(en_report["reference_admission"]["event_message_count"], 352)
            self.assertEqual(en_report["reference_admission"]["event_continuation_target_count"], 352)
            self.assertEqual(en_report["reference_admission"]["direct_call_count"], 468)
            self.assertEqual(len(en_report["reference_admission"]["character_name_targets"]), 48)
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
            self.assertEqual(build.target_count, 1010)
            self.assertEqual([b.locale for b in build.locales], ["ja", "zh-Hans"])
            for bundle in build.locales:
                self.assertEqual(len(bundle.entries), 1010)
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
            self.assertEqual(rep_json["target_count"], 1010)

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
                ("ja_ch02_dais_mismatch", "ja", "UI-OBJ-CH-02", "議事堂を制圧[X]", "CH-02 dais wording"),
                ("zh_amelia_typo", "zh-Hans", "UI-DESC-NPC-ELWIN", "阿米莉亚故乡的村中青年。[X]", "inconsistent translation '阿米莉亚'"),
                ("zh_cormag_drift", "zh-Hans", "UI-DESC-CHAR-FALK", "只愿追随库格归队的[NL]格伦旧部飞龙骑士。[X]", "inconsistent translation '库格'"),
                ("zh_lyon_drift", "zh-Hans", "SCN-CH18X-OPEN-01-TALK", "[OpenMidLeft][LoadFace][FID_Knoll][OpenMidRight][LoadFace][FID_Amelia]克诺鲁：记住，这只是里昂愿望的残响，[NL]并非活着的灵魂。[A][NL][OpenMidRight]阿米莉娅：即便如此……我们仍可以用[NL]活下去的方式回应这份记忆。[A][X]", "inconsistent translation '里昂'"),
                ("zh_baldric_drift", "zh-Hans", "SCN-CH13-BATTLE-BALDRIC-OTHER", "[OpenMidRight][LoadFace][FID_GradoBaldric]巴尔德里克：绝不投降！[A][X]", "inconsistent translation '巴尔德里克'"),
                ("zh_returning_char_drift", "zh-Hans", "SCN-CH06-CHOICE-RENAIS.PROMPT_NO_FRANZ", "驿站已经守住，但弗兰兹[NL]倒在了护送途中。[A][X]", "inconsistent translation '弗兰兹'"),
                ("zh_item_drift", "zh-Hans", "SCN-CH12-CHEST-SEAL", "从东北侧宝箱取得大师之证。[A][X]", "inconsistent translation '大师之证'"),
                ("ja_reva_drift", "ja", "UI-NOTICE-SCN-CH01-TALK-REVA", "レヴァが仲間になった。[X]", "inconsistent translation 'レヴァ'"),
                ("ja_roderich_drift", "ja", "SCN-CH17-END-01", "五将の幻影は霧散した。[NL]ロデリヒは制憲議場へ向かう。[A][X]", "inconsistent translation 'ロデリヒ'"),
                ("ja_baldric_drift", "ja", "SCN-CH13-BATTLE-BALDRIC-OTHER", "[OpenMidRight][LoadFace][FID_GradoBaldric]バルドリック：降伏などせぬ！[A][X]", "inconsistent translation 'バルドリック'"),
                ("ja_saleh_drift", "ja", "SCN-CH12-OPEN-01.TALK", "[OpenMidLeft][LoadFace][FID_Knoll]サレハとユアンも裂け目の調査に[NL]駆けつけてくれたか。[A][OpenRight][LoadFace][FID_Saleh]あの影はリオン王子ではない。[NL]本体を討ち、召喚を断つのだ！[A][X]", "inconsistent translation 'サレハ'"),
            ]
            for case_name, loc, seg_id, bad_val, expected_re in negative_cases:
                case_dir = _copy_text_dir(work / case_name)
                cpath = case_dir / f"catalog.{loc}.json"
                cdoc = json.loads(cpath.read_text(encoding="utf-8"))
                cdoc["strings"][seg_id] = bad_val
                cpath.write_text(json.dumps(cdoc, ensure_ascii=False), encoding="utf-8")
                with self.assertRaisesRegex(self.adapter.GradoNarrativeError, expected_re, msg=case_name):
                    self.adapter.validate_grado_bindings(case_dir, repo_root=ROOT)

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


if __name__ == "__main__":
    unittest.main()
