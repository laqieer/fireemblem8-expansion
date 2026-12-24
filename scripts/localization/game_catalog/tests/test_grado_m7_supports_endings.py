"""Regression tests for Restoration of Grado M7 (#335 / TC-GRADO-M7-001)."""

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
    mod = importlib.util.module_from_spec(spec)
    assert spec is not None and spec.loader is not None
    spec.loader.exec_module(mod)
    return mod


def _load_m7_verifier():
    return _load_module(
        "verify_m7_slice",
        "examples/restoration-of-grado/m7/verify_m7_slice.py",
    )


def _eval_make_profile_vars(project: str, profile: str = "") -> dict[str, str]:
    marker = "M7_PROF_JSON="
    cmd = [
        "make", "--no-print-directory", "-s", "NODEP=1", "MODERN_DRY_RUN=1",
        f"FE8_PROJECT={project}",
        "--eval",
        (
            "print-grado-m7-profile:; "
            '@P_REPLACE="$(FE8_PROJECT_REPLACE)" '
            'P_INHERIT="$(FE8_PROJECT_INHERIT)" '
            'P_SUPPORTS="$(FE8_PROJECT_SOURCE_supports)" '
            'P_CHAPTERBUNDLE="$(FE8_PROJECT_SOURCE_chapterbundle)" '
            'P_CODE_REPL="$(FE8_PROJECT_CODE_REPLACEMENTS)" '
            "python3 -c 'import json,os; "
            f'print("{marker}" + json.dumps({{'
            '"replace": os.environ["P_REPLACE"].split(), '
            '"inherit": os.environ["P_INHERIT"].split(), '
            '"supports": os.environ["P_SUPPORTS"], '
            '"chapterbundle": os.environ["P_CHAPTERBUNDLE"], '
            '"code_replacements": os.environ["P_CODE_REPL"].split()'
            "}))'"
        ),
        "print-grado-m7-profile",
    ]
    if profile:
        cmd.append(f"FE8_PROJECT_PROFILE={profile}")
    cp = subprocess.run(cmd, cwd=REPO_ROOT, capture_output=True, text=True, check=True)
    for line in cp.stdout.splitlines():
        if line.startswith(marker):
            return json.loads(line[len(marker):])
    raise AssertionError(f"missing {marker} in make output:\n{cp.stdout}\n{cp.stderr}")


def _stage_emitter_copy(dest_root: pathlib.Path) -> pathlib.Path:
    (dest_root / "graphics/fonts").mkdir(parents=True)
    (dest_root / "graphics/fonts/grado").symlink_to(REPO_ROOT / "graphics/fonts/grado")
    text_dst = dest_root / "examples/restoration-of-grado/text"
    shutil.copytree(REPO_ROOT / "examples/restoration-of-grado/text", text_dst)
    prov_dst = dest_root / "examples/restoration-of-grado/providers"
    prov_dst.mkdir(parents=True)
    shutil.copy2(
        REPO_ROOT / "examples/restoration-of-grado/providers/grado_support_tables.inc",
        prov_dst / "grado_support_tables.inc",
    )
    return text_dst


