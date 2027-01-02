"""Unit and contract tests for Restoration of Grado M0B qualification (#328 / TC-GRADO-M0B-001)."""

from __future__ import annotations

import importlib.util
import json
import shutil
import struct
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[4]
M0B_SCRIPT = ROOT / "examples/restoration-of-grado/m0b/qualify_m0b.py"

EPOCH_ROM_OFFSET = 0x1000


def _load_m0b():
    spec = importlib.util.spec_from_file_location("grado_m0b_qualify", M0B_SCRIPT)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _make_fake_rom_tree(
    base: Path,
    *,
    rom_title: bytes = b"GRADO RESTOR",
    rom_size: int = 32 * 1024 * 1024,
    epoch_by_profile: dict[str, int] | None = None,
) -> dict[str, bytes]:
    elf_bins: dict[str, bytes] = {}
    for prof in ("primary", "en-backup", "ja-backup", "zh-Hans-backup"):
        art = base / "projects/restoration-of-grado" / prof / "release/aapcs"
        art.mkdir(parents=True, exist_ok=True)
        (art / "fireemblem8.elf").write_bytes(b"\x7fELF")
        epoch = (epoch_by_profile or {}).get(prof, 256)
        img = bytearray(0x2000)
        img[0xA0 : 0xA0 + len(rom_title)] = rom_title
        struct.pack_into("<H", img, EPOCH_ROM_OFFSET, epoch)
        elf_bins[prof] = bytes(img)
        rom = art / "fireemblem8.gba"
        with rom.open("wb") as fh:
            fh.write(img)
            fh.write(b"\xff" * (rom_size - len(img)))
    return elf_bins


_REAL_SUBPROCESS_RUN = subprocess.run


def _fake_objcopy_runner(elf_bins: dict[str, bytes], *, corrupt_profile: str | None = None):
    def _run(cmd, **kwargs):
        if isinstance(cmd, (list, tuple)) and cmd and "objcopy" in str(cmd[0]):
            elf_path = Path(cmd[-2])
            out_path = Path(cmd[-1])
            prof = elf_path.parents[2].name
            payload = bytearray(elf_bins[prof])
            if prof == corrupt_profile:
                payload[0x200] ^= 0xFF
            out_path.write_bytes(bytes(payload))
            return subprocess.CompletedProcess(cmd, 0, "", "")
        return _REAL_SUBPROCESS_RUN(cmd, **kwargs)

    return _run


def _fake_verify_rom_header(rom_path, *, expected_size, expected_title, expected_metadata):
    return {
        "metadata": {
            "config_fingerprint": expected_metadata["config_fingerprint"],
            "enabled_locale_mask": expected_metadata["enabled_locale_mask"],
            "default_locale_id": expected_metadata["default_locale_id"],
        }
    }


def _baseline_sections(*, rom_used: int = 19_000_000, ewram_used: int = 260_000, iwram_used: int = 27_800) -> list[dict]:
    return [
        {"name": ".text", "type": "PROGBITS", "addr": 0x08000000, "offset": 0, "size": rom_used, "flags": "AX"},
        {"name": "ewram_data", "type": "NOBITS", "addr": 0x02000000, "offset": 0, "size": ewram_used, "flags": "WA"},
        {"name": "iwram_data", "type": "NOBITS", "addr": 0x03000000, "offset": 0, "size": iwram_used, "flags": "WA"},
    ]


def _baseline_symbols(
    prof: str,
    *,
    msg_count: int = 4478,
    floating_end: int = 0x08B80000,
    locale_end: int | None = None,
) -> dict[str, tuple[int, int]]:
    syms: dict[str, tuple[int, int]] = {
        "__floating_end": (floating_end, 0),
        "gPlaySt": (0x0202BCF0, 76),
        "gUnitArrayBlue": (0x0202BE4C, 4464),
        "gUnitArrayRed": (0x0202CFBC, 3600),
        "gUnitArrayGreen": (0x0202DDCC, 1440),
        "gBattleActor": (0x0203A4EC, 128),
        "gBattleTarget": (0x0203A56C, 128),
        "gGMData": (0x03005280, 208),
        "gPermanentFlagBits": (0x03005250, 32),
        "gChapterFlagBits": (0x03005270, 16),
        "gGradoNarrativeCharacters": (0x08001800, 624),
        "gGradoCompiledSaveCompatEpoch": (0x08000000 + EPOCH_ROM_OFFSET, 2),
        "gMsgTable": (0x08100000, msg_count * 4),
        "GradoState_ValidateCampaign": (0x08001000, 100),
        "GradoState_PreflightNativeSave": (0x08001100, 100),
        "GradoState_ApplyLoadRecovery": (0x08001200, 100),
        "GradoState_ResolveEnding": (0x08001300, 100),
        "GradoNarrative_ReferenceConsumers": (0x08001400, 100),
    }
    if locale_end is not None and prof != "en-backup":
        syms["__locale_bank_end"] = (locale_end, 0)
    if prof in ("primary", "ja-backup"):
        syms["gLocalizedFontJaSystemWidths"] = (0x08800000, 1495)
        syms["gLocalizedFontJaTalkWidths"] = (0x08810000, 1892)
    if prof in ("primary", "zh-Hans-backup"):
        syms["gLocalizedFontZhHansSystemWidths"] = (0x08820000, 1856)
        syms["gLocalizedFontZhHansTalkWidths"] = (0x08830000, 2586)
    return syms


def _make_complete_design_stub(mod, root: Path, *, extra_zh_lines: int = 0) -> Path:
    scripts = root / "docs/05_scripts"
    for name in mod.REQUIRED_CHAPTER_SCRIPTS:
        for rel, body in (
            (f"chapters/{name}", "阿米莉娅：古拉德的葬礼开始了。\n"),
            (f"locales/en/chapters/{name}", "Amelia: The funeral of Grado begins.\n"),
            (f"locales/ja/chapters/{name}", "アメリア：グラドの葬儀が始まる。\n"),
        ):
            p = scripts / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(body, encoding="utf-8")
    for name in mod.REQUIRED_SUPPORT_SCRIPTS:
        for rel, body in (
            (f"supports/{name}", "杜塞尔：保持阵型。\n"),
            (f"locales/en/supports/{name}", "Duessel: Hold formation.\n"),
            (f"locales/ja/supports/{name}", "デュッセル：隊列を保て。\n"),
        ):
            p = scripts / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(body, encoding="utf-8")
    for loc, rels in mod.REQUIRED_ENDING_SCRIPTS.items():
        for rel in rels:
            p = scripts / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            body = "Ending text line.\n" if loc == "en" else ("結末の文章。\n" if loc == "ja" else "结局文本。\n")
            if loc == "zh-Hans" and extra_zh_lines > 0:
                body += "".join(f"第{i}条补充结局文本内容。\n" for i in range(extra_zh_lines))
            p.write_text(body, encoding="utf-8")
    ui = scripts / mod.REQUIRED_UI_SCRIPT_REL
    roster = root / "docs/02_game_design/CHARACTER_ROSTER_CLASS_AND_STATS.md"
    roster.parent.mkdir(parents=True, exist_ok=True)
    roster.write_text("可玩角色 = **26**\n", encoding="utf-8")
    ch_dir = root / "docs/04_chapters"
    ch_dir.mkdir(parents=True, exist_ok=True)
    for ch_name in mod.REQUIRED_CHAPTER_SPECS:
        (ch_dir / ch_name).write_text(
            "## C. 地图\n"
            "- 我军 / 友军 / 敌军 / 关键 NPC 初始位置：我军 `P`＝`(2,4)`；友军 NPC `A`＝`(1,4)(1,5)`\n"
            "## D. 出击与单位\n"
            "| 标签 | 名称 | 职业 | 等级 |\n"
            "|---|---|---|---|\n"
            "| X1 | 士兵 | 士兵 | 3 |\n"
            "| 编号 | 出现回合 | 出现点 | 编成 | AI | 停止条件 |\n"
            "|---|---|---|---|---|---|\n"
            "| R1 | 第 3 回合 | `(1,1)` | 山贼 ×2 | 进攻 | 出 1 波即停 |\n"
            "## E. 目标与流程\n",
            encoding="utf-8",
        )
    ui.parent.mkdir(parents=True, exist_ok=True)
    ui.write_text(
        "| Owner | Surface | zh-Hans | en | ja |\n"
        "|---|---|---|---|---|\n"
        "| `CH-00` | Title | 帝国的葬礼 | Funeral of an Empire | 帝国の葬儀 |\n",
        encoding="utf-8",
    )
    return root


