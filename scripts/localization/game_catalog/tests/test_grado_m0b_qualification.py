"""Unit and contract tests for Restoration of Grado M0B qualification (#328 / TC-GRADO-M0B-001)."""

from __future__ import annotations

import importlib.util
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[4]
M0B_SCRIPT = ROOT / "examples/restoration-of-grado/m0b/qualify_m0b.py"


def _load_m0b():
    spec = importlib.util.spec_from_file_location("grado_m0b_qualify", M0B_SCRIPT)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _make_fake_rom_tree(base: Path, *, rom_title: bytes = b"GRADO RESTOR", rom_size: int = 32 * 1024 * 1024) -> None:
    hdr = bytearray(0xC0)
    hdr[0xA0 : 0xA0 + len(rom_title)] = rom_title
    for prof in ("primary", "en-backup", "ja-backup", "zh-Hans-backup"):
        art = base / "projects/restoration-of-grado" / prof / "release/aapcs"
        art.mkdir(parents=True, exist_ok=True)
        (art / "fireemblem8.elf").write_bytes(b"\x7fELF")
        rom = art / "fireemblem8.gba"
        with rom.open("wb") as fh:
            fh.write(hdr)
            fh.truncate(rom_size)


def _baseline_sections(*, rom_used: int = 19_000_000, ewram_used: int = 260_000, iwram_used: int = 27_800) -> list[dict]:
    return [
        {"name": ".text", "type": "PROGBITS", "addr": 0x08000000, "offset": 0, "size": rom_used, "flags": "AX"},
        {"name": "ewram_data", "type": "NOBITS", "addr": 0x02000000, "offset": 0, "size": ewram_used, "flags": "WA"},
        {"name": "iwram_data", "type": "NOBITS", "addr": 0x03000000, "offset": 0, "size": iwram_used, "flags": "WA"},
    ]