class GradoM7SupportsEndingsTests(unittest.TestCase):
    def test_m7_support_graph_26_owners_44_reciprocal_pairs(self) -> None:
        mod = _load_m7_verifier()
        res = mod.check_support_graph(REPO_ROOT)
        self.assertEqual(res["owners"], 26)
        self.assertEqual(res["reciprocal_pairs"], 44)
        self.assertEqual(res["directed_edges"], 88)
        self.assertEqual(res["stale_links"], 0)

    def test_m7_policy_and_reserved_exclusions(self) -> None:
        mod = _load_m7_verifier()
        res = mod.check_support_policy_and_reserved(REPO_ROOT)
        self.assertEqual(res["reserved_verified"], 7)
        self.assertEqual(res["romantic_only"], ["SUP-033"])
        self.assertEqual(res["conversations"], 132)
        self.assertEqual(res["paired_endings"], 44)
        self.assertEqual(res["paired_ending_variants"], 7)
        self.assertEqual(res["solo_endings"], 26)
        self.assertEqual(res["solo_ending_state_variants"], 24)
        self.assertEqual(res["solo_ending_dead_epitaphs"], 21)

    def test_m7_trilingual_support_textbox_render_probes(self) -> None:
        mod = _load_m7_verifier()
        res = mod.check_support_textbox(REPO_ROOT)
        self.assertGreaterEqual(res["probed_records"], 2421)
        self.assertLessEqual(res["max_measured_px"], 240)

    def test_m7_native_c_support_and_paired_ending_controls(self) -> None:
        mod = _load_m7_verifier()
        res = mod.check_native_tests(REPO_ROOT)
        self.assertGreaterEqual(res["native_output_lines"], 9)

    def test_m7_check_rom_symbols_fails_closed_when_primary_elf_missing(self) -> None:
        from unittest import mock

        mod = _load_m7_verifier()
        build_dir = REPO_ROOT / "build"
        build_dir.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="grado-m7-missing-elf-", dir=build_dir) as tmp:
            missing_root = pathlib.Path(tmp)
            with self.assertRaisesRegex(
                RuntimeError,
                r"make FE8_PROJECT=restoration-of-grado FE8_PROJECT_PROFILE=primary",
            ):
                mod.check_rom_symbols(missing_root)
            with (
                mock.patch.object(mod, "check_support_graph", return_value={"ok": True}),
                mock.patch.object(mod, "check_support_policy_and_reserved", return_value={"ok": True}),
                mock.patch.object(mod, "check_support_textbox", return_value={"ok": True}),
                mock.patch.object(mod, "check_native_tests", return_value={"ok": True}),
                self.assertRaisesRegex(
                    RuntimeError,
                    r"make FE8_PROJECT=restoration-of-grado FE8_PROJECT_PROFILE=primary",
                ),
            ):
                mod.check_all(missing_root)

    def test_m7_emitter_retired_identity_and_high_water_mark_controls(self) -> None:
        builder = _load_module(
            "build_grado_supports",
            "examples/restoration-of-grado/data/build_grado_supports.py",
        )
        adapter = _load_module(
            "grado_text_adapter",
            "examples/restoration-of-grado/text/adapter.py",
        )
        build_dir = REPO_ROOT / "build"
        build_dir.mkdir(parents=True, exist_ok=True)

        # 1. Retired M7 semantic key must be rejected before writing any output files.
        with tempfile.TemporaryDirectory(prefix="grado-m7-retired-key-", dir=build_dir) as tmp:
            fake_root = pathlib.Path(tmp)
            text_dst = _stage_emitter_copy(fake_root)
            bpath = text_dst / "bindings.json"
            bdoc = json.loads(bpath.read_text(encoding="utf-8"))
            retired_seg = next(s for s in bdoc["segments"] if s["segment_id"] == "SUP-001-C")
            bdoc["segments"] = [s for s in bdoc["segments"] if s["segment_id"] != "SUP-001-C"]
            bdoc["retired_identities"].append({
                "segment_id": "SUP-001-C",
                "msg_id": retired_seg["msg_id"],
                "reason": "negative control: retired M7 segment must never be reactivated",
            })
            bpath.write_text(json.dumps(bdoc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            for loc in ("en", "ja", "zh-Hans"):
                cpath = text_dst / f"catalog.{loc}.json"
                cdoc = json.loads(cpath.read_text(encoding="utf-8"))
                cdoc["strings"].pop("SUP-001-C", None)
                cdoc["segment_count"] = len(cdoc["strings"])
                cpath.write_text(json.dumps(cdoc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

            before_bindings = bpath.read_bytes()
            before_en = (text_dst / "catalog.en.json").read_bytes()
            before_inc = (fake_root / "examples/restoration-of-grado/providers/grado_support_tables.inc").read_bytes()

            with self.assertRaisesRegex(ValueError, "SUP-001-C"):
                builder.emit_m7_catalog_segments(fake_root)

            self.assertEqual(bpath.read_bytes(), before_bindings)
            self.assertEqual((text_dst / "catalog.en.json").read_bytes(), before_en)
            self.assertEqual(
                (fake_root / "examples/restoration-of-grado/providers/grado_support_tables.inc").read_bytes(),
                before_inc,
            )

        # 2. High-water mark target_count is preserved and tombstoned msg_ids are skipped.
        with tempfile.TemporaryDirectory(prefix="grado-m7-tombstone-id-", dir=build_dir) as tmp:
            fake_root = pathlib.Path(tmp)
            text_dst = _stage_emitter_copy(fake_root)
            bpath = text_dst / "bindings.json"
            bdoc = json.loads(bpath.read_text(encoding="utf-8"))

            # Remove the highest-ID M7 segment so max_used drops, then tombstone both
            # its old slot AND the next slot at target_count!
            m7_segs = [s for s in bdoc["segments"] if s["segment_id"].startswith(("SUP-", "END-"))]
            highest_seg = max(m7_segs, key=lambda s: int(s["msg_id"], 16))
            removed_seg_id = highest_seg["segment_id"]
            removed_mid = int(highest_seg["msg_id"], 16)
            orig_target = int(bdoc["target_count"])
            self.assertGreaterEqual(orig_target, removed_mid + 1)

            bdoc["segments"] = [s for s in bdoc["segments"] if s["segment_id"] != removed_seg_id]
            bdoc["retired_identities"].extend([
                {
                    "segment_id": "SCN-TAIL-TOMBSTONE-A",
                    "msg_id": f"0x{removed_mid:04X}",
                    "reason": "retires previous tail slot; high-water target_count must not shrink",
                },
                {
                    "segment_id": "SCN-NEXT-TOMBSTONE-B",
                    "msg_id": f"0x{orig_target:04X}",
                    "reason": "tombstones next candidate ID; allocator must skip it",
                },
            ])
            bpath.write_text(json.dumps(bdoc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            for loc in ("en", "ja", "zh-Hans"):
                cpath = text_dst / f"catalog.{loc}.json"
                cdoc = json.loads(cpath.read_text(encoding="utf-8"))
                cdoc["strings"].pop(removed_seg_id, None)
                cdoc["segment_count"] = len(cdoc["strings"])
                cpath.write_text(json.dumps(cdoc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

            res = builder.emit_m7_catalog_segments(fake_root)
            after_bdoc = json.loads(bpath.read_text(encoding="utf-8"))
            reallocated = next(s for s in after_bdoc["segments"] if s["segment_id"] == removed_seg_id)
            expected_new_mid = orig_target + 1
            self.assertEqual(res["added"], 1)
            self.assertEqual(int(reallocated["msg_id"], 16), expected_new_mid)
            self.assertEqual(after_bdoc["target_count"], expected_new_mid + 1)
            # Re-running idempotently with a trailing retired slot above max_used preserves target_count!
            trailing_tomb = after_bdoc["target_count"]
            after_bdoc["retired_identities"].append({
                "segment_id": "SCN-TRAILING-HIGH-WATER",
                "msg_id": f"0x{trailing_tomb:04X}",
                "reason": "verifies idempotent re-run preserves target_count high-water mark",
            })
            after_bdoc["target_count"] = trailing_tomb + 1
            bpath.write_text(json.dumps(after_bdoc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            res2 = builder.emit_m7_catalog_segments(fake_root)
            self.assertEqual(res2["added"], 0)
            self.assertEqual(res2["target_count"], trailing_tomb + 1)
            final_bdoc = json.loads(bpath.read_text(encoding="utf-8"))
            self.assertEqual(final_bdoc["target_count"], trailing_tomb + 1)
            # And real text/adapter.py accepts the resulting bindings + catalogs!
            validated = adapter.validate_grado_bindings(text_dst, repo_root=REPO_ROOT)
            self.assertEqual(validated["target_count"], trailing_tomb + 1)

    def test_m7_builder_rejects_overflowing_endings_without_dropping_sentences(self) -> None:
        builder = _load_module(
            "build_grado_supports",
            "examples/restoration-of-grado/data/build_grado_supports.py",
        )
        en_w, cjk_w = builder._load_width_tables(REPO_ROOT)

        # 1. Exact previously-overflowing END-PAIR-SUP-015 English sentences (6 lines)
        #    MUST raise ValueError instead of silently dropping "Knowledge has harmed people."
        overflow_sup015 = [
            "Two scholars of lingering echoes.",
            "Knowledge has harmed people.",
            "It can save them too. It depends on who uses it, and how.",
            "Set rules for its use before passing it on.",
            "Until we meet again in Caer Pelyn.",
        ]
        with self.assertRaisesRegex(ValueError, r"6 lines exceeds 5-line card limit"):
            builder._format_ending_card(overflow_sup015, [], "en", 5, en_w, cjk_w)

        # 2. Overflowing Japanese ending (> 5 lines) MUST also fail closed with ValueError.
        overflow_ja = [
            "塩の道を照らす、朝の光の中で。",
            "この道は、これからお前が見回るんだな。",
            "じゃあ、この弓も、もうあんたには向けないよ。",
            "珍しいな。俺を信じてくれる奴なんて。",
            "こっちにあんたがいるなら、ちょくちょく戻ってくるよ。",
            "……辻で会おう。",
        ]
        with self.assertRaisesRegex(ValueError, r"6 lines exceeds 5-line card limit"):
            builder._format_ending_card(overflow_ja, [], "ja", 5, en_w, cjk_w)

        # 3. Single unbreakable token > 192px MUST fail closed with ValueError.
        with self.assertRaisesRegex(ValueError, r"exceeds 192px"):
            builder._format_ending_card(["W" * 40], [], "en", 5, en_w, cjk_w)

        # 4. emit_m7_catalog_segments() MUST reject an overflowing ending in m7_reviewed_corpus.json
        #    before touching bindings.json, catalogs, or grado_support_tables.inc.
        build_dir = REPO_ROOT / "build"
        build_dir.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="grado-m7-ending-overflow-", dir=build_dir) as tmp:
            fake_root = pathlib.Path(tmp)
            text_dst = _stage_emitter_copy(fake_root)
            data_dst = fake_root / "examples/restoration-of-grado/data"
            data_dst.mkdir(parents=True)
            corpus_doc = json.loads(
                (REPO_ROOT / "examples/restoration-of-grado/data/m7_reviewed_corpus.json").read_text(encoding="utf-8")
            )
            for seg in corpus_doc["segments"]:
                if seg["segment_id"] == "END-PAIR-SUP-015":
                    seg["en"] = "Line 1[NL]Line 2[NL]Line 3[NL]Line 4[NL]Line 5[NL]Line 6[X]"
                    break
            builder.write_corpus_file(corpus_doc, data_dst / "m7_reviewed_corpus.json")

            bpath = text_dst / "bindings.json"
            en_path = text_dst / "catalog.en.json"
            inc_path = fake_root / "examples/restoration-of-grado/providers/grado_support_tables.inc"
            before_b = bpath.read_bytes()
            before_en = en_path.read_bytes()
            before_inc = inc_path.read_bytes()

            with self.assertRaisesRegex(ValueError, r"END-PAIR-SUP-015.*6 lines.*5-line"):
                builder.emit_m7_catalog_segments(fake_root)

            self.assertEqual(bpath.read_bytes(), before_b)
            self.assertEqual(en_path.read_bytes(), before_en)
            self.assertEqual(inc_path.read_bytes(), before_inc)

        # 5. Committed corpus retains full semantic parity for END-PAIR-SUP-015 across en/ja/zh-Hans.
        committed = {s["segment_id"]: s for s in builder.load_reviewed_corpus(REPO_ROOT)}
        sup015 = committed["END-PAIR-SUP-015"]
        en_flat = sup015["en"].replace("[NL]", " ")
        self.assertIn("Knowledge has harmed people.", en_flat)
        self.assertIn("It can save them too", en_flat)
        self.assertIn("知識は人を傷つけた", sup015["ja"].replace("[NL]", ""))
        self.assertIn("救うこともできます", sup015["ja"].replace("[NL]", ""))
        self.assertIn("知识害过人", sup015["zh-Hans"].replace("[NL]", ""))
        self.assertIn("也能救人", sup015["zh-Hans"].replace("[NL]", ""))

    def test_m7_reference_profile_negative_control(self) -> None:
        default_prof = _eval_make_profile_vars("default")
        ref_prof = _eval_make_profile_vars("restoration-of-grado", "reference")
        primary_prof = _eval_make_profile_vars("restoration-of-grado", "primary")

        ending_repl = "src/ending_details.c=examples/restoration-of-grado/providers/ending_details.c"
        trigger_repl = "src/data_event_trigger.c=examples/restoration-of-grado/providers/data_event_trigger.c"

        for label, prof in (("default", default_prof), ("reference", ref_prof)):
            with self.subTest(profile=label):
                self.assertIn("supports", prof["inherit"])
                self.assertIn("chapterbundle", prof["inherit"])
                self.assertNotIn("supports", prof["replace"])
                self.assertNotIn("chapterbundle", prof["replace"])
                self.assertEqual(prof["supports"], "")
                self.assertEqual(prof["chapterbundle"], "")
                self.assertFalse(
                    any("providers/ending_details.c" in item for item in prof["code_replacements"]),
                    prof["code_replacements"],
                )
                self.assertFalse(
                    any("providers/data_event_trigger.c" in item for item in prof["code_replacements"]),
                    prof["code_replacements"],
                )

        self.assertIn("supports", primary_prof["replace"])
        self.assertIn("chapterbundle", primary_prof["replace"])
        self.assertNotIn("supports", primary_prof["inherit"])
        self.assertNotIn("chapterbundle", primary_prof["inherit"])
        self.assertEqual(primary_prof["supports"], "examples/restoration-of-grado/data/supports.json")
        self.assertEqual(primary_prof["chapterbundle"], "examples/restoration-of-grado/data/chapterbundle")
        self.assertIn(ending_repl, primary_prof["code_replacements"])
        self.assertIn(trigger_repl, primary_prof["code_replacements"])

    def test_m7_manuscript_import_preserves_legacy_speaker_aliases_and_normalizes_prose(self) -> None:
        builder = _load_module(
            "build_grado_supports",
            "examples/restoration-of-grado/data/build_grado_supports.py",
        )
        en_w, cjk_w = builder._load_width_tables(REPO_ROOT)

        # 1. Both canonical display names and legacy manuscript speaker labels resolve cleanly.
        for label, expected_slug in (
            ("杰斯特", "GERIK"),
            ("杰里克", "GERIK"),
            ("弗朗茨", "FRANZ"),
            ("弗兰兹", "FRANZ"),
            ("梅米", "NEIMI"),
            ("内美", "NEIMI"),
            ("瓦内萨", "VANESSA"),
            ("温妮莎", "VANESSA"),
            ("科曼", "COLM"),
            ("寇尔姆", "COLM"),
            ("特缇斯", "TETHYS"),
            ("蒂蒂丝", "TETHYS"),
            ("玛莉卡", "MARISA"),
            ("玛丽莎", "MARISA"),
            ("塞勒夫", "SALEH"),
            ("萨雷", "SALEH"),
            ("尤恩", "EWAN"),
            ("尤安", "EWAN"),
            ("阿斯雷", "ARTUR"),
            ("亚瑟", "ARTUR"),
            ("多兹拉", "DOZLA"),
            ("德兹拉", "DOZLA"),
        ):
            cond, slug, body = builder._parse_manuscript_line(f"{label}[肖像:正常]：测试对白。")
            self.assertIsNone(cond)
            self.assertEqual(slug, expected_slug)
            self.assertEqual(body, "测试对白。")

        # 2. Converting a support scene authored with legacy speaker labels & prose normalizes to canonical names.
        speakers, payloads = builder._convert_support_scene(
            "FRANZ",
            "NEIMI",
            {
                "en": [
                    "弗兰兹[肖像:正常]：Neimi, we march together.",
                    "内美[肖像:正常]：Franz, I will cover you.",
                ],
                "ja": [
                    "弗兰兹[肖像:正常]：ネイミー、レヴァも一緒だ。",
                    "内美[肖像:正常]：フランツ、バルドリクには負けないよ。",
                ],
                "zh-Hans": [
                    "弗兰兹[肖像:正常]：内美，又是我们同行。",
                    "内美[肖像:正常]：弗兰兹，好久不见。",
                ],
            },
        )
        self.assertEqual(speakers, ["CHAR-FRANZ", "CHAR-NEIMI"])
        self.assertIn("梅米", payloads["zh-Hans"])
        self.assertIn("弗朗茨", payloads["zh-Hans"])
        self.assertNotIn("内美", payloads["zh-Hans"])
        self.assertNotIn("弗兰兹", payloads["zh-Hans"])
        self.assertIn("レーヴァ", payloads["ja"])
        self.assertIn("バルド", payloads["ja"])
        self.assertNotIn("レヴァ", payloads["ja"])
        self.assertNotIn("バルドリク", payloads["ja"])

        # 3. Ending formatter normalizes legacy manuscript hometown/name aliases during --import-design.
        zh_end = builder._format_ending_card(["卡尔佩里恩，后会有期。"], [], "zh-Hans", 5, en_w, cjk_w)
        self.assertEqual(zh_end, "珀卡拉，后会有期。[X]")


if __name__ == "__main__":
    unittest.main()