class GradoM0bQualificationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.mod = _load_m0b()

    def test_profiles_and_corpus_checks_pass_on_real_repository_inputs(self):
        prof_rep = self.mod.check_profiles(ROOT)
        self.assertEqual(prof_rep["default_unselected"]["save_compat_epoch"], 2)
        self.assertEqual(set(prof_rep["profiles"].keys()), {"primary", "en-backup", "ja-backup", "zh-Hans-backup"})
        self.assertEqual(prof_rep["profiles"]["primary"]["enabled_locale_mask"], 7)
        self.assertEqual(prof_rep["profiles"]["en-backup"]["enabled_locale_mask"], 1)
        self.assertEqual(prof_rep["profiles"]["ja-backup"]["enabled_locale_mask"], 3)
        self.assertEqual(prof_rep["profiles"]["zh-Hans-backup"]["enabled_locale_mask"], 5)
        for p in prof_rep["profiles"].values():
            self.assertEqual(p["save_compat_epoch"], 256)
            self.assertEqual(p["rom_size_bytes"], 32 * 1024 * 1024)
            self.assertEqual(p["rom_title"], "GRADO RESTOR")
        self.assertIn("contradicting_rom_size_override", prof_rep["negative_controls"])
        self.assertIn("contradicting_epoch_override", prof_rep["negative_controls"])

        corpus_rep = self.mod.check_corpus_and_glyphs(ROOT)
        self.assertEqual(corpus_rep["segment_count"], 1064)
        self.assertEqual(corpus_rep["lqa_status"], "ai-lqa-accepted")
        self.assertEqual(
            corpus_rep["authored_original_portraits"],
            ["CHAR-ODO", "CHAR-PERRIN", "CHAR-RODERICH", "NPC-CH02-INGRID"],
        )
        for loc in ("en", "ja", "zh-Hans"):
            self.assertEqual(corpus_rep["huffman_roundtrip"][loc]["segments"], 1064)
            self.assertGreater(corpus_rep["huffman_roundtrip"][loc]["compressed_bytes"], 0)

    def test_rom_budget_parity_and_negative_controls(self):
        M0bQualificationError = self.mod.M0bQualificationError
        with tempfile.TemporaryDirectory(prefix="grado-m0b-test-") as tmp:
            base = Path(tmp)
            elf_bins = _make_fake_rom_tree(base)

            def _prof_of(elf: Path) -> str:
                return elf.parents[2].name

            # 1. Positive control (offline): all 4 profiles satisfy budgets, parity, epoch 256,
            #    wired 3,535-slot gMsgTable, header/ELF binding, and CJK font isolation;
            #    without --design-repo, full-corpus storage is honestly recorded as pending (4925653417).
            with (
                mock.patch.object(self.mod, "verify_rom_header", side_effect=_fake_verify_rom_header),
                mock.patch.object(self.mod.subprocess, "run", side_effect=_fake_objcopy_runner(elf_bins)),
                mock.patch.object(self.mod, "_read_elf_sections", side_effect=lambda elf, _r: _baseline_sections()),
                mock.patch.object(self.mod, "_read_elf_symbols", side_effect=lambda elf, _n: _baseline_symbols(_prof_of(elf))),
            ):
                rep = self.mod.check_built_roms(base, repo_root=ROOT)
            self.assertEqual(rep["go_decision"], "conditional-primary")
            self.assertFalse(rep["deterministic_checks_passed"])
            self.assertFalse(rep["full_corpus_storage_measured"])
            self.assertTrue(rep["pending_deterministic_criteria"])
            self.assertTrue(rep["pending_manual_criteria"])
            self.assertFalse(rep["contingency_required"])
            self.assertFalse(rep["profiles"]["en-backup"]["has_ja_cjk_font"])
            self.assertFalse(rep["profiles"]["en-backup"]["has_zh_hans_cjk_font"])
            self.assertTrue(rep["profiles"]["primary"]["has_ja_cjk_font"])
            self.assertTrue(rep["profiles"]["primary"]["has_zh_hans_cjk_font"])
            self.assertEqual(rep["profiles"]["primary"]["compiled_save_compat_epoch"], 256)
            self.assertEqual(rep["profiles"]["primary"]["msg_table_entries"], 4478)
            self.assertTrue(rep["profiles"]["primary"]["elf_rom_bound"])

            # 1b. Positive control with complete --design-repo + render_probe_passed=False
            #     still keeps native render probe pending (4925817236); only with BOTH
            #     complete manuscripts AND render_probe_passed=True is deterministic_checks_passed True.
            design_stub = _make_complete_design_stub(self.mod, base / "design-stub")
            accepted_rev = json.loads(
                (ROOT / "examples/restoration-of-grado/text/bindings.json").read_text(encoding="utf-8")
            )["design_source"]["revision"]
            fake_verified_design = {
                "revision": accepted_rev,
                "clean": True,
                "bindings_revision": accepted_rev,
                "fonts_inventory_commit": accepted_rev,
            }
            with (
                mock.patch.object(self.mod, "_verify_design_repo_checkout", return_value=fake_verified_design),
                mock.patch.object(self.mod, "verify_rom_header", side_effect=_fake_verify_rom_header),
                mock.patch.object(self.mod.subprocess, "run", side_effect=_fake_objcopy_runner(elf_bins)),
                mock.patch.object(self.mod, "_read_elf_sections", side_effect=lambda elf, _r: _baseline_sections()),
                mock.patch.object(self.mod, "_read_elf_symbols", side_effect=lambda elf, _n: _baseline_symbols(_prof_of(elf))),
            ):
                rep_no_render = self.mod.check_built_roms(
                    base, repo_root=ROOT, design_repo=design_stub, render_probe_passed=False
                )
            self.assertFalse(rep_no_render["deterministic_checks_passed"])
            self.assertTrue(rep_no_render["full_corpus_storage_measured"])
            self.assertEqual(rep_no_render["design_source"]["revision"], accepted_rev)
            self.assertFalse(rep_no_render["render_probe_passed"])
            self.assertEqual(len(rep_no_render["pending_deterministic_criteria"]), 1)
            self.assertIn("native rendering probe", rep_no_render["pending_deterministic_criteria"][0])

            with (
                mock.patch.object(self.mod, "_verify_design_repo_checkout", return_value=fake_verified_design),
                mock.patch.object(self.mod, "verify_rom_header", side_effect=_fake_verify_rom_header),
                mock.patch.object(self.mod.subprocess, "run", side_effect=_fake_objcopy_runner(elf_bins)),
                mock.patch.object(self.mod, "_read_elf_sections", side_effect=lambda elf, _r: _baseline_sections()),
                mock.patch.object(self.mod, "_read_elf_symbols", side_effect=lambda elf, _n: _baseline_symbols(_prof_of(elf))),
            ):
                rep_full = self.mod.check_built_roms(
                    base, repo_root=ROOT, design_repo=design_stub, render_probe_passed=True
                )
            self.assertTrue(rep_full["deterministic_checks_passed"])
            self.assertTrue(rep_full["full_corpus_storage_measured"])
            self.assertTrue(rep_full["render_probe_passed"])
            self.assertEqual(rep_full["pending_deterministic_criteria"], [])
            # Verify exact production layout distinction (4925817362):
            en_bk = rep_full["profiles"]["en-backup"]["full_corpus_storage_breakdown"]
            pr_bk = rep_full["profiles"]["primary"]["full_corpus_storage_breakdown"]
            self.assertEqual(en_bk["mode"], "english-only")
            self.assertEqual(en_bk["english_catalog_bytes"], 0)
            self.assertEqual(en_bk["translated_catalog_bytes"], 0)
            self.assertEqual(pr_bk["mode"], "localized-catalog")
            self.assertGreater(pr_bk["english_catalog_bytes"], 0)
            self.assertGreater(pr_bk["translated_catalog_bytes"], 0)
            self.assertEqual(pr_bk["catalog_table_bytes"], 24)
            # Production 20-byte catalog overhead strictly exceeds naive 4-byte pointer estimate
            # on the exact same combined-corpus Huffman recompression delta (4925817362, 4964704930).
            naive_primary = sum(
                rep_full["full_corpus_storage"][loc]["combined_delta_bytes"]
                + rep_full["full_corpus_storage"][loc]["legacy_pointer_table_bytes"]
                for loc in ("en", "ja", "zh-Hans")
            )
            self.assertGreater(pr_bk["total_storage_bytes"], naive_primary)

            # 1c. Negative control (4925817362): production catalog overhead fails ROM reserve
            #     even when a naive 4-byte pointer estimate would falsely pass.
            big_stub = _make_complete_design_stub(self.mod, base / "design-big", extra_zh_lines=5000)
            big_storage = self.mod.measure_full_corpus_message_storage(big_stub, verify_git_revision=False)
            big_bd = self.mod.compute_profile_full_corpus_storage("primary", big_storage)
            big_prod = big_bd["total_storage_bytes"]
            big_upper_prod = big_bd["upper_locale_bank_bytes"]
            big_naive = sum(
                big_storage[loc]["combined_delta_bytes"]
                + big_storage[loc]["legacy_pointer_table_bytes"]
                for loc in ("en", "ja", "zh-Hans")
            )
            big_upper_naive = sum(
                big_storage[loc]["combined_delta_bytes"]
                + big_storage[loc]["legacy_pointer_table_bytes"]
                for loc in ("ja", "zh-Hans")
            )
            self.assertGreater(big_prod, big_naive + 100_000)
            self.assertGreater(big_upper_prod, big_upper_naive + 50_000)
            # Pick upper-bank end so naive leaves > 6 MiB free, while production leaves < 6 MiB free.
            tight_upper_free = (
                self.mod.M1_TO_M8_REMAINING_ROM_RESERVE_BYTES
                + big_upper_naive
                + (big_upper_prod - big_upper_naive) // 2
            )
            tight_locale_end = 0x0A000000 - tight_upper_free
            with (
                mock.patch.object(self.mod, "_verify_design_repo_checkout", return_value=fake_verified_design),
                mock.patch.object(self.mod, "verify_rom_header", side_effect=_fake_verify_rom_header),
                mock.patch.object(self.mod.subprocess, "run", side_effect=_fake_objcopy_runner(elf_bins)),
                mock.patch.object(
                    self.mod,
                    "_read_elf_sections",
                    side_effect=lambda elf, _r: _baseline_sections(),
                ),
                mock.patch.object(
                    self.mod,
                    "_read_elf_symbols",
                    side_effect=lambda elf, _n: _baseline_symbols(_prof_of(elf), locale_end=tight_locale_end),
                ),
            ):
                with self.assertRaisesRegex(M0bQualificationError, "upper 32 MiB locale bank headroom"):
                    self.mod.check_built_roms(base, repo_root=ROOT, design_repo=big_stub, render_probe_passed=True)

            # 1d. Negative controls (4925817317): missing manuscript roots and missing individual files fail closed.
            miss_root = _make_complete_design_stub(self.mod, base / "design-miss-root")
            shutil.rmtree(miss_root / "docs/05_scripts/locales/ja/supports")
            with self.assertRaisesRegex(M0bQualificationError, "missing required manuscript root"):
                self.mod.measure_full_corpus_message_storage(miss_root, verify_git_revision=False)

            # 1e. Negative controls (4926311730): a nearly-full lower floating region (<= 0x08C00000)
            #     MUST fail closed even when 13+ MiB remain free in the upper 32 MiB locale bank,
            #     both directly and after deducting native textprocess.py English storage.
            with (
                mock.patch.object(self.mod, "verify_rom_header", side_effect=_fake_verify_rom_header),
                mock.patch.object(self.mod.subprocess, "run", side_effect=_fake_objcopy_runner(elf_bins)),
                mock.patch.object(self.mod, "_read_elf_sections", side_effect=lambda elf, _r: _baseline_sections()),
                mock.patch.object(
                    self.mod,
                    "_read_elf_symbols",
                    side_effect=lambda elf, _n: _baseline_symbols(_prof_of(elf), floating_end=0x08BF0000),
                ),
            ):
                with self.assertRaisesRegex(M0bQualificationError, "lower floating ROM headroom"):
                    self.mod.check_built_roms(base, repo_root=ROOT)

            with (
                mock.patch.object(self.mod, "_verify_design_repo_checkout", return_value=fake_verified_design),
                mock.patch.object(self.mod, "verify_rom_header", side_effect=_fake_verify_rom_header),
                mock.patch.object(self.mod.subprocess, "run", side_effect=_fake_objcopy_runner(elf_bins)),
                mock.patch.object(self.mod, "_read_elf_sections", side_effect=lambda elf, _r: _baseline_sections()),
                mock.patch.object(
                    self.mod,
                    "_read_elf_symbols",
                    side_effect=lambda elf, _n: _baseline_symbols(_prof_of(elf), floating_end=0x08BDFE00),
                ),
            ):
                with self.assertRaisesRegex(M0bQualificationError, "lower floating ROM headroom after native English"):
                    self.mod.check_built_roms(base, repo_root=ROOT, design_repo=design_stub, render_probe_passed=True)

            # 1f. Native textprocess.py measurement check (4926311678): control-aware native packing
            #     (e.g. 0x23 '#' single-symbol isolation, no suffix sharing) yields distinct tree/blob
            #     sizes from multilang_codec.build_catalog, and compute_profile_full_corpus_storage
            #     uses native textprocess.py sizes for lower_floating_bytes (english_legacy_bytes).
            ctrl_entries = [f"Chapter #{i}: #A#B#C#D#E#F#G#H#I#J.\x00".encode("utf-8") for i in range(40)]
            nat_rep = self.mod._measure_native_english_textprocess(ctrl_entries, repo_root=ROOT)
            cat_rep = self.mod.build_catalog(tuple(ctrl_entries), suffix_share=True, bit_framed=True)
            self.assertNotEqual(
                (nat_rep["compressed_bytes"], nat_rep["huffman_table_bytes"]),
                (len(cat_rep.compressed_blob), len(cat_rep.nodes) * 4),
            )
            self.assertGreater(
                nat_rep["compressed_bytes"] + nat_rep["huffman_table_bytes"],
                len(cat_rep.compressed_blob) + len(cat_rep.nodes) * 4,
            )

            miss_chap = _make_complete_design_stub(self.mod, base / "design-miss-chap")
            (miss_chap / "docs/05_scripts/locales/en/chapters/CH02_SCRIPT.md").unlink()
            with self.assertRaisesRegex(M0bQualificationError, "incomplete en manuscript set"):
                self.mod.measure_full_corpus_message_storage(miss_chap, verify_git_revision=False)

            miss_supp = _make_complete_design_stub(self.mod, base / "design-miss-supp")
            (miss_supp / "docs/05_scripts/supports/SUPPORT_AMELIA_DUESSEL.md").unlink()
            with self.assertRaisesRegex(M0bQualificationError, "incomplete zh-Hans manuscript set"):
                self.mod.measure_full_corpus_message_storage(miss_supp, verify_git_revision=False)

            miss_end = _make_complete_design_stub(self.mod, base / "design-miss-end")
            (miss_end / "docs/05_scripts/locales/ja/ENDING_PAIRS.md").unlink()
            with self.assertRaisesRegex(M0bQualificationError, "incomplete ja manuscript set"):
                self.mod.measure_full_corpus_message_storage(miss_end, verify_git_revision=False)

            miss_ui = _make_complete_design_stub(self.mod, base / "design-miss-ui")
            (miss_ui / "docs/05_scripts/locales/EARLY_UI_TEXT.md").unlink()
            with self.assertRaisesRegex(M0bQualificationError, "missing required UI manuscript"):
                self.mod.measure_full_corpus_message_storage(miss_ui, verify_git_revision=False)

            # 1g. Design checkout verification negative controls (4926643109):
            #     non-git dir, mismatched HEAD revision, and dirty working tree must all fail closed.
            with self.assertRaisesRegex(M0bQualificationError, "not a valid git checkout"):
                self.mod.measure_full_corpus_message_storage(design_stub, repo_root=ROOT)
            git_stub = _make_complete_design_stub(self.mod, base / "design-git-wrong-rev")
            subprocess.check_call(["git", "-C", str(git_stub), "init", "-q"])
            subprocess.check_call(["git", "-C", str(git_stub), "config", "user.email", "test@example.com"])
            subprocess.check_call(["git", "-C", str(git_stub), "config", "user.name", "Test"])
            subprocess.check_call(["git", "-C", str(git_stub), "add", "."])
            subprocess.check_call(["git", "-C", str(git_stub), "commit", "-q", "-m", "stub"])
            with self.assertRaisesRegex(M0bQualificationError, "accepted revision"):
                self.mod.measure_full_corpus_message_storage(git_stub, repo_root=ROOT)
            # Dirty working tree at the accepted revision must also fail closed.
            (git_stub / "DIRTY.txt").write_text("dirty\n", encoding="utf-8")
            real_check_output = subprocess.check_output

            def _fake_head_dirty(cmd, **kwargs):
                if isinstance(cmd, list) and "rev-parse" in cmd:
                    return accepted_rev + "\n"
                return real_check_output(cmd, **kwargs)

            with mock.patch.object(self.mod.subprocess, "check_output", side_effect=_fake_head_dirty):
                with self.assertRaisesRegex(M0bQualificationError, "uncommitted changes"):
                    self.mod._verify_design_repo_checkout(git_stub, ROOT)

            # 1h. Real ELF zero-sized linker symbol extraction test (4926643168):
            #     compile & link a real ELF with linker-defined __floating_end and verify
            #     _read_elf_symbols extracts it without mocking.
            cc = shutil.which("cc")
            nm = shutil.which("nm")
            if cc and nm:
                elf_dir = base / "real-elf"
                elf_dir.mkdir()
                (elf_dir / "t.c").write_text("int gVal = 42;\nint main(void) { return gVal; }\n", encoding="ascii")
                (elf_dir / "t.ld").write_text(
                    "SECTIONS {\n"
                    "  .text 0x08000000 : { *(.text) }\n"
                    "  .data : { *(.data) __floating_end = .; }\n"
                    "  .iwram 0x03005250 (NOLOAD) : {\n"
                    "    gPermanentFlagBits = .;\n"
                    "    . = . + 0x20;\n"
                    "    gChapterFlagBits = .;\n"
                    "    . = . + 0x10;\n"
                    "    gGMData = .;\n"
                    "    . = . + 0xA4;\n"
                    "    gUnk_78 = .;\n"
                    "    . = . + 0x2C;\n"
                    "  }\n"
                    "}\n",
                    encoding="ascii",
                )
                out_elf = elf_dir / "t.elf"
                subprocess.check_call(
                    [cc, "-nostdlib", "-no-pie", f"-Wl,-T,{elf_dir / 't.ld'}", str(elf_dir / "t.c"), "-o", str(out_elf)]
                )
                has_arm_toolchain = bool(
                    shutil.which("arm-none-eabi-gcc") and shutil.which("arm-none-eabi-objcopy")
                )
                if has_arm_toolchain:
                    real_syms = self.mod._read_elf_symbols(out_elf, nm)
                else:
                    with mock.patch.object(
                        self.mod,
                        "_measure_compiler_linker_symbol_sizes",
                        return_value={"gGMData": 208},
                    ):
                        real_syms = self.mod._read_elf_symbols(out_elf, nm)
                self.assertIn("__floating_end", real_syms)
                self.assertGreaterEqual(real_syms["__floating_end"][0], 0x08000000)
                self.assertIn("gVal", real_syms)
                self.assertGreater(real_syms["gVal"][1], 0)
                # Flag buffers derive exact sizes from owning linker boundaries (4930281440);
                # gGMData uses compiler sizeof(struct GMapData)==208 despite interior gUnk_78 (4928256005).
                self.assertEqual(real_syms["gPermanentFlagBits"][1], 32)
                self.assertEqual(real_syms["gChapterFlagBits"][1], 16)
                self.assertIn("gGMData", real_syms)
                self.assertIn("gUnk_78", real_syms)
                self.assertEqual(real_syms["gGMData"][1], 208)

                # Negative control (4930281440): narrowed 16-byte gPermanentFlagBits linker allocation
                # must be measured as 16 (not hard-coded 32) and rejected by check_built_roms!
                (elf_dir / "t_narrow.ld").write_text(
                    "SECTIONS {\n"
                    "  .text 0x08000000 : { *(.text) }\n"
                    "  .data : { *(.data) __floating_end = .; }\n"
                    "  .iwram 0x03005250 (NOLOAD) : {\n"
                    "    gPermanentFlagBits = .;\n"
                    "    . = . + 0x10;\n"
                    "    gChapterFlagBits = .;\n"
                    "    . = . + 0x10;\n"
                    "    gGMData = .;\n"
                    "    . = . + 0xD0;\n"
                    "  }\n"
                    "}\n",
                    encoding="ascii",
                )
                narrow_elf = elf_dir / "t_narrow.elf"
                subprocess.check_call(
                    [cc, "-nostdlib", "-no-pie", f"-Wl,-T,{elf_dir / 't_narrow.ld'}", str(elf_dir / "t.c"), "-o", str(narrow_elf)]
                )
                if has_arm_toolchain:
                    narrow_syms = self.mod._read_elf_symbols(narrow_elf, nm)
                else:
                    with mock.patch.object(
                        self.mod,
                        "_measure_compiler_linker_symbol_sizes",
                        return_value={"gGMData": 208},
                    ):
                        narrow_syms = self.mod._read_elf_symbols(narrow_elf, nm)
                self.assertEqual(narrow_syms["gPermanentFlagBits"][1], 16)
                def _narrow_flag_syms(elf_p, _n):
                    s = _baseline_symbols(_prof_of(elf_p))
                    s["gPermanentFlagBits"] = narrow_syms["gPermanentFlagBits"]
                    return s
                with (
                    mock.patch.object(self.mod, "verify_rom_header", side_effect=_fake_verify_rom_header),
                    mock.patch.object(self.mod.subprocess, "run", side_effect=_fake_objcopy_runner(elf_bins)),
                    mock.patch.object(self.mod, "_read_elf_sections", side_effect=lambda elf, _r: _baseline_sections()),
                    mock.patch.object(self.mod, "_read_elf_symbols", side_effect=_narrow_flag_syms),
                ):
                    with self.assertRaisesRegex(M0bQualificationError, "gPermanentFlagBits.*16.*32"):
                        self.mod.check_built_roms(base, repo_root=ROOT)

            # 2. Negative control: ROM free headroom below M1-M8 reserve must fail loudly.
            with (
                mock.patch.object(self.mod, "verify_rom_header", side_effect=_fake_verify_rom_header),
                mock.patch.object(self.mod.subprocess, "run", side_effect=_fake_objcopy_runner(elf_bins)),
                mock.patch.object(
                    self.mod,
                    "_read_elf_sections",
                    side_effect=lambda elf, _r: _baseline_sections(rom_used=30 * 1024 * 1024),
                ),
                mock.patch.object(self.mod, "_read_elf_symbols", side_effect=lambda elf, _n: _baseline_symbols(_prof_of(elf))),
            ):
                with self.assertRaisesRegex(M0bQualificationError, "ROM headroom"):
                    self.mod.check_built_roms(base, repo_root=ROOT)

            # 3. Negative control: IWRAM stack headroom overflow against __sp_usr must fail loudly.
            with (
                mock.patch.object(self.mod, "verify_rom_header", side_effect=_fake_verify_rom_header),
                mock.patch.object(self.mod.subprocess, "run", side_effect=_fake_objcopy_runner(elf_bins)),
                mock.patch.object(
                    self.mod,
                    "_read_elf_sections",
                    side_effect=lambda elf, _r: _baseline_sections(iwram_used=0x7B00),
                ),
                mock.patch.object(self.mod, "_read_elf_symbols", side_effect=lambda elf, _n: _baseline_symbols(_prof_of(elf))),
            ):
                with self.assertRaisesRegex(M0bQualificationError, "IWRAM user-stack headroom"):
                    self.mod.check_built_roms(base, repo_root=ROOT)

            # 4. Negative control: non-locale symbol size drift between primary and ja-backup fails parity.
            def _drifted_syms(elf: Path, _n: str):
                s = _baseline_symbols(_prof_of(elf))
                if _prof_of(elf) == "ja-backup":
                    s["gUnitArrayBlue"] = (0x0202BE4C, 4392)
                return s

            with (
                mock.patch.object(self.mod, "verify_rom_header", side_effect=_fake_verify_rom_header),
                mock.patch.object(self.mod.subprocess, "run", side_effect=_fake_objcopy_runner(elf_bins)),
                mock.patch.object(self.mod, "_read_elf_sections", side_effect=lambda elf, _r: _baseline_sections()),
                mock.patch.object(self.mod, "_read_elf_symbols", side_effect=_drifted_syms),
            ):
                with self.assertRaisesRegex(M0bQualificationError, "non-locale symbol size parity drift"):
                    self.mod.check_built_roms(base, repo_root=ROOT)

            # 5. Negative control: partial (single-table) CJK font leakage in disabled profile must fail loudly (4925653518).
            def _leaked_cjk_single_table(elf: Path, _n: str):
                s = _baseline_symbols(_prof_of(elf))
                if _prof_of(elf) == "en-backup":
                    s["gLocalizedFontJaSystemWidths"] = (0x08800000, 1495)
                return s

            with (
                mock.patch.object(self.mod, "verify_rom_header", side_effect=_fake_verify_rom_header),
                mock.patch.object(self.mod.subprocess, "run", side_effect=_fake_objcopy_runner(elf_bins)),
                mock.patch.object(self.mod, "_read_elf_sections", side_effect=lambda elf, _r: _baseline_sections()),
                mock.patch.object(self.mod, "_read_elf_symbols", side_effect=_leaked_cjk_single_table),
            ):
                with self.assertRaisesRegex(M0bQualificationError, "leaked ja CJK font symbol"):
                    self.mod.check_built_roms(base, repo_root=ROOT)

            def _leaked_zh_single_table(elf: Path, _n: str):
                s = _baseline_symbols(_prof_of(elf))
                if _prof_of(elf) == "ja-backup":
                    s["gLocalizedFontZhHansTalkWidths"] = (0x08830000, 2586)
                return s

            with (
                mock.patch.object(self.mod, "verify_rom_header", side_effect=_fake_verify_rom_header),
                mock.patch.object(self.mod.subprocess, "run", side_effect=_fake_objcopy_runner(elf_bins)),
                mock.patch.object(self.mod, "_read_elf_sections", side_effect=lambda elf, _r: _baseline_sections()),
                mock.patch.object(self.mod, "_read_elf_symbols", side_effect=_leaked_zh_single_table),
            ):
                with self.assertRaisesRegex(M0bQualificationError, "leaked zh-Hans CJK font symbol"):
                    self.mod.check_built_roms(base, repo_root=ROOT)

            # 6. Negative control: stale/mismatched .gba vs .elf bytes must fail loudly.
            with (
                mock.patch.object(self.mod, "verify_rom_header", side_effect=_fake_verify_rom_header),
                mock.patch.object(
                    self.mod.subprocess,
                    "run",
                    side_effect=_fake_objcopy_runner(elf_bins, corrupt_profile="primary"),
                ),
                mock.patch.object(self.mod, "_read_elf_sections", side_effect=lambda elf, _r: _baseline_sections()),
                mock.patch.object(self.mod, "_read_elf_symbols", side_effect=lambda elf, _n: _baseline_symbols(_prof_of(elf))),
            ):
                with self.assertRaisesRegex(M0bQualificationError, "ROM bytes do not match ELF"):
                    self.mod.check_built_roms(base, repo_root=ROOT)

            # 7. Negative control: missing wired Grado text slots in gMsgTable must fail loudly.
            with (
                mock.patch.object(self.mod, "verify_rom_header", side_effect=_fake_verify_rom_header),
                mock.patch.object(self.mod.subprocess, "run", side_effect=_fake_objcopy_runner(elf_bins)),
                mock.patch.object(self.mod, "_read_elf_sections", side_effect=lambda elf, _r: _baseline_sections()),
                mock.patch.object(
                    self.mod,
                    "_read_elf_symbols",
                    side_effect=lambda elf, _n: _baseline_symbols(_prof_of(elf), msg_count=3414),
                ),
            ):
                with self.assertRaisesRegex(M0bQualificationError, "Grado release text provider not linked"):
                    self.mod.check_built_roms(base, repo_root=ROOT)

            # 8. Negative control: compiled ROM save_compat_epoch != 256 must fail loudly.
            bad_bins = _make_fake_rom_tree(base, epoch_by_profile={"ja-backup": 2})
            with (
                mock.patch.object(self.mod, "verify_rom_header", side_effect=_fake_verify_rom_header),
                mock.patch.object(self.mod.subprocess, "run", side_effect=_fake_objcopy_runner(bad_bins)),
                mock.patch.object(self.mod, "_read_elf_sections", side_effect=lambda elf, _r: _baseline_sections()),
                mock.patch.object(self.mod, "_read_elf_symbols", side_effect=lambda elf, _n: _baseline_symbols(_prof_of(elf))),
            ):
                with self.assertRaisesRegex(M0bQualificationError, "compiled ROM save_compat_epoch=2 != 256"):
                    self.mod.check_built_roms(base, repo_root=ROOT)

            # 9. Negative control: unaccepted per-locale catalog lqa_status fails corpus check (4925653479).
            orig_read_text = Path.read_text

            def _tamper_ja_lqa(path_self: Path, *args, **kwargs):
                txt = orig_read_text(path_self, *args, **kwargs)
                if path_self.name == "catalog.ja.json":
                    doc = json.loads(txt)
                    doc["lqa_status"] = "draft-unreviewed"
                    return json.dumps(doc)
                return txt

            with mock.patch.object(Path, "read_text", _tamper_ja_lqa):
                with self.assertRaisesRegex(M0bQualificationError, r"catalog\.ja\.json has unaccepted lqa_status"):
                    self.mod.check_corpus_and_glyphs(ROOT)

            # 10. Verify 2-locale backup scenarios assert enabled_count == 2 and target locale ids (4925653555).
            for sc_name, exp_loc_hex in (
                ("grado-ja-backup-first-start.json", "0x01"),
                ("grado-zh-hans-backup-first-start.json", "0x02"),
            ):
                sc_path = ROOT / "examples/restoration-of-grado/m0b/scenarios" / sc_name
                sc_doc = json.loads(sc_path.read_text(encoding="utf-8"))
                cp0_probes = {p["address"]: p["expected"] for p in sc_doc["checkpoints"][0]["probes"]}
                cp1_probes = {p["address"]: p["expected"] for p in sc_doc["checkpoints"][1]["probes"]}
                self.assertEqual(cp0_probes["gExpansionLanguageMenuProbe+0x08"], "0x02")
                self.assertEqual(cp1_probes["gExpansionLanguageMenuProbe+0x08"], "0x02")
                self.assertEqual(cp1_probes["gExpansionLanguageMenuProbe+0x07"], exp_loc_hex)

    def test_authored_locale_extends_overlay_and_project_control_tokens(self):
        from scripts.localization.game_catalog.build import (
            GameCatalogError,
            _load_authored_catalog_file,
            _load_mapping_document_dict,
        )
        from scripts.localization.game_catalog.leakage import (
            _latin_spans,
            _visible_text,
        )

        with tempfile.TemporaryDirectory(prefix="grado-overlay-test-") as tmp:
            td = Path(tmp)
            base_doc = {
                "locale": "ja",
                "strings": {"MSG_A": "拠点", "MSG_B": "元の文"},
            }
            overlay_doc = {
                "locale": "ja",
                "extends": "base.json",
                "strings": {"MSG_B": "上書き", "MSG_GRADO": "グラド帝国"},
            }
            (td / "base.json").write_text(json.dumps(base_doc), encoding="utf-8")
            (td / "overlay.json").write_text(json.dumps(overlay_doc), encoding="utf-8")
            merged = _load_authored_catalog_file("ja", td / "overlay.json", repo_root=td)
            self.assertEqual(merged, {"MSG_A": "拠点", "MSG_B": "上書き", "MSG_GRADO": "グラド帝国"})

            # Negative control: path escaping repo_root fails closed.
            escape_doc = {"locale": "ja", "extends": "../../etc/passwd", "strings": {}}
            (td / "escape.json").write_text(json.dumps(escape_doc), encoding="utf-8")
            with self.assertRaisesRegex(GameCatalogError, "escapes repository root"):
                _load_authored_catalog_file("ja", td / "escape.json", repo_root=td)

            # Mapping extends: child overriding base succeeds, while duplicate target_id
            # within either base or child fails closed before merging (4925127026).
            map_hdr = {
                "schema_version": 2,
                "kind": "fe8u-locale-mapping",
                "authority": "verified",
                "authoritative": True,
                "locale_ids": ["ja", "zh-Hans"],
            }
            base_map = {**map_hdr, "rows": [{"target_id": "0x0000", "v": 1}, {"target_id": "0x0001", "v": 2}]}
            child_ok = {**map_hdr, "extends": "base_map.json", "rows": [{"target_id": "0x0001", "v": 20}, {"target_id": "0x0002", "v": 3}]}
            (td / "base_map.json").write_text(json.dumps(base_map), encoding="utf-8")
            (td / "child_ok.json").write_text(json.dumps(child_ok), encoding="utf-8")
            merged_map = _load_mapping_document_dict(td / "child_ok.json", repo_root=td)
            self.assertEqual([r["v"] for r in merged_map["rows"]], [1, 20, 3])

            child_dup = {
                **map_hdr,
                "extends": "base_map.json",
                "rows": [{"target_id": "0x0002", "v": 3}, {"target_id": "0x0002", "v": 4}],
            }
            (td / "child_dup.json").write_text(json.dumps(child_dup), encoding="utf-8")
            with self.assertRaisesRegex(GameCatalogError, "duplicate target_id.*child mapping"):
                _load_mapping_document_dict(td / "child_dup.json", repo_root=td)

            base_dup = {
                **map_hdr,
                "rows": [{"target_id": "0x0001", "v": 1}, {"target_id": "0x0001", "v": 2}],
            }
            (td / "base_dup.json").write_text(json.dumps(base_dup), encoding="utf-8")
            child_of_dup = {**map_hdr, "extends": "base_dup.json", "rows": []}
            (td / "child_of_dup.json").write_text(json.dumps(child_of_dup), encoding="utf-8")
            with self.assertRaisesRegex(GameCatalogError, "duplicate target_id.*base mapping"):
                _load_mapping_document_dict(td / "child_of_dup.json", repo_root=td)

        # Release emitter: retiring the final segment (0x0082) while retaining target_count=131
        # must still emit 130 release rows including GRADO_RETIRED_0146 tombstone (4925126945).
        import shutil
        adapter_spec = importlib.util.spec_from_file_location(
            "grado_text_adapter", ROOT / "examples/restoration-of-grado/text/adapter.py"
        )
        assert adapter_spec is not None and adapter_spec.loader is not None
        adapter_mod = importlib.util.module_from_spec(adapter_spec)
        adapter_spec.loader.exec_module(adapter_mod)
        with tempfile.TemporaryDirectory(prefix="grado-retire-tail-") as tmp:
            proj_copy = Path(tmp) / "proj"
            text_copy = proj_copy / "text"
            shutil.copytree(ROOT / "examples/restoration-of-grado/text", text_copy)
            bpath = text_copy / "bindings.json"
            bdoc = json.loads(bpath.read_text(encoding="utf-8"))
            final_seg = max(bdoc["segments"], key=lambda s: int(s["msg_id"], 16))
            final_id = final_seg["msg_id"]
            final_hex = f"{int(final_id, 16):04X}"
            bdoc["segments"] = [s for s in bdoc["segments"] if s["msg_id"] != final_id]
            bdoc["short_ui_resources"] = [
                r for r in bdoc["short_ui_resources"] if r["segment_id"] != final_seg["segment_id"]
            ]
            bdoc.setdefault("retired_identities", []).append({
                "segment_id": final_seg["segment_id"],
                "msg_id": final_id,
                "reason": "test final-segment retirement tombstone",
            })
            bpath.write_text(json.dumps(bdoc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            for loc in ("en", "ja", "zh-Hans"):
                cpath = text_copy / f"catalog.{loc}.json"
                cdoc = json.loads(cpath.read_text(encoding="utf-8"))
                cdoc["strings"].pop(final_seg["segment_id"], None)
                cdoc["segment_count"] = len(cdoc["strings"])
                cpath.write_text(json.dumps(cdoc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            rendered = adapter_mod.render_grado_release_providers(text_copy, repo_root=ROOT)
            rel_txt = rendered[text_copy / "release_texts.txt"]
            rel_map = json.loads(rendered[text_copy / "release_mapping.json"])
            self.assertIn(f"## GRADO_RETIRED_{final_hex}\n[X]", rel_txt)
            self.assertEqual(len(rel_map["rows"]), len(bdoc["segments"]) + 1)
            self.assertEqual(rel_map["rows"][-1]["source"]["translation_key"], f"GRADO-RETIRED-{final_hex}")

        # Project-defined control token [FID_GradoIngrid] is flagged as an
        # English Latin span under stock definitions and stripped cleanly when
        # supplied in control_tokens.
        sample = "[OpenMidLeft][LoadFace][FID_GradoIngrid]グラド帝国の使者。[X]"
        self.assertTrue(_latin_spans(_visible_text(sample)))
        self.assertEqual(
            _latin_spans(
                _visible_text(
                    sample,
                    control_tokens=frozenset({"OpenMidLeft", "LoadFace", "FID_GradoIngrid", "X"}),
                )
            ),
            (),
        )

    def test_native_grado_system_and_talk_render_probe(self):
        M0bQualificationError = self.mod.M0bQualificationError
        if shutil.which("cc") is None:
            self.skipTest("no host C compiler available")

        # Positive control: compiled real engine src/scene.c + src/helpbox.c + src/cgtext.c +
        # src/text_utf8.c + src/localized_font.c + Grado font data across all 390 real Grado segments.
        rep = self.mod.check_native_render_probe(ROOT)
        self.assertEqual(rep["probed_records"], 3192)
        self.assertEqual(rep["talk_records"], 1125)
        self.assertEqual(rep["box_records"], 1671)
        self.assertEqual(rep["system_records"], 396)
        self.assertEqual(rep["authored_original_face_mask"], 0xF)
        self.assertGreater(rep["faces_decoded"], 200)
        self.assertGreater(rep["controls_verified"], 1000)
        self.assertGreater(rep["cjk_glyphs_rendered"], 10000)
        self.assertLessEqual(rep["max_measured_px"], 240)

        # Negative control 1: unmapped CJK glyph fails native LocalizedFont_Lookup.
        with self.assertRaisesRegex(M0bQualificationError, "native Grado System/Talk render probe failed"):
            self.mod.check_native_render_probe(
                ROOT,
                custom_records=[{
                    "locale": "ja",
                    "surface": 0,
                    "max_px": 240,
                    "segment_id": "NEG:MISSING_GLYPH",
                    "payload": "\u9fff\x00".encode("utf-8"),
                }],
            )

        # Negative control 2: invalid UTF-8 byte fails native TextUtf8_Next.
        with self.assertRaisesRegex(M0bQualificationError, "invalid UTF-8"):
            self.mod.check_native_render_probe(
                ROOT,
                custom_records=[{
                    "locale": "zh-Hans",
                    "surface": 1,
                    "max_px": 192,
                    "segment_id": "NEG:BAD_UTF8",
                    "payload": b"\xff\x00",
                }],
            )

        # Negative control 3: invalid [LoadFace] portrait ID fails native portrait validation.
        with self.assertRaisesRegex(M0bQualificationError, "invalid LoadFace portrait id"):
            self.mod.check_native_render_probe(
                ROOT,
                custom_records=[{
                    "locale": "en",
                    "surface": 0,
                    "max_px": 240,
                    "segment_id": "NEG:BAD_FACE",
                    "payload": b"\x09\x10\x99\x99Hello\x00",
                }],
            )

        # Negative control 4: overwide System name fails native GetStringTextLen bound check.
        with self.assertRaisesRegex(M0bQualificationError, "System width .* exceeds bound 40"):
            self.mod.check_native_render_probe(
                ROOT,
                custom_records=[{
                    "locale": "en",
                    "surface": 2,
                    "max_px": 40,
                    "segment_id": "NEG:OVERWIDE_NAME",
                    "payload": b"WWWWWWWWWWWWWWWW\x00",
                }],
            )

        # Negative control 5 (4926091973): Box text that fits System (35 * 5 + 8 = 183 <= 192)
        # but overflows Talk (35 * 6 + 8 = 218 > 192) MUST fail closed.
        with self.assertRaisesRegex(M0bQualificationError, r"Box dialogue \(Talk\) measurement failed"):
            self.mod.check_native_render_probe(
                ROOT,
                custom_records=[{
                    "locale": "en",
                    "surface": 1,
                    "max_px": 192,
                    "segment_id": "NEG:BOX_SYSTEM_FITS_TALK_OVERFLOWS",
                    "payload": b"A" * 35 + b"\x00",
                }],
            )

    def test_saved_unit_and_worldmap_capacities(self):
        M0bQualificationError = self.mod.M0bQualificationError

        # Positive control: real engine sources satisfy all Grado campaign saved-unit and world-map peaks.
        rep = self.mod.check_saved_unit_and_worldmap_capacities(
            ROOT,
            live_parity_sizes={
                "gUnitArrayBlue": 4464,
                "gUnitArrayRed": 3600,
                "gUnitArrayGreen": 1440,
            },
        )
        self.assertEqual(rep["units"]["blue"]["live_slots"], 62)
        self.assertEqual(rep["units"]["blue"]["saved_slots"], 51)
        self.assertEqual(rep["units"]["blue"]["effective_saved_slots"], 51)
        self.assertEqual(rep["units"]["red"]["saved_slots"], 50)
        self.assertEqual(rep["units"]["green"]["live_slots"], 20)
        self.assertEqual(rep["units"]["green"]["saved_slots"], 10)
        self.assertEqual(rep["worldmap"]["nodes"]["effective_saved_slots"], 29)
        self.assertEqual(rep["worldmap"]["paths"]["effective_saved_slots"], 32)
        self.assertEqual(rep["worldmap"]["units"]["live_slots"], 8)
        self.assertEqual(rep["worldmap"]["units"]["effective_saved_slots"], 7)

        # Negative controls on isolated copies of include/bmsave.h, include/worldmap.h, src/bmsave-gmap.c:
        with tempfile.TemporaryDirectory(prefix="grado-m0b-cap-neg-") as tmp:
            td = Path(tmp)
            (td / "include").mkdir()
            (td / "src").mkdir()
            for rel in ("include/bmsave.h", "include/worldmap.h", "src/bmsave-gmap.c"):
                shutil.copy2(ROOT / rel, td / rel)

            # 1. Shrinking UNIT_SAVE_AMOUNT_GREEN below Grado simultaneous NPC peak fails closed.
            bmsave_orig = (td / "include/bmsave.h").read_text(encoding="utf-8")
            (td / "include/bmsave.h").write_text(
                bmsave_orig.replace("UNIT_SAVE_AMOUNT_GREEN = 10", "UNIT_SAVE_AMOUNT_GREEN = 4"),
                encoding="utf-8",
            )
            with self.assertRaisesRegex(M0bQualificationError, "saved green units"):
                self.mod.check_saved_unit_and_worldmap_capacities(td)
            (td / "include/bmsave.h").write_text(bmsave_orig, encoding="utf-8")

            # 2. Shrinking WriteWorldMapUnits loop bound to 0 fails closed even though GMapSaveInfo.units[7] fits.
            gmap_orig = (td / "src/bmsave-gmap.c").read_text(encoding="utf-8")
            (td / "src/bmsave-gmap.c").write_text(
                gmap_orig.replace("for (i = 0; i < 7; i++)", "for (i = 0; i < 0; i++)", 1),
                encoding="utf-8",
            )
            with self.assertRaisesRegex(M0bQualificationError, "saved world-map units"):
                self.mod.check_saved_unit_and_worldmap_capacities(td)

            # 3. Shrinking WriteWorldMapNodes loop bound below 22 chapters fails closed.
            (td / "src/bmsave-gmap.c").write_text(
                gmap_orig.replace("for (i = 0; i < 0x1d; i++)", "for (i = 0; i < 18; i++)", 1),
                encoding="utf-8",
            )
            with self.assertRaisesRegex(M0bQualificationError, "saved world-map nodes"):
                self.mod.check_saved_unit_and_worldmap_capacities(td)
            (td / "src/bmsave-gmap.c").write_text(gmap_orig, encoding="utf-8")

            # 4. A Design campaign requiring >51 playable blue units fails closed against UNIT_SAVE_AMOUNT_BLUE=51.
            design_over = _make_complete_design_stub(self.mod, td / "design-over")
            (design_over / "docs/02_game_design/CHARACTER_ROSTER_CLASS_AND_STATS.md").write_text(
                "可玩角色 = **55**\n", encoding="utf-8"
            )
            with self.assertRaisesRegex(M0bQualificationError, "saved blue units.*51 < required Grado campaign peak 55"):
                self.mod.check_saved_unit_and_worldmap_capacities(
                    td, design_repo=design_over, verify_git_revision=False
                )

            # 5. Bounded per-turn reinforcement schedule T3..T62 (60 waves + 1 initial = 61 > 50)
            #    must be derived from the turn range (not guessed as 4) and fail closed (4930281349).
            design_r60 = _make_complete_design_stub(self.mod, td / "design-r60")
            (design_r60 / "docs/04_chapters/CH00_PROLOGUE.md").write_text(
                "# CH-00\n"
                "## C. 地图\n- 初始位置：我军 (1,1)；敌军 (5,5)\n"
                "## D. 敌军\n"
                "| 标签 | 兵种 |\n| --- | --- |\n| B | 队长 ×1 |\n\n"
                "| 编号 | 出现回合 | 出现点 | 每波编成 | AI | 停止条件 |\n"
                "| --- | --- | --- | --- | --- | --- |\n"
                "| R1 | 第 3 回合起每回合 | 祭坛 (6,1) | 战士 ×1 | 进攻 | 至 T62 停止 |\n"
                "## E. 结算\n",
                encoding="utf-8",
            )
            peaks_r60 = self.mod.measure_campaign_unit_and_worldmap_peaks(design_r60, repo_root=td)
            self.assertEqual(peaks_r60["peak_chapter_red"], 61)
            with self.assertRaisesRegex(M0bQualificationError, "saved red units.*50 < required Grado campaign peak 61"):
                self.mod.check_saved_unit_and_worldmap_capacities(
                    td, design_repo=design_r60, verify_git_revision=False
                )

            # 6. Delayed-objective periodic reinforcement schedule with only an estimated `预计游玩回合`
            #    (no enforced wave, turn, or simultaneous-unit cap) MUST fail closed (4930281349, 4931039329).
            design_unb = _make_complete_design_stub(self.mod, td / "design-unb")
            (design_unb / "docs/04_chapters/CH00_PROLOGUE.md").write_text(
                "# CH-00\n"
                "- 预计游玩回合 / 部署上限：9—10 回合 / 部署上限 8\n"
                "## C. 地图\n- 初始位置：我军 (1,1)\n"
                "## D. 敌军\n"
                "| 标签 | 兵种 |\n| --- | --- |\n| B | 队长 ×1 |\n\n"
                "| 编号 | 出现回合 | 出现点 | 每波编成 | AI | 停止条件 |\n"
                "| --- | --- | --- | --- | --- | --- |\n"
                "| R1 | 第 3 回合起每回合 | 魔核 (6,1) | 幻影 ×1 | 进攻 | 魔核被摧毁即止 |\n"
                "## E. 结算\n",
                encoding="utf-8",
            )
            with self.assertRaisesRegex(M0bQualificationError, "lacks an enforced wave, turn, or simultaneous-unit limit"):
                self.mod.measure_campaign_unit_and_worldmap_peaks(design_unb, repo_root=td)

            # 7. Positive control: periodic summon with an explicit enforced simultaneous-unit cap (`同屏上限 4`)
            #    is accepted when init + simultaneous cap fits within UNIT_SAVE_AMOUNT_RED (50).
            (design_unb / "docs/04_chapters/CH00_PROLOGUE.md").write_text(
                "# CH-00\n"
                "## C. 地图\n- 初始位置：我军 (1,1)\n"
                "## D. 敌军\n"
                "| 标签 | 兵种 |\n| --- | --- |\n| B | 队长 ×1 |\n\n"
                "| 编号 | 出现回合 | 出现点 | 每波编成 | AI | 停止条件 |\n"
                "| --- | --- | --- | --- | --- | --- |\n"
                "| R1 | 第 3 回合起每回合 | 魔核 (6,1) | 幻影 ×1 | 进攻 | 魔核被摧毁即止（同屏上限 4） |\n"
                "## E. 结算\n",
                encoding="utf-8",
            )
            peaks_sim = self.mod.measure_campaign_unit_and_worldmap_peaks(design_unb, repo_root=td)
            self.assertEqual(peaks_sim["peak_chapter_red"], 5)

    def test_localized_aggregate_free_space_sums_regional_reserves(self) -> None:
        """Aggregate remaining headroom = lower_after + upper_after (no double-charge of English, 4930281506)."""
        real_run = self.mod.subprocess.run
        with tempfile.TemporaryDirectory(prefix="grado-m0b-agg-") as tmp:
            base = Path(tmp) / "roms"
            design_stub = _make_complete_design_stub(self.mod, Path(tmp) / "design")
            elf_bins: dict[str, bytes] = {}
            for prof in self.mod.EXPECTED_RELEASE_PROFILES:
                d = base / "projects/restoration-of-grado" / prof / "release/aapcs"
                d.mkdir(parents=True)
                rom_bytes = bytearray(b"\x00" * (EPOCH_ROM_OFFSET + 64))
                rom_bytes[EPOCH_ROM_OFFSET : EPOCH_ROM_OFFSET + 2] = (256).to_bytes(2, "little")
                (d / "fireemblem8.gba").write_bytes(rom_bytes)
                elf = d / "fireemblem8.elf"
                elf.write_bytes(b"ELF")
                elf_bins[str(elf)] = bytes(rom_bytes)

            # Set upper_bank_free = M1_TO_M8 reserve + 1.0 MiB and lower_floating_free = 2.0 MiB.
            # With lower_needed = 1.2 MiB and upper_needed = 0.8 MiB:
            #   lower_after = 0.8 MiB >= 512 KiB reserve (PASS)
            #   upper_after = M1_TO_M8 reserve + 0.2 MiB >= M1_TO_M8 reserve (PASS)
            #   Old bug: rom_free_bytes (upper only) - (1.2 + 0.8 MiB) = M1_TO_M8 reserve - 1.0 MiB (FALSE FAIL!)
            #   Fixed: lower_after + upper_after = M1_TO_M8 reserve + 1.0 MiB (PASS!)
            reserve = self.mod.M1_TO_M8_REMAINING_ROM_RESERVE_BYTES
            upper_free = reserve + 1024 * 1024
            upper_end = 0x0A000000 - upper_free
            lower_end = self.mod.FLOATING_ROM_LIMIT - 2 * 1024 * 1024

            fake_storage = {
                "_design_source": {"revision": "test"},
                "locales": {"en": 1200 * 1024, "ja": 400 * 1024, "zh-Hans": 400 * 1024},
            }

            def _fake_breakdown(prof, _st):
                if prof == "en-backup":
                    return {
                        "lower_floating_bytes": 1200 * 1024,
                        "upper_locale_bank_bytes": 0,
                        "total_storage_bytes": 1200 * 1024,
                    }
                return {
                    "lower_floating_bytes": 1200 * 1024,
                    "upper_locale_bank_bytes": 800 * 1024,
                    "total_storage_bytes": 2000 * 1024,
                }

            def _fake_run(cmd, *args, **kwargs):
                if cmd and "objcopy" in str(cmd[0]):
                    Path(cmd[-1]).write_bytes(elf_bins[str(cmd[-2])])
                    return mock.Mock(returncode=0, stdout="", stderr="")
                return real_run(cmd, *args, **kwargs)

            with (
                mock.patch.object(
                    self.mod,
                    "verify_rom_header",
                    side_effect=lambda p, **kw: {
                        "title": "GRADO RESTOR",
                        "game_code": "BE8E",
                        "size": 32 * 1024 * 1024,
                        "metadata": {
                            "config_fingerprint": f"fp-{p.parents[2].name}",
                            "enabled_locale_mask": (
                                0x07 if p.parents[2].name == "primary"
                                else 0x01 if p.parents[2].name == "en-backup"
                                else 0x03 if p.parents[2].name == "ja-backup"
                                else 0x05
                            ),
                            "default_locale": "en",
                            "default_locale_id": 0,
                        },
                    },
                ),
                mock.patch.object(self.mod.subprocess, "run", side_effect=_fake_run),
                mock.patch.object(
                    self.mod,
                    "_read_elf_sections",
                    side_effect=lambda elf, _r: _baseline_sections(),
                ),
                mock.patch.object(
                    self.mod,
                    "_read_elf_symbols",
                    side_effect=lambda elf, _n: _baseline_symbols(
                        elf.parents[2].name, floating_end=lower_end, locale_end=upper_end
                    ),
                ),
                mock.patch.object(self.mod, "measure_full_corpus_message_storage", return_value=fake_storage),
                mock.patch.object(self.mod, "compute_profile_full_corpus_storage", side_effect=_fake_breakdown),
                mock.patch.object(
                    self.mod,
                    "check_saved_unit_and_worldmap_capacities",
                    return_value={"status": "ok"},
                ),
            ):
                rep = self.mod.check_built_roms(base, repo_root=ROOT, design_repo=design_stub)
                prim = rep["profiles"]["primary"]
                self.assertEqual(
                    prim["rom_free_after_full_corpus_bytes"],
                    prim["lower_floating_free_after_full_corpus_bytes"]
                    + prim["upper_bank_free_after_full_corpus_bytes"],
                )

    def test_combined_huffman_recompression_charges_retained_corpus_enlargement(self) -> None:
        """PR #540 Review 6394523472 (4964704930): combined Huffman recompression captures
        retained-message enlargement when added manuscripts shift symbol frequencies,
        failing closed where standalone compression would overstate remaining ROM reserve."""
        # Skewed retained baseline A dominated by 'a' (1-bit codeword in standalone T_A),
        # paired with added manuscript B whose distinct bytes lengthen 'a' in combined T_{A+B}.
        skewed_existing_bytes = tuple(
            (f"{'a' * 200}{i:02x}\x00").encode("ascii") for i in range(160)
        )
        diverse_alphabet = "BCDEFGHIJKLMNOPQRSTUVWXYZ0123456789!@$%^&*()-_=+~?/<>bcdefghijklmnopqrstuvwxyz"
        shifted_manuscript_bytes = tuple(
            (
                "".join(diverse_alphabet[(i * 7 + j) % len(diverse_alphabet)] for j in range(140))
                + f"{i:03d}\x00"
            ).encode("ascii")
            for i in range(280)
        )

        # 1. Upper-bank build_catalog combined delta strictly exceeds standalone size.
        cat_delta = self.mod._measure_combined_catalog_delta(
            shifted_manuscript_bytes, skewed_existing_bytes
        )
        standalone_cat = cat_delta["compressed_bytes"] + cat_delta["huffman_table_bytes"]
        self.assertGreater(cat_delta["combined_delta_bytes"], standalone_cat)

        # 2. Lower-floating native textprocess.py combined delta strictly exceeds standalone size.
        defs_path = ROOT / "examples/restoration-of-grado/text/textdefs.txt"
        control_chars = self.mod.native_textprocess.load_control_chars(str(defs_path))
        skewed_existing_u16 = [
            self.mod.native_textprocess.text_to_utf8_u16_array(
                b[:-1].decode("ascii") + "[X]", control_chars, "native"
            )
            for b in skewed_existing_bytes
        ]
        nat_delta = self.mod._measure_native_english_textprocess(
            shifted_manuscript_bytes,
            repo_root=ROOT,
            existing_u16_messages=skewed_existing_u16,
        )
        standalone_nat = nat_delta["compressed_bytes"] + nat_delta["huffman_table_bytes"]
        self.assertGreater(nat_delta["combined_delta_bytes"], standalone_nat)

        # 3. compute_profile_full_corpus_storage fails closed if combined deltas are absent.
        incomplete_storage = {
            loc: {"entries": 10, "compressed_bytes": 100, "huffman_table_bytes": 40}
            for loc in ("en", "ja", "zh-Hans")
        }
        with self.assertRaisesRegex(self.mod.M0bQualificationError, "native_textprocess_combined_delta_bytes"):
            self.mod.compute_profile_full_corpus_storage("primary", incomplete_storage)
        incomplete_storage["en"]["native_textprocess_combined_delta_bytes"] = 140
        with self.assertRaisesRegex(self.mod.M0bQualificationError, "combined_delta_bytes"):
            self.mod.compute_profile_full_corpus_storage("primary", incomplete_storage)

        # 4. End-to-end check_built_roms: when ROM free space lies strictly between the
        #    unsafe standalone estimate and the true combined recompression delta,
        #    check_built_roms MUST reject both upper-bank and lower-floating reserves.
        fake_baseline = {
            "native_en_u16": tuple(tuple(u) for u in skewed_existing_u16),
            "native_en_metrics": self.mod._measure_native_english_u16(skewed_existing_u16),
            "catalogs": {
                loc: {"entries": skewed_existing_bytes}
                for loc in ("en", "ja", "zh-Hans")
            },
        }
        with tempfile.TemporaryDirectory(prefix="grado-m0b-4964704930-") as td:
            base = Path(td)
            design_stub = _make_complete_design_stub(self.mod, base / "design-shift")
            # Inject the diverse symbol-shifting prose into all 3 locales' CH00 script.
            shift_lines = [
                f"| CH00-SHIFT-{i:03d} | Test | "
                + "".join(diverse_alphabet[(i * 7 + j) % len(diverse_alphabet)] for j in range(140))
                + f"{i:03d} |"
                for i in range(280)
            ]
            shift_block = "\n".join(shift_lines) + "\n"
            first_ch = self.mod.REQUIRED_CHAPTER_SCRIPTS[0]
            for rel in (
                f"docs/05_scripts/locales/en/chapters/{first_ch}",
                f"docs/05_scripts/locales/ja/chapters/{first_ch}",
                f"docs/05_scripts/chapters/{first_ch}",
            ):
                p = design_stub / rel
                p.write_text(p.read_text(encoding="utf-8") + shift_block, encoding="utf-8")

            shift_storage = self.mod.measure_full_corpus_message_storage(
                design_stub,
                repo_root=ROOT,
                verify_git_revision=False,
                baseline=fake_baseline,
            )
            for loc in ("en", "ja", "zh-Hans"):
                self.assertGreater(
                    shift_storage[loc]["combined_delta_bytes"],
                    shift_storage[loc]["compressed_bytes"] + shift_storage[loc]["huffman_table_bytes"],
                    loc,
                )
            self.assertGreater(
                shift_storage["en"]["native_textprocess_combined_delta_bytes"],
                shift_storage["en"]["native_textprocess_compressed_bytes"]
                + shift_storage["en"]["native_textprocess_huffman_table_bytes"],
            )
            shift_bd = self.mod.compute_profile_full_corpus_storage("primary", shift_storage)
            shared_slots = shift_bd["shared_slot_count"]
            unsafe_lower = (
                shift_storage["en"]["native_textprocess_compressed_bytes"]
                + shift_storage["en"]["native_textprocess_huffman_table_bytes"]
                + self.mod.LEGACY_MSG_ROOT_BYTES
                + shared_slots * self.mod.LEGACY_MSG_POINTER_BYTES
            )
            unsafe_upper = (
                sum(
                    self.mod.GAME_LOCALIZATION_LOCALE_CATALOG_BYTES
                    + shared_slots * self.mod.GAME_LOCALIZATION_CATALOG_ENTRY_BYTES
                    + shift_storage[loc]["compressed_bytes"]
                    + shift_storage[loc]["huffman_table_bytes"]
                    for loc in ("en", "ja", "zh-Hans")
                )
                + self.mod.GAME_LOCALIZATION_CATALOG_TABLE_BYTES
            )
            self.assertGreater(shift_bd["lower_floating_bytes"], unsafe_lower)
            self.assertGreater(shift_bd["upper_locale_bank_bytes"], unsafe_upper)

            elf_bins: dict[str, bytes] = {}
            for prof in self.mod.EXPECTED_RELEASE_PROFILES:
                art = base / "projects/restoration-of-grado" / prof / "release/aapcs"
                art.mkdir(parents=True, exist_ok=True)
                img = bytearray(b"\x00" * (EPOCH_ROM_OFFSET + 0x100))
                struct.pack_into("<H", img, EPOCH_ROM_OFFSET, 256)
                elf_bins[prof] = bytes(img)
                (art / "fireemblem8.elf").write_bytes(b"\x7fELF" + b"\x00" * 60)
                (art / "fireemblem8.gba").write_bytes(bytes(img) + b"\xff" * (32 * 1024 * 1024 - len(img)))

            real_run = subprocess.run

            def _fake_objcopy(cmd: list[str], **kw: Any) -> Any:
                if cmd and "objcopy" in str(cmd[0]):
                    out_path = Path(cmd[-1])
                    elf_path = Path(cmd[-2])
                    out_path.write_bytes(elf_bins[elf_path.parents[2].name])
                    return mock.Mock(returncode=0, stdout="", stderr="")
                return real_run(cmd, **kw)

            def _fake_verify_hdr(rom_path: Path, **_kw: Any) -> dict[str, Any]:
                prof = rom_path.parents[2].name
                return {
                    "title": "GRADO RESTOR",
                    "game_code": "BE8E",
                    "size": 32 * 1024 * 1024,
                    "metadata": {
                        "config_fingerprint": f"fp-{prof}",
                        "enabled_locale_mask": (
                            0x07 if prof == "primary"
                            else 0x01 if prof == "en-backup"
                            else 0x03 if prof == "ja-backup"
                            else 0x05
                        ),
                        "default_locale": "en",
                        "default_locale_id": 0,
                    },
                }

            # Upper-bank squeeze: passes unsafe standalone estimate, fails combined delta.
            mid_upper_needed = (unsafe_upper + shift_bd["upper_locale_bank_bytes"]) // 2
            tight_upper_end = 0x0A000000 - (
                self.mod.M1_TO_M8_REMAINING_ROM_RESERVE_BYTES + mid_upper_needed
            )
            with (
                mock.patch.object(self.mod, "_load_existing_linked_catalog_baseline", return_value=fake_baseline),
                mock.patch.object(
                    self.mod,
                    "_verify_design_repo_checkout",
                    return_value={"revision": "0" * 40, "clean": True},
                ),
                mock.patch.object(self.mod, "verify_rom_header", side_effect=_fake_verify_hdr),
                mock.patch.object(self.mod.subprocess, "run", side_effect=_fake_objcopy),
                mock.patch.object(self.mod, "_read_elf_sections", side_effect=lambda e, _r: _baseline_sections()),
                mock.patch.object(
                    self.mod,
                    "_read_elf_symbols",
                    side_effect=lambda e, _n: _baseline_symbols(e.parents[2].name, locale_end=tight_upper_end),
                ),
                mock.patch.object(
                    self.mod, "check_saved_unit_and_worldmap_capacities", return_value={"status": "ok"}
                ),
            ):
                with self.assertRaisesRegex(self.mod.M0bQualificationError, "upper 32 MiB locale bank headroom"):
                    self.mod.check_built_roms(base, repo_root=ROOT, design_repo=design_stub, render_probe_passed=True)

            # Lower-floating squeeze: passes unsafe standalone estimate, fails combined delta.
            mid_lower_needed = (unsafe_lower + shift_bd["lower_floating_bytes"]) // 2
            tight_lower_end = 0x08C00000 - (
                self.mod.LOWER_FLOATING_CODE_RESERVE_BYTES + mid_lower_needed
            )
            with (
                mock.patch.object(self.mod, "_load_existing_linked_catalog_baseline", return_value=fake_baseline),
                mock.patch.object(
                    self.mod,
                    "_verify_design_repo_checkout",
                    return_value={"revision": "0" * 40, "clean": True},
                ),
                mock.patch.object(self.mod, "verify_rom_header", side_effect=_fake_verify_hdr),
                mock.patch.object(self.mod.subprocess, "run", side_effect=_fake_objcopy),
                mock.patch.object(self.mod, "_read_elf_sections", side_effect=lambda e, _r: _baseline_sections()),
                mock.patch.object(
                    self.mod,
                    "_read_elf_symbols",
                    side_effect=lambda e, _n: _baseline_symbols(e.parents[2].name, floating_end=tight_lower_end),
                ),
                mock.patch.object(
                    self.mod, "check_saved_unit_and_worldmap_capacities", return_value={"status": "ok"}
                ),
            ):
                with self.assertRaisesRegex(self.mod.M0bQualificationError, "lower floating ROM headroom after native English"):
                    self.mod.check_built_roms(base, repo_root=ROOT, design_repo=design_stub, render_probe_passed=True)

    def test_project_msg_header_is_order_only_on_included_header_deps(self) -> None:
        """Project msg_data.c / msg.h must use a non-grouped two-step FORCE chain and keep
        msg.h order-only on included .headers.d files (preventing GNU Make 4.3 Savannah #57962
        infinite remake-restart loops on src/msg_data.headers.d) while remaining a normal
        prerequisite on .o targets."""
        probe_root = "build/grado-m0b-header-dep-probe"
        prefix = f"{probe_root}/projects/restoration-of-grado/primary/debug/aapcs"
        msg_c = f"{prefix}/generated/text/msg_data.c"
        msg_h = f"{prefix}/generated/text/include/constants/msg.h"
        hdr_dep_target = f"{prefix}/src/main.headers.d:"
        obj_target = f"{prefix}/src/main.o:"
        proc = subprocess.run(
            [
                "make", "--no-print-directory", "-p", "-q",
                "NODEP=1", "MODERN_DRY_RUN=1",
                "FE8_PROJECT=restoration-of-grado",
                "FE8_PROJECT_PROFILE=primary",
                f"MODERN_BUILD_ROOT={probe_root}",
                "MODERN_CONFIG=debug", "MODERN_ABI=aapcs",
                "expansion-modern-rom",
            ],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=False,
        )
        # make -p -q returns 0, 1, or 2 (1 = out of date); rule database is printed to stdout.
        self.assertIn(proc.returncode, (0, 1), proc.stderr)
        lines = proc.stdout.splitlines()
        msg_h_line = next((ln for ln in lines if ln.startswith(f"{msg_h}:")), None)
        msg_c_line = next((ln for ln in lines if ln.startswith(f"{msg_c}:")), None)
        hdr_line = next((ln for ln in lines if ln.startswith(hdr_dep_target)), None)
        obj_line = next((ln for ln in lines if ln.startswith(obj_target)), None)
        self.assertIsNotNone(msg_h_line, "missing parsed Make rule for project msg.h")
        self.assertIsNotNone(msg_c_line, "missing parsed Make rule for project msg_data.c")
        self.assertIsNotNone(hdr_line, "missing parsed Make rule for main.headers.d")
        self.assertIsNotNone(obj_line, "missing parsed Make rule for main.o")

        # Non-grouped two-step chain: msg.h depends on msg_data.c rather than sharing "&:" with FORCE.
        self.assertIn(msg_c, msg_h_line.split(":", 1)[1].split())
        self.assertNotIn("Also makes:", "\n".join(
            lines[max(0, lines.index(msg_c_line) - 2):lines.index(msg_c_line) + 6]
        ))

        hdr_prereqs = hdr_line.split(":", 1)[1]
        hdr_normal, _, hdr_order_only = hdr_prereqs.partition("|")
        self.assertNotIn(msg_h, hdr_normal.split())
        self.assertIn(msg_h, hdr_order_only.split())

        obj_prereqs = obj_line.split(":", 1)[1]
        obj_normal, _, _ = obj_prereqs.partition("|")
        self.assertIn(msg_h, obj_normal.split())


if __name__ == "__main__":
    unittest.main()