def _baseline_symbols(prof: str) -> dict[str, tuple[int, int]]:
    syms: dict[str, tuple[int, int]] = {
        "gPlaySt": (0x0202BCF0, 76),
        "gUnitArrayBlue": (0x0202BE4C, 4464),
        "gUnitArrayRed": (0x0202CFBC, 3600),
        "gUnitArrayGreen": (0x0202DDCC, 1440),
        "gBattleActor": (0x0203A4EC, 128),
        "gBattleTarget": (0x0203A56C, 128),
        "gGMData": (0x03005280, 164),
        "gPermanentFlagBits": (0x03005250, 32),
        "gChapterFlagBits": (0x03005270, 16),
        "GradoState_ValidateCampaign": (0x08001000, 100),
        "GradoState_PreflightNativeSave": (0x08001100, 100),
        "GradoState_ApplyLoadRecovery": (0x08001200, 100),
        "GradoState_ResolveEnding": (0x08001300, 100),
    }
    if prof in ("primary", "ja-backup"):
        syms["gLocalizedFontJaSystemWidths"] = (0x08800000, 1497)
        syms["gLocalizedFontJaTalkWidths"] = (0x08810000, 1889)
    if prof in ("primary", "zh-Hans-backup"):
        syms["gLocalizedFontZhHansSystemWidths"] = (0x08820000, 1857)
        syms["gLocalizedFontZhHansTalkWidths"] = (0x08830000, 2585)
    return syms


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
        self.assertEqual(corpus_rep["segment_count"], 121)
        self.assertEqual(corpus_rep["lqa_status"], "ai-lqa-accepted")
        self.assertEqual(
            corpus_rep["authored_original_portraits"],
            ["CHAR-ODO", "CHAR-PERRIN", "CHAR-RODERICH", "NPC-CH02-INGRID"],
        )
        for loc in ("en", "ja", "zh-Hans"):
            self.assertEqual(corpus_rep["huffman_roundtrip"][loc]["segments"], 121)
            self.assertGreater(corpus_rep["huffman_roundtrip"][loc]["compressed_bytes"], 0)

    def test_rom_budget_parity_and_negative_controls(self):
        M0bQualificationError = self.mod.M0bQualificationError
        with tempfile.TemporaryDirectory(prefix="grado-m0b-test-") as tmp:
            base = Path(tmp)
            _make_fake_rom_tree(base)

            def _prof_of(elf: Path) -> str:
                return elf.parents[2].name

            # 1. Positive control: all 4 profiles satisfy budgets, parity, and CJK font isolation.
            with (
                mock.patch.object(self.mod, "_read_elf_sections", side_effect=lambda elf, _r: _baseline_sections()),
                mock.patch.object(self.mod, "_read_elf_symbols", side_effect=lambda elf, _n: _baseline_symbols(_prof_of(elf))),
            ):
                rep = self.mod.check_built_roms(base, repo_root=ROOT)
            self.assertEqual(rep["go_decision"], "primary")
            self.assertFalse(rep["contingency_required"])
            self.assertFalse(rep["profiles"]["en-backup"]["has_ja_cjk_font"])
            self.assertFalse(rep["profiles"]["en-backup"]["has_zh_hans_cjk_font"])
            self.assertTrue(rep["profiles"]["primary"]["has_ja_cjk_font"])
            self.assertTrue(rep["profiles"]["primary"]["has_zh_hans_cjk_font"])

            # 2. Negative control: ROM free headroom below M1-M8 reserve must fail loudly.
            with (
                mock.patch.object(
                    self.mod,
                    "_read_elf_sections",
                    side_effect=lambda elf, _r: _baseline_sections(rom_used=30 * 1024 * 1024),
                ),
                mock.patch.object(self.mod, "_read_elf_symbols", side_effect=lambda elf, _n: _baseline_symbols(_prof_of(elf))),
            ):
                with self.assertRaisesRegex(M0bQualificationError, "ROM headroom"):
                    self.mod.check_built_roms(base, repo_root=ROOT)

            # 3. Negative control: IWRAM stack headroom overflow must fail loudly.
            with (
                mock.patch.object(
                    self.mod,
                    "_read_elf_sections",
                    side_effect=lambda elf, _r: _baseline_sections(iwram_used=0x7D00),
                ),
                mock.patch.object(self.mod, "_read_elf_symbols", side_effect=lambda elf, _n: _baseline_symbols(_prof_of(elf))),
            ):
                with self.assertRaisesRegex(M0bQualificationError, "IWRAM stack headroom"):
                    self.mod.check_built_roms(base, repo_root=ROOT)

            # 4. Negative control: non-locale symbol size drift between primary and ja-backup fails parity.
            def _drifted_syms(elf: Path, _n: str):
                s = _baseline_symbols(_prof_of(elf))
                if _prof_of(elf) == "ja-backup":
                    s["gUnitArrayBlue"] = (0x0202BE4C, 4392)
                return s

            with (
                mock.patch.object(self.mod, "_read_elf_sections", side_effect=lambda elf, _r: _baseline_sections()),
                mock.patch.object(self.mod, "_read_elf_symbols", side_effect=_drifted_syms),
            ):
                with self.assertRaisesRegex(M0bQualificationError, "non-locale symbol size parity drift"):
                    self.mod.check_built_roms(base, repo_root=ROOT)

            # 5. Negative control: leaked CJK font table in en-backup must fail loudly.
            def _leaked_cjk(elf: Path, _n: str):
                s = _baseline_symbols(_prof_of(elf))
                if _prof_of(elf) == "en-backup":
                    s["gLocalizedFontJaSystemWidths"] = (0x08800000, 1497)
                    s["gLocalizedFontJaTalkWidths"] = (0x08810000, 1889)
                return s

            with (
                mock.patch.object(self.mod, "_read_elf_sections", side_effect=lambda elf, _r: _baseline_sections()),
                mock.patch.object(self.mod, "_read_elf_symbols", side_effect=_leaked_cjk),
            ):
                with self.assertRaisesRegex(M0bQualificationError, "ja font presence True != expected False"):
                    self.mod.check_built_roms(base, repo_root=ROOT)


if __name__ == "__main__":
    unittest.main()
