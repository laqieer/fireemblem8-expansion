"""Automated verification for Restoration of Grado project CJK fonts (#326, TC-GRADO-CJK-FONTS-001)."""

from __future__ import annotations

import importlib.util
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
GRADO_FONT_SCRIPT = ROOT / "examples/restoration-of-grado/fonts/build_grado_fonts.py"
GRADO_FONT_ASSET_ROOT = ROOT / "graphics/fonts/grado"
GRADO_FONT_META_ROOT = ROOT / "examples/restoration-of-grado/fonts"


def _load_grado_font_module():
    spec = importlib.util.spec_from_file_location("grado_build_fonts", GRADO_FONT_SCRIPT)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _copy_grado_font_tree(dst_root: Path) -> None:
    shutil.copytree(GRADO_FONT_ASSET_ROOT, dst_root / "graphics/fonts/grado")
    shutil.copytree(GRADO_FONT_META_ROOT, dst_root / "examples/restoration-of-grado/fonts")
    shutil.copytree(ROOT / "fonts/cjk/corpora", dst_root / "fonts/cjk/corpora")


def _resolve_tool(env_var: str, default_name: str) -> str | None:
    configured = os.environ.get(env_var)
    if configured:
        return configured if (Path(configured).is_file() or shutil.which(configured)) else None
    return shutil.which(default_name)


class GradoCjkFontTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.mod = _load_grado_font_module()

    def test_committed_grado_fonts_pass_offline_check_cli_and_cover_full_corpus(self):
        # Exercise the documented CLI entrypoint as well as the Python API.
        cli_res = subprocess.run(
            [sys.executable, str(GRADO_FONT_SCRIPT), "check", "--root", str(ROOT)],
            cwd=ROOT,
            capture_output=True,
            text=True,
        )
        self.assertEqual(cli_res.returncode, 0, cli_res.stdout + cli_res.stderr)
        self.assertIn("OK: verified Grado CJK fonts", cli_res.stdout)

        manifest = self.mod.check_grado_fonts(ROOT)
        self.assertEqual(manifest["project"], "restoration-of-grado")
        self.assertEqual(manifest["latin_path"], "inherited unchanged (src/fontgrp-data.c)")
        self.assertEqual(
            manifest["sources"]["fehrr_priority"]["policy"],
            self.mod.FEHRR_PRIORITY_POLICY,
        )
        tier_counts = manifest["sources"]["fehrr_priority"]["selection_counts"]
        self.assertGreater(tier_counts.get("same-game", 0), 6500)

        assets = manifest["assets"]
        self.assertEqual(set(assets), {"ja.system", "ja.talk", "zh-Hans.system", "zh-Hans.talk"})

        # Verify FEHRR-first priority: >=99% FEHRR coverage and FEBuilder fallback strictly >0 for gaps.
        total_glyphs = 0
        total_fehrr = 0
        total_fb = 0
        for prefix, rec in assets.items():
            sp = rec["source_priority"]
            total_glyphs += rec["glyph_count"]
            total_fehrr += sp["fehrr_glyph_count"]
            total_fb += sp["febuilder_fallback_glyph_count"]
            self.assertEqual(
                sp["fehrr_glyph_count"] + sp["febuilder_fallback_glyph_count"],
                rec["glyph_count"],
            )
            bm = (ROOT / rec["bitmap"]["path"]).read_bytes()
            for i in range(rec["glyph_count"]):
                self.assertTrue(any(bm[i * 64:(i + 1) * 64]), f"{prefix} glyph index {i} is blank")

        self.assertEqual(sum(tier_counts.values()), total_fehrr)
        self.assertGreater(total_glyphs, 7000)
        self.assertGreater(total_fehrr / total_glyphs, 0.99)
        self.assertGreater(total_fb, 0)

        # Verify player-visible Grado-specific scalars across chapter titles, choice labels, system notices, and dialogue.
        def _scalar_set(prefix: str) -> set[int]:
            cp = (ROOT / assets[prefix]["codepoints"]["path"]).read_bytes()
            return set(struct.unpack(f"<{len(cp) // 4}I", cp))

        for ch in ("葬", "摄", "宪", "盐", "烬"):
            self.assertIn(ord(ch), _scalar_set("zh-Hans.talk"), f"missing Grado zh-Hans.talk scalar {ch}")
        for ch in ("审", "灾", "摊", "遣", "央", "驻", "医", "拒", "枢", "擒", "莫", "震", "赔", "偿", "党", "辟"):
            self.assertIn(ord(ch), _scalar_set("zh-Hans.system"), f"missing Grado zh-Hans.system scalar {ch}")
        for ch in ("葬", "儀", "摂", "憲", "塩", "島"):
            self.assertIn(ord(ch), _scalar_set("ja.talk"), f"missing Grado ja.talk scalar {ch}")
        for ch in ("紙", "節", "旧", "塩", "罪", "冬", "饉", "侵", "亀", "裂", "六", "抑", "料", "築"):
            self.assertIn(ord(ch), _scalar_set("ja.system"), f"missing Grado ja.system scalar {ch}")

        # Verify editorial metadata characters did NOT leak into fallback corpora.
        ja_talk_set = _scalar_set("ja.talk")
        self.assertNotIn(ord("旁"), ja_talk_set, "editorial marker character 旁 leaked into ja.talk")

        # Verify ROM budget stays well within 32 MiB across primary and bilingual backups.
        budget = manifest["rom_budget"]
        self.assertEqual(
            budget["primary_trilingual_en_ja_zh_bytes"],
            budget["backup_bilingual_en_ja_bytes"] + budget["backup_bilingual_en_zh_hans_bytes"],
        )
        self.assertLess(budget["primary_trilingual_en_ja_zh_bytes"], 1024 * 1024)

    def test_negative_controls_detect_tampered_bitmap_width_corpus_fallback_gate_and_baseline(self):
        CjkFontError = self.mod.CjkFontError
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)

            # 1a. Raw .2bpp tamper triggers outer SHA-256 drift check.
            d = base / "tamper_bitmap_sha"
            _copy_grado_font_tree(d)
            bm_path = d / "graphics/fonts/grado/ja.talk.glyphs.2bpp"
            raw = bytearray(bm_path.read_bytes())
            raw[0] ^= 0xFF
            bm_path.write_bytes(bytes(raw))
            with self.assertRaisesRegex(CjkFontError, "SHA-256 drift"):
                self.mod.check_grado_fonts(d)

            # 1b. FEHRR-backed .2bpp tamper WITH updated manifest SHA-256 hits FEHRR lock check!
            d = base / "tamper_bitmap_lock"
            _copy_grado_font_tree(d)
            bm_path = d / "graphics/fonts/grado/ja.system.glyphs.2bpp"
            raw = bytearray(bm_path.read_bytes())
            raw[0] ^= 0xFF
            bm_path.write_bytes(bytes(raw))
            mp = d / "graphics/fonts/grado/manifest.json"
            mdoc = json.loads(mp.read_text(encoding="utf-8"))
            mdoc["assets"]["ja.system"]["bitmap"]["sha256"] = self.mod.sha256_bytes(bytes(raw))
            mp.write_bytes(self.mod.json_bytes(mdoc))
            with self.assertRaisesRegex(CjkFontError, "FEHRR glyph .* drifted from lock"):
                self.mod.check_grado_fonts(d)

            # 2a. Raw .widths.u8 tamper triggers outer SHA-256 drift check.
            d = base / "tamper_width_sha"
            _copy_grado_font_tree(d)
            w_path = d / "graphics/fonts/grado/zh-Hans.system.widths.u8"
            wraw = bytearray(w_path.read_bytes())
            wraw[0] = 0
            w_path.write_bytes(bytes(wraw))
            with self.assertRaisesRegex(CjkFontError, "SHA-256 drift"):
                self.mod.check_grado_fonts(d)

            # 2b. Out-of-range width (0) WITH updated manifest SHA-256 hits 1..16 range check!
            d = base / "tamper_width_range"
            _copy_grado_font_tree(d)
            w_path = d / "graphics/fonts/grado/zh-Hans.system.widths.u8"
            wraw = bytearray(w_path.read_bytes())
            wraw[0] = 0
            w_path.write_bytes(bytes(wraw))
            mp = d / "graphics/fonts/grado/manifest.json"
            mdoc = json.loads(mp.read_text(encoding="utf-8"))
            mdoc["assets"]["zh-Hans.system"]["widths"]["sha256"] = self.mod.sha256_bytes(bytes(wraw))
            mp.write_bytes(self.mod.json_bytes(mdoc))
            with self.assertRaisesRegex(CjkFontError, "invalid width outside 1..16"):
                self.mod.check_grado_fonts(d)

            # 2c. In-range width change WITH updated manifest SHA-256 hits FEHRR lock width check!
            d = base / "tamper_width_lock"
            _copy_grado_font_tree(d)
            w_path = d / "graphics/fonts/grado/zh-Hans.system.widths.u8"
            wraw = bytearray(w_path.read_bytes())
            # Tamper the last glyph (a FEHRR-backed Han character, not index 0 fallback U+00A7).
            wraw[-1] = 16 if wraw[-1] != 16 else 15
            w_path.write_bytes(bytes(wraw))
            mp = d / "graphics/fonts/grado/manifest.json"
            mdoc = json.loads(mp.read_text(encoding="utf-8"))
            mdoc["assets"]["zh-Hans.system"]["widths"]["sha256"] = self.mod.sha256_bytes(bytes(wraw))
            mp.write_bytes(self.mod.json_bytes(mdoc))
            with self.assertRaisesRegex(CjkFontError, "FEHRR glyph .* drifted from lock"):
                self.mod.check_grado_fonts(d)

            # 3. Tampered Grado corpus scalar fails corpus SHA-256 check.
            d = base / "tamper_grado_corpus"
            _copy_grado_font_tree(d)
            c_path = d / "examples/restoration-of-grado/fonts/corpora/ja.system.txt"
            c_path.write_text(c_path.read_text(encoding="utf-8") + "\u9F9F", encoding="utf-8")
            with self.assertRaisesRegex(CjkFontError, "corpus SHA-256 drift"):
                self.mod.check_grado_fonts(d)

            # 4. Tampered fallback-corpora file fails fallback-corpus verification.
            d = base / "tamper_fallback_corpus"
            _copy_grado_font_tree(d)
            fb_path = d / "examples/restoration-of-grado/fonts/fallback-corpora/ja.talk.txt"
            fb_path.write_text(fb_path.read_text(encoding="utf-8") + "\u9F9F", encoding="utf-8")
            with self.assertRaisesRegex(CjkFontError, "fallback corpus SHA-256 drift"):
                self.mod.check_grado_fonts(d)

            # 4b. FEBuilder fallback .2bpp tamper WITH updated manifest SHA-256 hits generation-report check!
            d = base / "tamper_fallback_bitmap_report"
            _copy_grado_font_tree(d)
            cp_bytes = (d / "graphics/fonts/grado/ja.system.codepoints.u32le").read_bytes()
            scalars = struct.unpack(f"<{len(cp_bytes) // 4}I", cp_bytes)
            fb_idx = scalars.index(0x9949)  # 饉: FEBuilder fallback glyph in ja.system
            bm_path = d / "graphics/fonts/grado/ja.system.glyphs.2bpp"
            raw = bytearray(bm_path.read_bytes())
            raw[fb_idx * 64] ^= 0xFF
            bm_path.write_bytes(bytes(raw))
            mp = d / "graphics/fonts/grado/manifest.json"
            mdoc = json.loads(mp.read_text(encoding="utf-8"))
            mdoc["assets"]["ja.system"]["bitmap"]["sha256"] = self.mod.sha256_bytes(bytes(raw))
            mp.write_bytes(self.mod.json_bytes(mdoc))
            with self.assertRaisesRegex(CjkFontError, r"FEBuilder fallback glyph U\+9949 drifted from generation report"):
                self.mod.check_grado_fonts(d)

            # 4c. FEBuilder fallback .widths.u8 tamper WITH updated manifest SHA-256 hits generation-report check!
            d = base / "tamper_fallback_width_report"
            _copy_grado_font_tree(d)
            w_path = d / "graphics/fonts/grado/ja.system.widths.u8"
            wraw = bytearray(w_path.read_bytes())
            wraw[fb_idx] = 16 if wraw[fb_idx] != 16 else 15
            w_path.write_bytes(bytes(wraw))
            mp = d / "graphics/fonts/grado/manifest.json"
            mdoc = json.loads(mp.read_text(encoding="utf-8"))
            mdoc["assets"]["ja.system"]["widths"]["sha256"] = self.mod.sha256_bytes(bytes(wraw))
            mp.write_bytes(self.mod.json_bytes(mdoc))
            with self.assertRaisesRegex(CjkFontError, r"FEBuilder fallback glyph U\+9949 drifted from generation report"):
                self.mod.check_grado_fonts(d)

            # 5. Corrupted FEBuilder gate outcome fails loudly.
            d = base / "bad_gate"
            _copy_grado_font_tree(d)
            gates_p = d / "examples/restoration-of-grado/fonts/febuilder-gates.json"
            gdoc = json.loads(gates_p.read_text(encoding="utf-8"))
            gdoc["gates"]["roundtrip"]["outcomes"] = [{"kind": "Mismatch"}]
            gates_raw = self.mod.json_bytes(gdoc)
            gates_p.write_bytes(gates_raw)
            mp = d / "graphics/fonts/grado/manifest.json"
            mdoc = json.loads(mp.read_text(encoding="utf-8"))
            mdoc["sources"]["febuilder_gates"]["sha256"] = self.mod.sha256_bytes(gates_raw)
            mp.write_bytes(self.mod.json_bytes(mdoc))
            with self.assertRaisesRegex(CjkFontError, "roundtrip.*failed"):
                self.mod.check_grado_fonts(d)

            # 5b. Replacing generate/validate/roundtrip tree hashes with matching fake 64-hex
            #     values + refreshing the outer gate-file digest still fails against gen_report.
            d = base / "fake_gate_tree_hashes"
            _copy_grado_font_tree(d)
            gates_p = d / "examples/restoration-of-grado/fonts/febuilder-gates.json"
            gdoc = json.loads(gates_p.read_text(encoding="utf-8"))
            for mode_key in ("generate", "validate", "roundtrip"):
                gdoc["gates"][mode_key]["full_tree_sha256"] = "a" * 64
                gdoc["gates"][mode_key]["payload_tree_sha256"] = "b" * 64
            gates_raw = self.mod.json_bytes(gdoc)
            gates_p.write_bytes(gates_raw)
            mp = d / "graphics/fonts/grado/manifest.json"
            mdoc = json.loads(mp.read_text(encoding="utf-8"))
            mdoc["sources"]["febuilder_gates"]["sha256"] = self.mod.sha256_bytes(gates_raw)
            mp.write_bytes(self.mod.json_bytes(mdoc))
            with self.assertRaisesRegex(CjkFontError, "diverged from generation report"):
                self.mod.check_grado_fonts(d)

            # 6. Dropping a framework baseline scalar fails superset check.
            d = base / "missing_fw_base"
            _copy_grado_font_tree(d)
            fw_p = d / "fonts/cjk/corpora/ja.system.txt"
            fw_p.write_text(fw_p.read_text(encoding="utf-8") + "\u9F9F", encoding="utf-8")
            with self.assertRaisesRegex(CjkFontError, "framework baseline scalar"):
                self.mod.check_grado_fonts(d)

    def test_extractor_covers_required_surfaces_and_excludes_editorial_metadata(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "design"
            (repo / "docs/05_scripts/locales/ja/chapters").mkdir(parents=True)
            (repo / "docs/05_scripts/chapters").mkdir(parents=True)
            (repo / "docs/05_scripts/supports").mkdir(parents=True)
            (repo / "docs/01_reference").mkdir(parents=True)

            # JA chapter with heading title, header metadata (excluded), fenced dialogue + ＜系统＞ + inline （旁白） + colon narration, and un-backticked choice table.
            (repo / "docs/05_scripts/locales/ja/chapters/CH11_SCRIPT.md").write_text(
                "# CH11 - 飢饉の冬\n"
                "状態：草稿（既読対象外）\n\n"
                "| Direction | Label | Preview |\n|---|---|---|\n"
                "| CENTRAL | 築城 | 抑止料 |\n\n"
                "```text\n"
                "＜系统＞半島の被災地が救済候補になった。\n"
                "（旁白）夜明け：曙光。\n"
                "杜塞尔[肖像:沉痛]：アメリア！<停顿>（旁白）<换行>光。\n"
                "```\n",
                encoding="utf-8",
            )
            # ZH chapter with scene metadata (excluded), fenced 对白 (＜系统＞ + in-dialogue · choice + colon narration), and 选项与分支.
            (repo / "docs/05_scripts/chapters/CH18_SCRIPT.md").write_text(
                "# CH-18 摄政之终\n\n"
                "```text\n"
                "场景 ID：SCN-TEST\n"
                "镜头／单位动作：镜头移至北闸§→≈\n"
                "对白：\n"
                "  ＜系统＞目标：守住广场。\n"
                "  〔通用〕（旁白）黎明：曙光。\n"
                "  ＜选择＞\n"
                "    · 生擒 → 设:STATE-X=CAPTURED\n"
                "  阿米莉娅[肖像:凝重]：前路在脚下。<换行>\n"
                "选项与分支：\n"
                "  ＜选择＞\n"
                "    · 强枢续存（默认） → 设:STATE-DIR=CENTRAL\n"
                "  ＜复确认＞是/否（不可逆）\n"
                "事件效果：移除单位\n"
                "```\n",
                encoding="utf-8",
            )
            (repo / "docs/05_scripts/supports/SUPPORT_001.md").write_text("```text\n对白：\n  友：好。\n```\n", encoding="utf-8")
            (repo / "docs/05_scripts/ENDING_SCRIPTS.md").write_text("```text\n对白：\n  （旁白）终。\n```\n", encoding="utf-8")
            (repo / "docs/05_scripts/locales/EARLY_UI_TEXT.md").write_text(
                "| Owner | Surface | zh-Hans | en | ja |\n|---|---|---|---|---|\n"
                "| `CH-00` | Title | 葬礼 | Funeral | 葬儀 |\n",
                encoding="utf-8",
            )
            # §2 player-facing lore term included; §7 internal system table excluded.
            (repo / "docs/01_reference/TERMINOLOGY_AND_NAMING.md").write_text(
                "## 2. 世界与国家\n| 术语 | 英文 |\n|---|---|\n| 赔款 | Reparations |\n\n"
                "## 7. 游戏与系统术语\n| 术语 | 英文 |\n|---|---|\n| 內部键 | InternalKey |\n",
                encoding="utf-8",
            )

            subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
            subprocess.run(["git", "config", "user.email", "test@example.invalid"], cwd=repo, check=True)
            subprocess.run(["git", "config", "user.name", "Test"], cwd=repo, check=True)
            subprocess.run(["git", "add", "."], cwd=repo, check=True)
            subprocess.run(["git", "commit", "-q", "-m", "fixture"], cwd=repo, check=True)

            sets, meta = self.mod._extract_design_corpus(repo)
            self.assertEqual(meta["ja_files"], 1)
            self.assertEqual(meta["zh_files"], 3)
            self.assertEqual(meta["ui_rows"], 1)

            # Exact style-specific scalar sets (positive coverage + strict exclusion of metadata/editorial/controls).
            expected_ja_system = {
                ord(ch)
                for ch in (
                    "飢饉の冬"  # chapter title
                    "築城"  # un-backticked choice label
                    "抑止料"  # un-backticked choice preview (box_dialogue_192 system premeasurement)
                    "半島の被災地が救済候補になった。"  # ＜系统＞ notice
                    "夜明け：曙光。"  # colon narration after （旁白） (box_dialogue_192 system premeasurement)
                    "葬儀"  # EARLY_UI_TEXT ja column
                )
            }
            expected_ja_talk = expected_ja_system | {
                ord(ch)
                for ch in (
                    "アメリア！光。"  # dialogue after speaker[肖像:沉痛]： with <停顿>（旁白）<换行> stripped
                )
            }
            expected_zh_system = {
                ord(ch)
                for ch in (
                    "摄政之终"  # chapter title
                    "目标：守住广场。"  # ＜系统＞ notice
                    "生擒"  # in-dialogue · choice
                    "强枢续存"  # 选项与分支 · choice with （默认） stripped
                    "是否"  # ＜复确认＞
                    "黎明：曙光。"  # colon narration after 〔通用〕（旁白） (box_dialogue_192 system premeasurement)
                    "终。"  # ending narration (ending_details.c system font)
                    "葬礼"  # EARLY_UI_TEXT zh-Hans column
                    "赔款"  # TERMINOLOGY_AND_NAMING §2 lore term (§7 excluded)
                )
            }
            expected_zh_talk = expected_zh_system | {
                ord(ch)
                for ch in (
                    "前路在脚下。"  # dialogue with [肖像:凝重] and <换行> stripped
                    "好。"  # support dialogue
                )
            }
            self.assertEqual(sets["ja"]["system"], expected_ja_system)
            self.assertEqual(sets["ja"]["talk"], expected_ja_talk)
            self.assertEqual(sets["zh-Hans"]["system"], expected_zh_system)
            self.assertEqual(sets["zh-Hans"]["talk"], expected_zh_talk)

    def test_non_nfc_scalars_preserved_and_independent_generation_determinism_checked(self):
        # 1. Non-NFC input preserves raw runtime-encoded scalars (U+304B, U+3099), never NFC-folds to U+304C.
        non_nfc = "か\u3099"
        self.assertEqual(self.mod._non_ascii_glyphs(non_nfc), {0x304B, 0x3099})
        with tempfile.TemporaryDirectory() as tmp:
            cat_dir = Path(tmp)
            (cat_dir / "bindings.json").write_text(
                json.dumps({"segments": [{"segment_id": "SCN-NON-NFC", "renderer": "talk_dialogue_240"}]}),
                encoding="utf-8",
            )
            (cat_dir / "catalog.ja.json").write_text(
                json.dumps({"strings": {"SCN-NON-NFC": non_nfc}}, ensure_ascii=False),
                encoding="utf-8",
            )
            (cat_dir / "catalog.zh-Hans.json").write_text(
                json.dumps({"strings": {"SCN-NON-NFC": "光"}}, ensure_ascii=False),
                encoding="utf-8",
            )
            extra = self.mod._extract_extra_catalogs(cat_dir)
            self.assertEqual(extra["ja"]["talk"], {0x304B, 0x3099})
            self.assertNotIn(0x304C, extra["ja"]["talk"])

        # 2. Independent-generation determinism check passes when two independent generations match
        #    and rejects width, bitmap, or report divergence in the second generation.
        tile_a = bytes([0x55] * 64)
        tile_b = bytes([0x55] * 63 + [0xAA])
        p1 = {"ja.talk": {0x9949: (12, tile_a)}}
        p2_same = {"ja.talk": {0x9949: (12, bytes(tile_a))}}
        p2_diff_width = {"ja.talk": {0x9949: (13, tile_a)}}
        p2_diff_bitmap = {"ja.talk": {0x9949: (12, tile_b)}}
        gates = {"schema_version": 1, "gates": {"generate": {"full_tree_sha256": "a" * 64}}}
        report_bytes = b'{"schemaVersion":1,"fullTreeSha256":"' + (b"a" * 64) + b'"}'

        self.mod._verify_independent_febuilder_determinism(
            p1, gates, report_bytes, p2_same, dict(gates), bytes(report_bytes)
        )
        with self.assertRaisesRegex(self.mod.CjkFontError, "non-determinism"):
            self.mod._verify_independent_febuilder_determinism(
                p1, gates, report_bytes, p2_diff_width, dict(gates), bytes(report_bytes)
            )
        with self.assertRaisesRegex(self.mod.CjkFontError, "non-determinism"):
            self.mod._verify_independent_febuilder_determinism(
                p1, gates, report_bytes, p2_diff_bitmap, dict(gates), bytes(report_bytes)
            )
        with self.assertRaisesRegex(self.mod.CjkFontError, "reports diverged"):
            self.mod._verify_independent_febuilder_determinism(
                p1, gates, report_bytes, p2_same, dict(gates), report_bytes + b" "
            )

    def test_cross_style_palette_remapping_and_committed_pack_invariants(self):
        """TC-GRADO-FONT-PALETTE-001 (#563): verify cross-style 2bpp palette remapping and zero inverted glyphs."""
        import zlib
        from scripts.fonttools.cjk.package import (
            FEHRR_LOCALES,
            FEHRR_REPOSITORY,
            FEHRR_SUPPLEMENTAL_TIERS,
            _collect_fehrr_sources,
            _pack_engine_tile,
            _read_fehrr_png_indices,
            is_inverted_system_in_talk_tile,
            is_inverted_talk_in_system_tile,
            remap_cross_style_indices,
            unpack_engine_tile,
        )
        from scripts.fonttools.cjk.resource_index import decode_index, encode_index

        def _make_indexed_png(indices: bytes, palette: list[tuple[int, int, int]]) -> bytes:
            def _chunk(kind: bytes, data: bytes) -> bytes:
                return (
                    struct.pack(">I", len(data))
                    + kind
                    + data
                    + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)
                )

            plte = b"".join(bytes(rgb) for rgb in palette)
            scanlines = b"".join(b"\x00" + indices[r * 16 : (r + 1) * 16] for r in range(16))
            return (
                b"\x89PNG\r\n\x1a\n"
                + _chunk(b"IHDR", struct.pack(">IIBBBBB", 16, 16, 8, 3, 0, 0, 0))
                + _chunk(b"PLTE", plte)
                + _chunk(b"IDAT", zlib.compress(scanlines))
                + _chunk(b"IEND", b"")
            )

        def _make_rgb_png(rgb_pixels: list[tuple[int, int, int]]) -> bytes:
            def _chunk(kind: bytes, data: bytes) -> bytes:
                return (
                    struct.pack(">I", len(data))
                    + kind
                    + data
                    + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)
                )

            scanlines = b"".join(
                b"\x00" + b"".join(bytes(rgb) for rgb in rgb_pixels[r * 16 : (r + 1) * 16])
                for r in range(16)
            )
            return (
                b"\x89PNG\r\n\x1a\n"
                + _chunk(b"IHDR", struct.pack(">IIBBBBB", 16, 16, 8, 2, 0, 0, 0))
                + _chunk(b"IDAT", zlib.compress(scanlines))
                + _chunk(b"IEND", b"")
            )

        # 1. Direct remap_cross_style_indices tests for talk->system (12px Chinese + 15px Japanese) and system->talk.
        talk_12px = bytearray(256)
        for c in range(0, 11):
            talk_12px[2 * 16 + c] = 3
            talk_12px[12 * 16 + c] = 3
        for r in range(2, 13):
            talk_12px[r * 16 + 5] = 3
            if talk_12px[r * 16 + 6] == 0:
                talk_12px[r * 16 + 6] = 2
        talk_12px[2 * 16 + 11] = 2
        talk_12px[12 * 16 + 11] = 2
        raw_talk_12px = bytes(talk_12px)
        self.assertTrue(is_inverted_talk_in_system_tile(raw_talk_12px))

        remapped_sys_12 = remap_cross_style_indices(
            raw_talk_12px, source_style="text", target_style="item"
        )
        self.assertFalse(is_inverted_talk_in_system_tile(remapped_sys_12))
        # Shifted right +1 (left outline at col 0) and down +1 (baseline row 13, outline row 14).
        self.assertEqual(remapped_sys_12[3 * 16 + 0], 3)
        self.assertEqual(remapped_sys_12[3 * 16 + 1], 2)
        self.assertEqual(remapped_sys_12[13 * 16 + 1], 2)
        self.assertEqual(remapped_sys_12[14 * 16 + 1], 3)
        # Every value-2 stroke pixel must have 4-connected outline or stroke neighbors (zero adjacent 0s).
        for r in range(16):
            for c in range(16):
                if remapped_sys_12[r * 16 + c] == 2:
                    for nr, nc in ((r - 1, c), (r + 1, c), (r, c - 1), (r, c + 1)):
                        if 0 <= nr < 16 and 0 <= nc < 16:
                            self.assertIn(remapped_sys_12[nr * 16 + nc], (2, 3))

        # Full-height 15px Japanese Talk glyph keeps row 15 unclipped (dr=0, dc=1).
        talk_15px = bytearray(256)
        for r in range(1, 16):
            talk_15px[r * 16 + 0] = 3
            talk_15px[r * 16 + 1] = 2
        raw_talk_15px = bytes(talk_15px)
        self.assertTrue(is_inverted_talk_in_system_tile(raw_talk_15px))
        remapped_sys_15 = remap_cross_style_indices(
            raw_talk_15px, source_style="talk", target_style="system"
        )
        self.assertFalse(is_inverted_talk_in_system_tile(remapped_sys_15))
        self.assertEqual(remapped_sys_15[15 * 16 + 1], 2)
        self.assertEqual(remapped_sys_15[15 * 16 + 0], 3)
        self.assertEqual(remapped_sys_15[15 * 16 + 2], 3)

        # Edge case: Talk tile with index-3 strokes in col 14 and index-2 shadows in col 15
        # must still be rejected as an inverted Talk-in-System tile and valid as Talk.
        talk_col14_15 = bytearray(256)
        for r in range(2, 13):
            talk_col14_15[r * 16 + 14] = 3
            talk_col14_15[r * 16 + 15] = 2
        raw_talk_col14_15 = bytes(talk_col14_15)
        self.assertTrue(is_inverted_talk_in_system_tile(raw_talk_col14_15))
        self.assertFalse(is_inverted_system_in_talk_tile(raw_talk_col14_15))
        remapped_col14_15 = remap_cross_style_indices(
            raw_talk_col14_15, source_style="text", target_style="item"
        )
        self.assertFalse(is_inverted_talk_in_system_tile(remapped_col14_15))

        # Edge case: Talk tile with index-3 strokes in col 15 (rows 2..12) converts to a valid
        # clipped-edge System tile whose col-15 index-2 strokes are enclosed on all in-bounds sides.
        talk_col15 = bytearray(256)
        for r in range(2, 13):
            talk_col15[r * 16 + 15] = 3
        raw_talk_col15 = bytes(talk_col15)
        self.assertFalse(is_inverted_system_in_talk_tile(raw_talk_col15))
        remapped_col15 = remap_cross_style_indices(
            raw_talk_col15, source_style="text", target_style="item"
        )
        self.assertFalse(is_inverted_talk_in_system_tile(remapped_col15))
        self.assertTrue(is_inverted_system_in_talk_tile(remapped_col15))

        # System->talk remaps foreground 2->3, anti-alias 1->2, strips outline 3, shifts left -1, adds right shadow 2.
        sys_tile = bytearray(256)
        for r in range(4, 11):
            sys_tile[r * 16 + 2] = 2
        sys_tile[7 * 16 + 3] = 1
        for r in range(4, 11):
            for nr, nc in ((r - 1, 2), (r + 1, 2), (r, 1), (r, 3)):
                if sys_tile[nr * 16 + nc] == 0:
                    sys_tile[nr * 16 + nc] = 3
        raw_sys_tile = bytes(sys_tile)
        self.assertTrue(is_inverted_system_in_talk_tile(raw_sys_tile))
        remapped_talk = remap_cross_style_indices(
            raw_sys_tile, source_style="item", target_style="text"
        )
        self.assertFalse(is_inverted_system_in_talk_tile(remapped_talk))
        self.assertEqual(remapped_talk[4 * 16 + 1], 3)
        self.assertEqual(remapped_talk[4 * 16 + 2], 2)
        self.assertEqual(remapped_talk[7 * 16 + 2], 2)
        self.assertEqual(remapped_talk[3 * 16 + 1], 0)

        # Same-style no-op preserves bytes verbatim.
        self.assertEqual(
            remap_cross_style_indices(raw_sys_tile, source_style="item", target_style="item"),
            raw_sys_tile,
        )

        # 2. Multi-color & 2-total-color RGB (color_type=2) FEHRR PNG decoding.
        rgb_plus = [(224, 224, 224)] * 256
        for c in range(2, 8):
            rgb_plus[7 * 16 + c] = (40, 40, 40)
            rgb_plus[8 * 16 + c] = (248, 248, 248)
        rgb_indices = _read_fehrr_png_indices(_make_rgb_png(rgb_plus), source_style="text")
        self.assertEqual(rgb_indices[7 * 16 + 3], 3)
        self.assertEqual(rgb_indices[8 * 16 + 3], 2)
        self.assertFalse(is_inverted_system_in_talk_tile(rgb_indices))
        # 2-total-color RGB PNG (background + 1 dark ink color) decodes ink using source_style:
        # Talk/text -> index 3 (dark stroke); System/item -> index 2 (foreground stroke).
        rgb_two_color = [(224, 224, 224)] * 256
        for c in range(2, 9):
            rgb_two_color[6 * 16 + c] = (40, 40, 40)
        rgb_two_png = _make_rgb_png(rgb_two_color)
        rgb_two_talk = _read_fehrr_png_indices(rgb_two_png, source_style="text")
        self.assertEqual(rgb_two_talk[6 * 16 + 3], 3)
        self.assertEqual(rgb_two_talk.count(1), 0)
        self.assertFalse(is_inverted_system_in_talk_tile(rgb_two_talk))
        rgb_two_sys = _read_fehrr_png_indices(rgb_two_png, source_style="item")
        self.assertEqual(rgb_two_sys[6 * 16 + 3], 2)
        self.assertEqual(rgb_two_sys.count(1), 0)
        self.assertFalse(is_inverted_talk_in_system_tile(rgb_two_sys))
        # Single-ink vertical-stroke System RGB PNG (index-2 stroke with zero index-3 outline)
        # must be accepted as System (not misclassified as Talk right shadow) and rejected as Talk.
        rgb_two_vert = [(224, 224, 224)] * 256
        for r in range(2, 13):
            rgb_two_vert[r * 16 + 5] = (40, 40, 40)
        rgb_two_vert_sys = _read_fehrr_png_indices(_make_rgb_png(rgb_two_vert), source_style="item")
        self.assertEqual(rgb_two_vert_sys.count(2), 11)
        self.assertEqual(rgb_two_vert_sys.count(3), 0)
        self.assertFalse(is_inverted_talk_in_system_tile(rgb_two_vert_sys))
        self.assertTrue(is_inverted_system_in_talk_tile(rgb_two_vert_sys))
        # Blank (all-background) RGB PNG decodes to all-zero tile without IndexError.
        self.assertEqual(
            _read_fehrr_png_indices(_make_rgb_png([(255, 255, 255)] * 256), source_style="text"),
            bytes(256),
        )

        # 3. End-to-end _collect_fehrr_sources on a clean temporary FEHRR fixture with cross-style & supplemental glyphs.
        with tempfile.TemporaryDirectory() as tmp:
            fehrr = Path(tmp) / "fehrr"
            for loc, src_loc in FEHRR_LOCALES.items():
                (fehrr / "glyph" / src_loc).mkdir(parents=True, exist_ok=True)
                (fehrr / "glyph" / src_loc / "font.fontall.txt").write_text("", encoding="utf-8")
                for st in ("system", "talk"):
                    for _, glyph_dir in FEHRR_SUPPLEMENTAL_TIERS[loc][st]:
                        d = fehrr / glyph_dir
                        d.mkdir(parents=True, exist_ok=True)
                        (d / "font.fontall.txt").write_text("", encoding="utf-8")

            item_pal = [(104, 136, 168), (168, 168, 167), (248, 248, 248), (40, 40, 40)]
            talk_pal = [(224, 224, 224), (168, 168, 167), (248, 248, 248), (40, 40, 40)]

            # fe8cn: '葬' exists ONLY in text (cross-style into zh-Hans.system);
            # '一' is a 2-total-color RGB FontText PNG (same-style Talk + cross-style Talk->System).
            (fehrr / "glyph/fe8cn/FontText_E891AC.png").write_bytes(_make_indexed_png(raw_talk_12px, talk_pal))
            (fehrr / "glyph/fe8cn/FontText_E4B880.png").write_bytes(rgb_two_png)
            (fehrr / "glyph/fe8cn/font.fontall.txt").write_text(
                "葬\ttext\t13\tFontText_E891AC.png\n"
                "一\ttext\t10\tFontText_E4B880.png\n",
                encoding="utf-8",
            )

            # fe8j: '・' exists ONLY in item (cross-style into ja.talk).
            (fehrr / "glyph/fe8j/FontItem_E383BB.png").write_bytes(_make_indexed_png(raw_sys_tile, item_pal))
            (fehrr / "glyph/fe8j/font.fontall.txt").write_text("・\titem\t7\tFontItem_E383BB.png\n", encoding="utf-8")

            # Supplemental zh-Hans.system item glyph ('俯') + supplemental zh-Hans.talk RGB glyph ('＋').
            supp_sys_dir = fehrr / "glyph/GBA火纹中文字库/一级道具字体"
            (supp_sys_dir / "FontItem_supp.png").write_bytes(_make_indexed_png(raw_sys_tile, item_pal))
            (supp_sys_dir / "font.fontall.txt").write_text("俯\titem\t10\tFontItem_supp.png\n", encoding="utf-8")
            supp_talk_dir = fehrr / "glyph/标点符号/对话标点"
            (supp_talk_dir / "FontText_plus.png").write_bytes(_make_rgb_png(rgb_plus))
            (supp_talk_dir / "font.fontall.txt").write_text("＋\ttext\t10\tFontText_plus.png\n", encoding="utf-8")

            for args in (
                ("git", "init", "-q"),
                ("git", "remote", "add", "origin", FEHRR_REPOSITORY),
                ("git", "config", "user.email", "test@example.invalid"),
                ("git", "config", "user.name", "Test"),
                ("git", "add", "."),
                ("git", "commit", "-q", "-m", "fixture"),
            ):
                subprocess.run(args, cwd=fehrr, check=True)

            jobs = {
                "ja-system": {"id": "ja-system", "locale": "ja", "styles": ["item"]},
                "ja-talk": {"id": "ja-talk", "locale": "ja", "styles": ["text"]},
                "zh-hans-system": {"id": "zh-hans-system", "locale": "zh-Hans", "styles": ["item"]},
                "zh-hans-talk": {"id": "zh-hans-talk", "locale": "zh-Hans", "styles": ["text"]},
            }
            corpora = {
                "ja-system": (Path("ja.system.txt"), "・".encode("utf-8"), (ord("・"),)),
                "ja-talk": (Path("ja.talk.txt"), "・".encode("utf-8"), (ord("・"),)),
                "zh-hans-system": (Path("zh.system.txt"), "一俯葬".encode("utf-8"), (ord("一"), ord("俯"), ord("葬"))),
                "zh-hans-talk": (Path("zh.talk.txt"), "一葬＋".encode("utf-8"), (ord("一"), ord("葬"), ord("＋"))),
            }
            lock, glyph_data = _collect_fehrr_sources(ROOT, fehrr, jobs, corpora)
            # Cross-style zh-Hans.system '葬' must be remapped to System palette.
            zang_sys_indices = unpack_engine_tile(glyph_data["zh-Hans.system"][ord("葬")][1])
            self.assertFalse(is_inverted_talk_in_system_tile(zang_sys_indices))
            self.assertEqual(zang_sys_indices, remapped_sys_12)
            # 2-total-color RGB '一' decodes to index-3 dark stroke in Talk and remaps to 2+3 outline in System.
            yi_talk_indices = unpack_engine_tile(glyph_data["zh-Hans.talk"][ord("一")][1])
            self.assertGreater(yi_talk_indices.count(3), 0)
            self.assertEqual(yi_talk_indices.count(1), 0)
            self.assertFalse(is_inverted_system_in_talk_tile(yi_talk_indices))
            yi_sys_indices = unpack_engine_tile(glyph_data["zh-Hans.system"][ord("一")][1])
            self.assertGreater(yi_sys_indices.count(2), 0)
            self.assertGreater(yi_sys_indices.count(3), 0)
            self.assertFalse(is_inverted_talk_in_system_tile(yi_sys_indices))
            # Cross-style ja.talk '・' must be remapped to Talk palette.
            dot_talk_indices = unpack_engine_tile(glyph_data["ja.talk"][ord("・")][1])
            self.assertFalse(is_inverted_system_in_talk_tile(dot_talk_indices))
            self.assertEqual(dot_talk_indices, remapped_talk)
            # Supplemental RGB zh-Hans.talk '＋' must have dark value-3 strokes.
            plus_talk_indices = unpack_engine_tile(glyph_data["zh-Hans.talk"][ord("＋")][1])
            self.assertFalse(is_inverted_system_in_talk_tile(plus_talk_indices))
            # Supplemental zh-Hans.system '俯' must record source_style == 'item' (not mislabeled 'text').
            zh_sys_rows = {r["scalar"]: r for r in lock["assets"]["zh-Hans.system"]["glyphs"]}
            self.assertEqual(zh_sys_rows["U+4FEF"]["selection_kind"], "fehrr_supplemental")
            self.assertEqual(zh_sys_rows["U+4FEF"]["source_style"], "item")
            self.assertEqual(zh_sys_rows["U+846C"]["selection_kind"], "same_game_cross_style")
            self.assertEqual(zh_sys_rows["U+846C"]["source_style"], "text")

        # 4. Verify ALL committed Grado and default framework CJK font packs have zero inverted glyphs.
        for asset_dir in (GRADO_FONT_ASSET_ROOT, ROOT / "graphics/fonts/cjk"):
            for prefix in ("ja.system", "zh-Hans.system", "ja.talk", "zh-Hans.talk"):
                cp_bytes = (asset_dir / f"{prefix}.codepoints.u32le").read_bytes()
                bm_bytes = (asset_dir / f"{prefix}.glyphs.2bpp").read_bytes()
                cps = struct.unpack(f"<{len(cp_bytes) // 4}I", cp_bytes)
                for idx, cp in enumerate(cps):
                    tile = unpack_engine_tile(bm_bytes[idx * 64 : (idx + 1) * 64])
                    if prefix.endswith(".system"):
                        self.assertFalse(
                            is_inverted_talk_in_system_tile(tile),
                            f"{asset_dir.name}/{prefix} {chr(cp)} U+{cp:04X} has inverted Talk palette",
                        )
                    else:
                        self.assertFalse(
                            is_inverted_system_in_talk_tile(tile),
                            f"{asset_dir.name}/{prefix} {chr(cp)} U+{cp:04X} has inverted System palette",
                        )

        # Explicitly verify reported Issue #563 characters in Grado zh-Hans.system have System foreground (2) + outline (3).
        zh_sys_cps = list(
            struct.unpack(
                f"<{len((GRADO_FONT_ASSET_ROOT / 'zh-Hans.system.codepoints.u32le').read_bytes()) // 4}I",
                (GRADO_FONT_ASSET_ROOT / "zh-Hans.system.codepoints.u32le").read_bytes(),
            )
        )
        zh_sys_bm = (GRADO_FONT_ASSET_ROOT / "zh-Hans.system.glyphs.2bpp").read_bytes()
        for ch in ("葬", "旗", "歼", "厅", "裁", "佩", "回"):
            idx = zh_sys_cps.index(ord(ch))
            tile = unpack_engine_tile(zh_sys_bm[idx * 64 : (idx + 1) * 64])
            self.assertGreater(tile.count(2), 0, f"{ch} missing white foreground pixels")
            self.assertGreater(tile.count(3), 0, f"{ch} missing dark outline pixels")
            self.assertFalse(is_inverted_talk_in_system_tile(tile), f"{ch} still inverted")

        # Negative control: committed System glyphs 人 (U+4EBA) and 入 (U+5165) must be
        # rejected by is_inverted_system_in_talk_tile() when unconverted, and pass after remapping.
        for prefix in ("zh-Hans.system", "ja.system"):
            sys_cps = list(
                struct.unpack(
                    f"<{len((GRADO_FONT_ASSET_ROOT / f'{prefix}.codepoints.u32le').read_bytes()) // 4}I",
                    (GRADO_FONT_ASSET_ROOT / f"{prefix}.codepoints.u32le").read_bytes(),
                )
            )
            sys_bm = (GRADO_FONT_ASSET_ROOT / f"{prefix}.glyphs.2bpp").read_bytes()
            for ch in ("人", "入"):
                idx = sys_cps.index(ord(ch))
                tile = unpack_engine_tile(sys_bm[idx * 64 : (idx + 1) * 64])
                self.assertTrue(
                    is_inverted_system_in_talk_tile(tile),
                    f"unconverted {prefix} {ch} was falsely accepted as Talk",
                )
                remapped = remap_cross_style_indices(tile, source_style="item", target_style="text")
                self.assertFalse(
                    is_inverted_system_in_talk_tile(remapped),
                    f"remapped {prefix} {ch} failed Talk validation",
                )

        # 5. Negative controls: injecting an inverted glyph WITH updated manifest + FEHRR lock still fails check_grado_fonts!
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)

            # 5a. Inverted Talk glyph injected into zh-Hans.system ('葬').
            d = base / "inv_sys"
            _copy_grado_font_tree(d)
            bm_path = d / "graphics/fonts/grado/zh-Hans.system.glyphs.2bpp"
            raw_bm = bytearray(bm_path.read_bytes())
            zang_idx = zh_sys_cps.index(ord("葬"))
            bad_packed = _pack_engine_tile(raw_talk_12px)
            raw_bm[zang_idx * 64 : (zang_idx + 1) * 64] = bad_packed
            bm_path.write_bytes(bytes(raw_bm))
            lock_path = d / "examples/restoration-of-grado/fonts/fehrr-sources.json"
            lock_doc = decode_index(lock_path.read_bytes())
            for row in lock_doc["assets"]["zh-Hans.system"]["glyphs"]:
                if row["scalar"] == "U+846C":
                    row["packed_sha256"] = self.mod.sha256_bytes(bad_packed)
            new_lock_bytes = encode_index(lock_doc, packed=True)
            lock_path.write_bytes(new_lock_bytes)
            mp = d / "graphics/fonts/grado/manifest.json"
            mdoc = json.loads(mp.read_text(encoding="utf-8"))
            mdoc["assets"]["zh-Hans.system"]["bitmap"]["sha256"] = self.mod.sha256_bytes(bytes(raw_bm))
            mdoc["sources"]["fehrr_priority"]["sha256"] = self.mod.sha256_bytes(new_lock_bytes)
            mp.write_bytes(self.mod.json_bytes(mdoc))
            with self.assertRaisesRegex(self.mod.CjkFontError, r"U\+846C.*inverted Talk-style"):
                self.mod.check_grado_fonts(d)

            # 5b. Inverted System glyph injected into ja.talk ('・').
            d = base / "inv_talk"
            _copy_grado_font_tree(d)
            ja_talk_cps = list(
                struct.unpack(
                    f"<{len((d / 'graphics/fonts/grado/ja.talk.codepoints.u32le').read_bytes()) // 4}I",
                    (d / "graphics/fonts/grado/ja.talk.codepoints.u32le").read_bytes(),
                )
            )
            bm_path = d / "graphics/fonts/grado/ja.talk.glyphs.2bpp"
            raw_bm = bytearray(bm_path.read_bytes())
            dot_idx = ja_talk_cps.index(ord("・"))
            bad_packed = _pack_engine_tile(raw_sys_tile)
            raw_bm[dot_idx * 64 : (dot_idx + 1) * 64] = bad_packed
            bm_path.write_bytes(bytes(raw_bm))
            lock_path = d / "examples/restoration-of-grado/fonts/fehrr-sources.json"
            lock_doc = decode_index(lock_path.read_bytes())
            for row in lock_doc["assets"]["ja.talk"]["glyphs"]:
                if row["scalar"] == "U+30FB":
                    row["packed_sha256"] = self.mod.sha256_bytes(bad_packed)
            new_lock_bytes = encode_index(lock_doc, packed=True)
            lock_path.write_bytes(new_lock_bytes)
            mp = d / "graphics/fonts/grado/manifest.json"
            mdoc = json.loads(mp.read_text(encoding="utf-8"))
            mdoc["assets"]["ja.talk"]["bitmap"]["sha256"] = self.mod.sha256_bytes(bytes(raw_bm))
            mdoc["sources"]["fehrr_priority"]["sha256"] = self.mod.sha256_bytes(new_lock_bytes)
            mp.write_bytes(self.mod.json_bytes(mdoc))
            with self.assertRaisesRegex(self.mod.CjkFontError, r"U\+30FB.*inverted System-style"):
                self.mod.check_grado_fonts(d)

    def test_refresh_fehrr_preserves_fallbacks_and_rejects_drift(self):
        """Exercise real refresh-fehrr CLI & API on a temporary Grado tree with negative controls."""
        import zlib
        from scripts.fonttools.cjk.inventory import FONT_SOURCES, LICENSE_SOURCE, LOCALES, STYLES
        from scripts.fonttools.cjk.package import (
            FEHRR_LOCALES,
            FEHRR_REPOSITORY,
            FEHRR_SUPPLEMENTAL_TIERS,
            _pack_engine_tile,
            is_inverted_system_in_talk_tile,
            is_inverted_talk_in_system_tile,
            unpack_engine_tile,
        )

        def _make_indexed_png(indices: bytes, palette: list[tuple[int, int, int]]) -> bytes:
            def _chunk(kind: bytes, data: bytes) -> bytes:
                return (
                    struct.pack(">I", len(data))
                    + kind
                    + data
                    + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)
                )

            plte = b"".join(bytes(rgb) for rgb in palette)
            scanlines = b"".join(b"\x00" + indices[r * 16 : (r + 1) * 16] for r in range(16))
            return (
                b"\x89PNG\r\n\x1a\n"
                + _chunk(b"IHDR", struct.pack(">IIBBBBB", 16, 16, 8, 3, 0, 0, 0))
                + _chunk(b"PLTE", plte)
                + _chunk(b"IDAT", zlib.compress(scanlines))
                + _chunk(b"IEND", b"")
            )

        def _make_rgb_png(rgb_pixels: list[tuple[int, int, int]]) -> bytes:
            def _chunk(kind: bytes, data: bytes) -> bytes:
                return (
                    struct.pack(">I", len(data))
                    + kind
                    + data
                    + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)
                )

            scanlines = b"".join(
                b"\x00" + b"".join(bytes(rgb) for rgb in rgb_pixels[r * 16 : (r + 1) * 16])
                for r in range(16)
            )
            return (
                b"\x89PNG\r\n\x1a\n"
                + _chunk(b"IHDR", struct.pack(">IIBBBBB", 16, 16, 8, 2, 0, 0, 0))
                + _chunk(b"IDAT", zlib.compress(scanlines))
                + _chunk(b"IEND", b"")
            )

        # Build valid System (2=stroke, 3=4-connected outline) and Talk (3=stroke, 2=right shadow) tiles.
        sys_tile = bytearray(256)
        for r in range(4, 12):
            sys_tile[r * 16 + 4] = 2
        for r in range(4, 12):
            for nr, nc in ((r - 1, 4), (r + 1, 4), (r, 3), (r, 5)):
                if sys_tile[nr * 16 + nc] == 0:
                    sys_tile[nr * 16 + nc] = 3
        raw_sys = bytes(sys_tile)

        talk_tile = bytearray(256)
        for r in range(2, 12):
            talk_tile[r * 16 + 0] = 3
            talk_tile[r * 16 + 1] = 2
        raw_talk = bytes(talk_tile)

        # Single-ink vertical-stroke System RGB PNG (must survive refresh-fehrr + check_grado_fonts!).
        rgb_vert_sys = [(224, 224, 224)] * 256
        for r in range(3, 13):
            rgb_vert_sys[r * 16 + 4] = (40, 40, 40)

        fb_sys_packed = _pack_engine_tile(raw_sys)
        fb_talk_packed = _pack_engine_tile(raw_talk)
        stale_placeholder = _pack_engine_tile(bytes([3] * 256))

        item_pal = [(104, 136, 168), (168, 168, 167), (248, 248, 248), (40, 40, 40)]
        talk_pal = [(224, 224, 224), (168, 168, 167), (248, 248, 248), (40, 40, 40)]

        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            repo = base / "repo"
            fehrr = base / "fehrr"
            meta_root = repo / "examples/restoration-of-grado/fonts"
            asset_root = repo / "graphics/fonts/grado"
            (meta_root / "corpora").mkdir(parents=True)
            (meta_root / "fallback-corpora").mkdir(parents=True)
            asset_root.mkdir(parents=True)
            (repo / "fonts/cjk/corpora").mkdir(parents=True)

            # Create clean temporary Git FEHRR repo.
            for loc, src_loc in FEHRR_LOCALES.items():
                (fehrr / "glyph" / src_loc).mkdir(parents=True, exist_ok=True)
                (fehrr / "glyph" / src_loc / "font.fontall.txt").write_text("", encoding="utf-8")
                for st in STYLES:
                    for _, glyph_dir in FEHRR_SUPPLEMENTAL_TIERS[loc][st]:
                        d = fehrr / glyph_dir
                        d.mkdir(parents=True, exist_ok=True)
                        (d / "font.fontall.txt").write_text("", encoding="utf-8")

            # fe8j: '・' (U+30FB) item only -> same-style ja.system & cross-style ja.talk;
            # '一' (U+4E00) single-ink vertical-stroke RGB FontItem -> ja.system.
            (fehrr / "glyph/fe8j/FontItem_E383BB.png").write_bytes(_make_indexed_png(raw_sys, item_pal))
            (fehrr / "glyph/fe8j/FontItem_E4B880.png").write_bytes(_make_rgb_png(rgb_vert_sys))
            (fehrr / "glyph/fe8j/font.fontall.txt").write_text(
                "・\titem\t7\tFontItem_E383BB.png\n"
                "一\titem\t8\tFontItem_E4B880.png\n",
                encoding="utf-8",
            )
            # fe8cn: '葬' (U+846C) text only -> cross-style zh-Hans.system & same-style zh-Hans.talk.
            (fehrr / "glyph/fe8cn/FontText_E891AC.png").write_bytes(_make_indexed_png(raw_talk, talk_pal))
            (fehrr / "glyph/fe8cn/font.fontall.txt").write_text("葬\ttext\t13\tFontText_E891AC.png\n", encoding="utf-8")

            for args in (
                ("git", "init", "-q"),
                ("git", "remote", "add", "origin", FEHRR_REPOSITORY),
                ("git", "config", "user.email", "test@example.invalid"),
                ("git", "config", "user.name", "Test"),
                ("git", "add", "."),
                ("git", "commit", "-q", "-m", "fixture"),
            ):
                subprocess.run(args, cwd=fehrr, check=True)

            # Define 4 slots, each with FEHRR glyph(s) + 1 FEBuilder fallback glyph.
            slot_specs = {
                ("ja", "system"): ((ord("・"), ord("一")), (ord("饉"), 11, fb_sys_packed)),
                ("ja", "talk"): ((ord("・"),), (ord("宛"), 8, fb_talk_packed)),
                ("zh-Hans", "system"): ((ord("葬"),), (ord("§"), 8, fb_sys_packed)),
                ("zh-Hans", "talk"): ((ord("葬"),), (ord("％"), 9, fb_talk_packed)),
            }
            manifest_jobs = []
            gen_report_jobs = []
            inventory_locales: dict[str, dict] = {}
            union_all: set[int] = set()

            for loc in LOCALES:
                style_info = {}
                loc_union: set[int] = set()
                for style in STYLES:
                    fehrr_scs, (fb_sc, fb_w, fb_bm) = slot_specs[(loc, style)]
                    full_scs = sorted((*fehrr_scs, fb_sc))
                    union_all.update(full_scs)
                    loc_union.update(full_scs)
                    prefix = f"{loc}.{style}"
                    job_id = f"{loc}-{style}"

                    # Framework baseline subset (1 scalar) for superset check.
                    (repo / f"fonts/cjk/corpora/{prefix}.txt").write_text(chr(full_scs[0]), encoding="utf-8")

                    corpus_bytes = "".join(chr(sc) for sc in full_scs).encode("utf-8")
                    (meta_root / "corpora" / f"{prefix}.txt").write_bytes(corpus_bytes)
                    fb_bytes = chr(fb_sc).encode("utf-8")
                    (meta_root / "fallback-corpora" / f"{prefix}.txt").write_bytes(fb_bytes)

                    # Seed initial binaries with verified fallback payload + stale FEHRR placeholder.
                    cp_raw = b"".join(struct.pack("<I", sc) for sc in full_scs)
                    w_raw = bytes(fb_w if sc == fb_sc else 1 for sc in full_scs)
                    bm_raw = b"".join(fb_bm if sc == fb_sc else stale_placeholder for sc in full_scs)
                    (asset_root / f"{prefix}.codepoints.u32le").write_bytes(cp_raw)
                    (asset_root / f"{prefix}.widths.u8").write_bytes(w_raw)
                    (asset_root / f"{prefix}.glyphs.2bpp").write_bytes(bm_raw)

                    font_src = FONT_SOURCES[loc]
                    manifest_jobs.append({
                        "corpus": {"path": f"fallback-corpora/{prefix}.txt", "sha256": self.mod.sha256_bytes(fb_bytes)},
                        "font": {
                            "byteLength": font_src["byte_length"],
                            "family": font_src["family"],
                            "path": f"upstream/{Path(font_src['path']).name}",
                            "sha256": font_src["sha256"],
                            "size": 12 if style == "system" else 11,
                            "sourceUrl": font_src["source_url"],
                            "version": font_src["version"],
                        },
                        "format": "main-16x16",
                        "id": job_id,
                        "license": {
                            "licenseFile": f"licenses/{Path(LICENSE_SOURCE['path']).name}",
                            "licenseId": LICENSE_SOURCE["license_id"],
                            "sha256": LICENSE_SOURCE["sha256"],
                            "sourceUrl": LICENSE_SOURCE["source_url"],
                        },
                        "locale": loc,
                        "styles": ["item" if style == "system" else "text"],
                    })
                    gen_report_jobs.append({
                        "id": job_id,
                        "corpusSha256": self.mod.sha256_bytes(fb_bytes),
                        "scalarCount": 1,
                        "rows": [{"unicodeScalar": fb_sc, "width": fb_w, "packedSha256": self.mod.sha256_bytes(fb_bm)}],
                    })
                    style_info[style] = {
                        "corpus_path": f"examples/restoration-of-grado/fonts/corpora/{prefix}.txt",
                        "corpus_sha256": self.mod.sha256_bytes(corpus_bytes),
                        "total_glyph_count": len(full_scs),
                        "framework_baseline_count": 1,
                        "grado_corpus_count": len(full_scs),
                        "added_beyond_framework_count": len(full_scs) - 1,
                        "fehrr_glyph_count": len(fehrr_scs),
                        "febuilder_fallback_count": 1,
                    }
                inventory_locales[loc] = {"union_glyph_count": len(loc_union), "styles": style_info}

            inventory_doc = {
                "schema_version": 1,
                "kind": "grado-cjk-font-inventory",
                "project": "restoration-of-grado",
                "union_glyph_count": len(union_all),
                "locales": inventory_locales,
            }
            fb_manifest_bytes = self.mod.json_bytes({"jobs": manifest_jobs, "schemaVersion": 1})
            fb_manifest_sha = self.mod.sha256_bytes(fb_manifest_bytes)
            full_tree_sha = "1" * 64
            payload_tree_sha = "2" * 64
            gen_report_bytes = self.mod.json_bytes({
                "schemaVersion": 1,
                "mode": "generate",
                "manifestSha256": fb_manifest_sha,
                "fullTreeSha256": full_tree_sha,
                "payloadTreeSha256": payload_tree_sha,
                "outcomes": [],
                "jobs": gen_report_jobs,
            })
            gen_report_sha = self.mod.sha256_bytes(gen_report_bytes)
            gates_doc = {
                "schema_version": 1,
                "result": "all FEBuilder schema-v1 gates exited 0",
                "files": {"manifest_sha256": fb_manifest_sha, "generation_report_sha256": gen_report_sha},
                "gates": {
                    "dry_run": {
                        "mode": "dry-run", "outcomes": [], "manifest_sha256": fb_manifest_sha,
                        "job_count": 4, "row_count": 4, "full_tree_sha256": "", "payload_tree_sha256": "",
                    },
                    "generate": {
                        "mode": "generate", "outcomes": [], "manifest_sha256": fb_manifest_sha,
                        "job_count": 4, "row_count": 4, "full_tree_sha256": full_tree_sha, "payload_tree_sha256": payload_tree_sha,
                    },
                    "validate": {
                        "mode": "validate", "outcomes": [], "manifest_sha256": fb_manifest_sha,
                        "job_count": 4, "row_count": 4, "full_tree_sha256": full_tree_sha, "payload_tree_sha256": payload_tree_sha,
                    },
                    "roundtrip": {
                        "mode": "roundtrip", "outcomes": [], "manifest_sha256": fb_manifest_sha,
                        "job_count": 4, "row_count": 4, "full_tree_sha256": full_tree_sha, "payload_tree_sha256": payload_tree_sha,
                    },
                },
            }
            (meta_root / "inventory.json").write_bytes(self.mod.json_bytes(inventory_doc))
            (meta_root / "febuilder-manifest.json").write_bytes(fb_manifest_bytes)
            (meta_root / "febuilder-generation-report.json").write_bytes(gen_report_bytes)
            (meta_root / "febuilder-gates.json").write_bytes(self.mod.json_bytes(gates_doc))

            orig_codepoints = {
                f"{loc}.{style}": (asset_root / f"{loc}.{style}.codepoints.u32le").read_bytes()
                for loc in LOCALES
                for style in STYLES
            }

            # 1. Run real CLI subcommand `refresh-fehrr`.
            cli_res = subprocess.run(
                [sys.executable, str(GRADO_FONT_SCRIPT), "refresh-fehrr", "--root", str(repo), "--fehrr-root", str(fehrr)],
                cwd=ROOT,
                capture_output=True,
                text=True,
            )
            self.assertEqual(cli_res.returncode, 0, cli_res.stdout + cli_res.stderr)
            self.assertIn("OK: refreshed", cli_res.stdout)

            # Verify codepoints unchanged, FEBuilder fallbacks preserved verbatim, and FEHRR glyphs cleanly remapped.
            for (loc, style), (_, (fb_sc, fb_w, fb_bm)) in slot_specs.items():
                prefix = f"{loc}.{style}"
                cp_raw = (asset_root / f"{prefix}.codepoints.u32le").read_bytes()
                w_raw = (asset_root / f"{prefix}.widths.u8").read_bytes()
                bm_raw = (asset_root / f"{prefix}.glyphs.2bpp").read_bytes()
                self.assertEqual(cp_raw, orig_codepoints[prefix])
                cps = list(struct.unpack(f"<{len(w_raw)}I", cp_raw))
                fb_idx = cps.index(fb_sc)
                self.assertEqual(w_raw[fb_idx], fb_w)
                self.assertEqual(bm_raw[fb_idx * 64 : (fb_idx + 1) * 64], fb_bm)
                for idx in range(len(cps)):
                    tile = unpack_engine_tile(bm_raw[idx * 64 : (idx + 1) * 64])
                    if style == "system":
                        self.assertFalse(is_inverted_talk_in_system_tile(tile))
                    else:
                        self.assertFalse(is_inverted_system_in_talk_tile(tile))

            # 2. Repeated refresh is 100% byte-identical (including packed fehrr-sources.json).
            def _snapshot_tree() -> dict[str, bytes]:
                snap = {}
                for root_dir in (asset_root, meta_root):
                    for p in sorted(root_dir.rglob("*")):
                        if p.is_file():
                            snap[p.relative_to(repo).as_posix()] = p.read_bytes()
                return snap

            first_snap = _snapshot_tree()
            self.mod.refresh_grado_fehrr_fonts(repo_root=repo, fehrr_root=fehrr)
            second_snap = _snapshot_tree()
            self.assertEqual(second_snap, first_snap)

            # 3. Negative control A: tampered FEBuilder fallback bitmap is rejected BEFORE any file is written.
            bm_path = asset_root / "ja.system.glyphs.2bpp"
            tampered_bm = bytearray(bm_path.read_bytes())
            ja_sys_cps = list(struct.unpack(f"<{len(tampered_bm) // 64}I", orig_codepoints["ja.system"]))
            fb_i = ja_sys_cps.index(ord("饉"))
            tampered_bm[fb_i * 64] ^= 0xFF
            bm_path.write_bytes(bytes(tampered_bm))
            # Also tamper FEHRR glyph in ja.system so we can prove refresh does not overwrite it on failure!
            dot_i = ja_sys_cps.index(ord("・"))
            tampered_bm[dot_i * 64] ^= 0x55
            bm_path.write_bytes(bytes(tampered_bm))
            pre_fail_snap = _snapshot_tree()
            with self.assertRaisesRegex(self.mod.CjkFontError, "failed generation-report verification"):
                self.mod.refresh_grado_fehrr_fonts(repo_root=repo, fehrr_root=fehrr)
            self.assertEqual(_snapshot_tree(), pre_fail_snap)
            # Restore clean snapshot.
            for rel, data in first_snap.items():
                (repo / rel).write_bytes(data)

            # 4. Negative control B: tampered FEBuilder fallback width is rejected BEFORE any file is written.
            w_path = asset_root / "zh-Hans.talk.widths.u8"
            tampered_w = bytearray(w_path.read_bytes())
            zh_talk_cps = list(struct.unpack(f"<{len(tampered_w)}I", orig_codepoints["zh-Hans.talk"]))
            tampered_w[zh_talk_cps.index(ord("％"))] = 12
            w_path.write_bytes(bytes(tampered_w))
            pre_fail_snap = _snapshot_tree()
            with self.assertRaisesRegex(self.mod.CjkFontError, "failed generation-report verification"):
                self.mod.refresh_grado_fehrr_fonts(repo_root=repo, fehrr_root=fehrr)
            self.assertEqual(_snapshot_tree(), pre_fail_snap)
            for rel, data in first_snap.items():
                (repo / rel).write_bytes(data)

            # 5. Negative control C: changed FEHRR fallback partition is rejected BEFORE any file is written.
            (fehrr / "glyph/fe8cn/font.fontall.txt").write_text("", encoding="utf-8")
            subprocess.run(["git", "add", "glyph/fe8cn/font.fontall.txt"], cwd=fehrr, check=True)
            subprocess.run(["git", "commit", "-q", "-m", "drop zh glyph"], cwd=fehrr, check=True)
            pre_fail_snap = _snapshot_tree()
            with self.assertRaisesRegex(self.mod.CjkFontError, "FEHRR fallback partition changed"):
                self.mod.refresh_grado_fehrr_fonts(repo_root=repo, fehrr_root=fehrr)
            self.assertEqual(_snapshot_tree(), pre_fail_snap)

    def test_cjk_midline_dash_normalization_and_committed_alignment_invariants(self):
        """Verify U+2014/U+2015/U+2500 midline alignment normalization and offline gate (#602, TC-GRADO-CJK-DASH-001)."""
        import zlib
        from scripts.fonttools.cjk.inventory import STYLES
        from scripts.fonttools.cjk.package import (
            FEHRR_LOCALES,
            FEHRR_REPOSITORY,
            FEHRR_SUPPLEMENTAL_TIERS,
            _collect_fehrr_sources,
            _pack_engine_tile,
            is_inverted_system_in_talk_tile,
            is_inverted_talk_in_system_tile,
            is_misaligned_cjk_dash_tile,
            normalize_cjk_midline_dash,
            unpack_engine_tile,
        )
        from scripts.fonttools.cjk.resource_index import decode_index, encode_index

        def _tile_from_rows(row_patterns: dict[int, str]) -> bytes:
            indices = bytearray(256)
            for r, pat in row_patterns.items():
                for c, ch in enumerate(pat):
                    if ch != ".":
                        indices[r * 16 + c] = int(ch)
            return _pack_engine_tile(bytes(indices))

        def _nonzero_rows(tile_bytes: bytes) -> list[int]:
            idx = unpack_engine_tile(tile_bytes)
            return [r for r in range(16) if any(idx[r * 16 : (r + 1) * 16])]

        # 1. Exact pre-fix FEHRR U+2015 bitmaps (top-pinned y=1..2 talk, y=2..4 system).
        pre_talk_u2015 = _tile_from_rows({1: "333333", 2: "333333"})
        pre_sys_u2015 = _tile_from_rows({2: ".333333", 3: "32222223", 4: ".333333"})
        expected_talk_u2015 = _tile_from_rows({7: "333333", 8: "222222"})
        expected_sys_u2015 = _tile_from_rows({8: ".333333", 9: "32222223", 10: ".333333"})

        self.assertTrue(is_misaligned_cjk_dash_tile(0x2015, pre_talk_u2015, family="talk"))
        self.assertTrue(is_misaligned_cjk_dash_tile(0x2015, pre_sys_u2015, family="system"))
        self.assertTrue(is_misaligned_cjk_dash_tile(0x2015, pre_talk_u2015))
        self.assertFalse(is_misaligned_cjk_dash_tile(0x00AF, pre_talk_u2015, family="talk"))
        self.assertFalse(is_misaligned_cjk_dash_tile(0x4E00, pre_talk_u2015, family="talk"))
        self.assertFalse(is_misaligned_cjk_dash_tile(0x2015, bytes(64), family="talk"))

        norm_talk = normalize_cjk_midline_dash(0x2015, pre_talk_u2015, family="talk")
        norm_sys = normalize_cjk_midline_dash(0x2015, pre_sys_u2015, family="system")
        self.assertEqual(norm_talk, expected_talk_u2015)
        self.assertEqual(norm_sys, expected_sys_u2015)
        self.assertFalse(is_misaligned_cjk_dash_tile(0x2015, norm_talk, family="talk"))
        self.assertFalse(is_misaligned_cjk_dash_tile(0x2015, norm_sys, family="system"))
        self.assertFalse(is_inverted_system_in_talk_tile(unpack_engine_tile(norm_talk)))
        self.assertTrue(is_inverted_talk_in_system_tile(unpack_engine_tile(norm_talk)))
        self.assertFalse(is_inverted_talk_in_system_tile(unpack_engine_tile(norm_sys)))

        # Wider U+2500 and bottom-pinned U+2014 dashes also normalize cleanly and obey palette rules.
        wide_talk_u2500 = _tile_from_rows({1: "33333333", 2: "33333333"})
        norm_wide_talk = normalize_cjk_midline_dash(0x2500, wide_talk_u2500, family="talk")
        self.assertEqual(norm_wide_talk, _tile_from_rows({7: "33333333", 8: "22222222"}))
        self.assertFalse(is_misaligned_cjk_dash_tile(0x2500, norm_wide_talk, family="talk"))
        self.assertFalse(is_inverted_system_in_talk_tile(unpack_engine_tile(norm_wide_talk)))
        self.assertTrue(is_inverted_talk_in_system_tile(unpack_engine_tile(norm_wide_talk)))

        low_sys_u2014 = _tile_from_rows({13: ".333333", 14: "32222223", 15: ".333333"})
        self.assertTrue(is_misaligned_cjk_dash_tile(0x2014, low_sys_u2014, family="system"))
        self.assertEqual(
            normalize_cjk_midline_dash(0x2014, low_sys_u2014, family="system"),
            expected_sys_u2015,
        )

        # Already-centered dashes and non-dash codepoints are returned byte-unchanged.
        centered_zh_talk = _tile_from_rows({7: ".3333333332"})
        self.assertFalse(is_misaligned_cjk_dash_tile(0x2014, centered_zh_talk, family="talk"))
        self.assertEqual(
            normalize_cjk_midline_dash(0x2014, centered_zh_talk, family="talk"),
            centered_zh_talk,
        )
        self.assertEqual(
            normalize_cjk_midline_dash(0x00AF, pre_talk_u2015, family="talk"),
            pre_talk_u2015,
        )

        # 2. End-to-end _collect_fehrr_sources preserves advance widths (6 talk / 7 system) while normalizing U+2015.
        def _make_indexed_png(indices: bytes, palette: list[tuple[int, int, int]]) -> bytes:
            def _chunk(kind: bytes, data: bytes) -> bytes:
                return (
                    struct.pack(">I", len(data))
                    + kind
                    + data
                    + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)
                )

            plte = b"".join(bytes(rgb) for rgb in palette)
            scanlines = b"".join(b"\x00" + indices[r * 16 : (r + 1) * 16] for r in range(16))
            return (
                b"\x89PNG\r\n\x1a\n"
                + _chunk(b"IHDR", struct.pack(">IIBBBBB", 16, 16, 8, 3, 0, 0, 0))
                + _chunk(b"PLTE", plte)
                + _chunk(b"IDAT", zlib.compress(scanlines))
                + _chunk(b"IEND", b"")
            )

        item_pal = [(104, 136, 168), (168, 168, 167), (248, 248, 248), (40, 40, 40)]
        talk_pal = [(224, 224, 224), (168, 168, 167), (248, 248, 248), (40, 40, 40)]
        with tempfile.TemporaryDirectory() as tmp:
            fehrr = Path(tmp) / "fehrr"
            for loc, src_loc in FEHRR_LOCALES.items():
                (fehrr / "glyph" / src_loc).mkdir(parents=True, exist_ok=True)
                (fehrr / "glyph" / src_loc / "font.fontall.txt").write_text("", encoding="utf-8")
                for st in STYLES:
                    for _, glyph_dir in FEHRR_SUPPLEMENTAL_TIERS[loc][st]:
                        d = fehrr / glyph_dir
                        d.mkdir(parents=True, exist_ok=True)
                        (d / "font.fontall.txt").write_text("", encoding="utf-8")
            mg_dir = fehrr / "glyph/Microsoft Sans Serif/缺字增补"
            raw_talk_png = _make_indexed_png(unpack_engine_tile(pre_talk_u2015), talk_pal)
            raw_sys_png = _make_indexed_png(unpack_engine_tile(pre_sys_u2015), item_pal)
            (mg_dir / "FontText_E28095.png").write_bytes(raw_talk_png)
            (mg_dir / "FontItem_E28095.png").write_bytes(raw_sys_png)
            (mg_dir / "font.fontall.txt").write_text(
                "―\ttext\t6\tFontText_E28095.png\n"
                "―\titem\t7\tFontItem_E28095.png\n",
                encoding="utf-8",
            )
            for args in (
                ("git", "init", "-q"),
                ("git", "remote", "add", "origin", FEHRR_REPOSITORY),
                ("git", "config", "user.email", "test@example.invalid"),
                ("git", "config", "user.name", "Test"),
                ("git", "add", "."),
                ("git", "commit", "-q", "-m", "fixture"),
            ):
                subprocess.run(args, cwd=fehrr, check=True)
            jobs = {
                "ja-system": {"id": "ja-system", "locale": "ja", "styles": ["item"]},
                "ja-talk": {"id": "ja-talk", "locale": "ja", "styles": ["text"]},
                "zh-hans-system": {"id": "zh-hans-system", "locale": "zh-Hans", "styles": ["item"]},
                "zh-hans-talk": {"id": "zh-hans-talk", "locale": "zh-Hans", "styles": ["text"]},
            }
            corpora = {
                "ja-system": (Path("ja.system.txt"), "―".encode("utf-8"), (0x2015,)),
                "ja-talk": (Path("ja.talk.txt"), "―".encode("utf-8"), (0x2015,)),
                "zh-hans-system": (Path("zh.system.txt"), b"", ()),
                "zh-hans-talk": (Path("zh.talk.txt"), b"", ()),
            }
            lock, glyph_data = _collect_fehrr_sources(ROOT, fehrr, jobs, corpora)
            self.assertEqual(glyph_data["ja.talk"][0x2015], (6, expected_talk_u2015))
            self.assertEqual(glyph_data["ja.system"][0x2015], (7, expected_sys_u2015))
            talk_row = lock["assets"]["ja.talk"]["glyphs"][0]
            sys_row = lock["assets"]["ja.system"]["glyphs"][0]
            self.assertEqual(talk_row["width"], 6)
            self.assertEqual(talk_row["png_sha256"], self.mod.sha256_bytes(raw_talk_png))
            self.assertEqual(talk_row["packed_sha256"], self.mod.sha256_bytes(expected_talk_u2015))
            self.assertEqual(sys_row["width"], 7)
            self.assertEqual(sys_row["png_sha256"], self.mod.sha256_bytes(raw_sys_png))
            self.assertEqual(sys_row["packed_sha256"], self.mod.sha256_bytes(expected_sys_u2015))

        # 3. Positive invariant: all committed Grado and framework CJK font packs pass dash alignment.
        for asset_dir in (GRADO_FONT_ASSET_ROOT, ROOT / "graphics/fonts/cjk"):
            for prefix in ("ja.system", "ja.talk", "zh-Hans.system", "zh-Hans.talk"):
                style = prefix.split(".")[1]
                cp_bytes = (asset_dir / f"{prefix}.codepoints.u32le").read_bytes()
                bm_bytes = (asset_dir / f"{prefix}.glyphs.2bpp").read_bytes()
                cps = struct.unpack(f"<{len(cp_bytes) // 4}I", cp_bytes)
                for idx, cp in enumerate(cps):
                    packed = bm_bytes[idx * 64 : (idx + 1) * 64]
                    self.assertFalse(
                        is_misaligned_cjk_dash_tile(cp, packed, family=style),
                        f"{asset_dir.name}/{prefix} U+{cp:04X} misaligned",
                    )

        # Explicitly verify committed Grado ja.{talk,system} U+2015 row bands, widths, and pixel content.
        for prefix, exp_width, exp_rows, exp_tile in (
            ("ja.talk", 6, [7, 8], expected_talk_u2015),
            ("ja.system", 7, [8, 9, 10], expected_sys_u2015),
        ):
            cp_bytes = (GRADO_FONT_ASSET_ROOT / f"{prefix}.codepoints.u32le").read_bytes()
            w_bytes = (GRADO_FONT_ASSET_ROOT / f"{prefix}.widths.u8").read_bytes()
            bm_bytes = (GRADO_FONT_ASSET_ROOT / f"{prefix}.glyphs.2bpp").read_bytes()
            cps = list(struct.unpack(f"<{len(cp_bytes) // 4}I", cp_bytes))
            i = cps.index(0x2015)
            packed = bm_bytes[i * 64 : (i + 1) * 64]
            self.assertEqual(w_bytes[i], exp_width, prefix)
            self.assertEqual(_nonzero_rows(packed), exp_rows, prefix)
            self.assertEqual(packed, exp_tile, prefix)
            indices = unpack_engine_tile(packed)
            self.assertFalse(any(indices[: 5 * 16]), f"{prefix} U+2015 still has pixels in y=0..4")

        # 4. Negative controls: injecting pre-fix top-pinned U+2015 WITH refreshed manifest + FEHRR lock fails check_grado_fonts!
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            for prefix, bad_tile in (("ja.talk", pre_talk_u2015), ("ja.system", pre_sys_u2015)):
                d = base / f"misaligned_{prefix.replace('.', '_')}"
                _copy_grado_font_tree(d)
                cp_bytes = (d / f"graphics/fonts/grado/{prefix}.codepoints.u32le").read_bytes()
                cps = list(struct.unpack(f"<{len(cp_bytes) // 4}I", cp_bytes))
                dash_idx = cps.index(0x2015)
                bm_path = d / f"graphics/fonts/grado/{prefix}.glyphs.2bpp"
                raw_bm = bytearray(bm_path.read_bytes())
                raw_bm[dash_idx * 64 : (dash_idx + 1) * 64] = bad_tile
                bm_path.write_bytes(bytes(raw_bm))

                lock_path = d / "examples/restoration-of-grado/fonts/fehrr-sources.json"
                lock_doc = decode_index(lock_path.read_bytes())
                for row in lock_doc["assets"][prefix]["glyphs"]:
                    if row["scalar"] == "U+2015":
                        row["packed_sha256"] = self.mod.sha256_bytes(bad_tile)
                new_lock_bytes = encode_index(lock_doc, packed=True)
                lock_path.write_bytes(new_lock_bytes)

                mp = d / "graphics/fonts/grado/manifest.json"
                mdoc = json.loads(mp.read_text(encoding="utf-8"))
                mdoc["assets"][prefix]["bitmap"]["sha256"] = self.mod.sha256_bytes(bytes(raw_bm))
                mdoc["sources"]["fehrr_priority"]["sha256"] = self.mod.sha256_bytes(new_lock_bytes)
                mp.write_bytes(self.mod.json_bytes(mdoc))

                with self.assertRaisesRegex(
                    self.mod.CjkFontError,
                    rf"{re.escape(prefix)}: dash glyph U\+2015 is vertically misaligned",
                ):
                    self.mod.check_grado_fonts(d)


@unittest.skipUnless(
    _resolve_tool("MODERN_CC", "arm-none-eabi-gcc")
    and _resolve_tool("MODERN_NM", "arm-none-eabi-nm")
    and shutil.which("make"),
    "arm-none-eabi-gcc/MODERN_CC, arm-none-eabi-nm/MODERN_NM, and make required for native ARM font provider check",
)
class GradoCjkFontNativeTests(unittest.TestCase):
    def _build_and_inspect_object(
        self,
        *,
        build_root: Path,
        extra_make_args: list[str],
        obj_rel: str,
    ) -> tuple[dict[str, int], set[str]]:
        nm_bin = _resolve_tool("MODERN_NM", "arm-none-eabi-nm")
        objdump_bin = _resolve_tool("MODERN_OBJDUMP", "arm-none-eabi-objdump")
        assert nm_bin is not None
        cmd = [
            "make",
            "--no-print-directory",
            "-s",
            "NODEP=1",
            "MODERN_CONFIG=release",
            f"MODERN_BUILD_ROOT={build_root}",
            *extra_make_args,
            obj_rel,
        ]
        res = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(res.returncode, 0, f"make failed:\n{res.stdout}\n{res.stderr}")
        obj_path = ROOT / obj_rel
        nm_out = subprocess.check_output(
            [nm_bin, "-S", "--radix=d", str(obj_path)],
            cwd=ROOT,
            text=True,
        )
        sizes: dict[str, int] = {}
        for line in nm_out.splitlines():
            parts = line.split()
            if len(parts) >= 4 and parts[3].startswith("gLocalizedFont"):
                sizes[parts[3]] = int(parts[1])
        sections: set[str] | None = None
        if objdump_bin:
            sections = set()
            sec_out = subprocess.check_output(
                [objdump_bin, "-h", str(obj_path)],
                cwd=ROOT,
                text=True,
            )
            for line in sec_out.splitlines():
                parts = line.split()
                if len(parts) >= 2 and parts[1].startswith(".locale_data.font."):
                    sections.add(parts[1])
        return sizes, sections

    def test_selected_grado_provider_compiles_exact_tables_and_isolates_profiles_in_temp_roots(self):
        manifest = json.loads((GRADO_FONT_ASSET_ROOT / "manifest.json").read_text(encoding="utf-8"))
        default_manifest = json.loads((ROOT / "graphics/fonts/cjk/manifest.json").read_text(encoding="utf-8"))

        # Isolate every native Make invocation in its own short temporary MODERN_BUILD_ROOT under build/
        # (short prefix avoids ext4's 255-byte asset-discovery filename limit on deep worktree paths)
        # so shared build/expansion-modern and build/projects/restoration-of-grado are never touched or raced.
        tmp_parent = ROOT / "build"
        tmp_parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="gf-", dir=tmp_parent) as tmp_dir:
            tmp_root = Path(tmp_dir)

            # 1. Selected Grado primary trilingual (en,ja,zh-Hans).
            grado_root = (tmp_root / "1").relative_to(ROOT)
            grado_obj = f"{grado_root}/projects/restoration-of-grado/primary/release/aapcs/src/data/localized_font_data.o"
            grado_sizes, grado_sections = self._build_and_inspect_object(
                build_root=grado_root,
                extra_make_args=[
                    "FE8_PROJECT=restoration-of-grado",
                    "FE8_PROJECT_PROFILE=primary",
                    "MODERN_ROM_SIZE=32M",
                    "EXPANSION_ENABLED_LOCALES=en,ja,zh-Hans",
                ],
                obj_rel=grado_obj,
            )

            # 2. Unselected default framework negative control (en,ja,zh-Hans).
            def_root = (tmp_root / "2").relative_to(ROOT)
            def_obj = f"{def_root}/release/aapcs/src/data/localized_font_data.o"
            default_sizes, _ = self._build_and_inspect_object(
                build_root=def_root,
                extra_make_args=[
                    "FE8_PROJECT=default",
                    "FE8_PROJECT_PROFILE=default",
                    "MODERN_ROM_SIZE=32M",
                    "EXPANSION_ENABLED_LOCALES=en,ja,zh-Hans",
                ],
                obj_rel=def_obj,
            )

            slot_specs = (
                ("JaSystem", "ja.system", ".locale_data.font.ja.system"),
                ("JaTalk", "ja.talk", ".locale_data.font.ja.talk"),
                ("ZhHansSystem", "zh-Hans.system", ".locale_data.font.zh_hans.system"),
                ("ZhHansTalk", "zh-Hans.talk", ".locale_data.font.zh_hans.talk"),
            )
            for sym_stem, prefix, sec_base in slot_specs:
                g_count = manifest["assets"][prefix]["glyph_count"]
                d_count = default_manifest["assets"][prefix]["glyph_count"]
                self.assertGreater(g_count, d_count)
                self.assertEqual(grado_sizes[f"gLocalizedFont{sym_stem}Codepoints"], g_count * 4)
                self.assertEqual(grado_sizes[f"gLocalizedFont{sym_stem}Widths"], g_count)
                self.assertEqual(grado_sizes[f"gLocalizedFont{sym_stem}Bitmaps"], g_count * 64)
                self.assertEqual(grado_sizes[f"gLocalizedFont{sym_stem}GlyphCount"], 4)
                self.assertEqual(default_sizes[f"gLocalizedFont{sym_stem}Codepoints"], d_count * 4)
                self.assertEqual(default_sizes[f"gLocalizedFont{sym_stem}Widths"], d_count)
                self.assertEqual(default_sizes[f"gLocalizedFont{sym_stem}Bitmaps"], d_count * 64)
                if grado_sections is not None:
                    for suffix in (".codepoints", ".widths", ".bitmaps"):
                        self.assertIn(sec_base + suffix, grado_sections)

            # 3. Bilingual ja-backup isolation: en,ja omits zh-Hans tables cleanly.
            ja_root = (tmp_root / "3").relative_to(ROOT)
            ja_obj = f"{ja_root}/projects/restoration-of-grado/ja-backup/release/aapcs/src/data/localized_font_data.o"
            ja_sizes, _ = self._build_and_inspect_object(
                build_root=ja_root,
                extra_make_args=[
                    "FE8_PROJECT=restoration-of-grado",
                    "FE8_PROJECT_PROFILE=ja-backup",
                ],
                obj_rel=ja_obj,
            )
            self.assertEqual(ja_sizes["gLocalizedFontJaSystemWidths"], manifest["assets"]["ja.system"]["glyph_count"])
            self.assertEqual(ja_sizes["gLocalizedFontJaTalkWidths"], manifest["assets"]["ja.talk"]["glyph_count"])
            self.assertNotIn("gLocalizedFontZhHansSystemWidths", ja_sizes)
            self.assertNotIn("gLocalizedFontZhHansTalkWidths", ja_sizes)

            # 4. Bilingual zh-Hans-backup isolation: en,zh-Hans omits ja tables cleanly.
            zh_root = (tmp_root / "4").relative_to(ROOT)
            zh_obj = f"{zh_root}/projects/restoration-of-grado/zh-Hans-backup/release/aapcs/src/data/localized_font_data.o"
            zh_sizes, _ = self._build_and_inspect_object(
                build_root=zh_root,
                extra_make_args=[
                    "FE8_PROJECT=restoration-of-grado",
                    "FE8_PROJECT_PROFILE=zh-Hans-backup",
                ],
                obj_rel=zh_obj,
            )
            self.assertEqual(zh_sizes["gLocalizedFontZhHansSystemWidths"], manifest["assets"]["zh-Hans.system"]["glyph_count"])
            self.assertEqual(zh_sizes["gLocalizedFontZhHansTalkWidths"], manifest["assets"]["zh-Hans.talk"]["glyph_count"])
            self.assertNotIn("gLocalizedFontJaSystemWidths", zh_sizes)
            self.assertNotIn("gLocalizedFontJaTalkWidths", zh_sizes)

            # 5. English-only (en-backup) compiles zero CJK font tables (Latin path unchanged).
            en_root = (tmp_root / "5").relative_to(ROOT)
            en_obj = f"{en_root}/projects/restoration-of-grado/en-backup/release/aapcs/src/data/localized_font_data.o"
            en_sizes, _ = self._build_and_inspect_object(
                build_root=en_root,
                extra_make_args=[
                    "FE8_PROJECT=restoration-of-grado",
                    "FE8_PROJECT_PROFILE=en-backup",
                ],
                obj_rel=en_obj,
            )
            self.assertEqual(en_sizes, {})

            # 6. EU locale guard parity on default/reference: en,fr emits EU font tables without CJK tables.
            eu_root = (tmp_root / "6").relative_to(ROOT)
            eu_obj = f"{eu_root}/projects/restoration-of-grado/reference/release/aapcs/src/data/localized_font_data.o"
            eu_sizes, _ = self._build_and_inspect_object(
                build_root=eu_root,
                extra_make_args=[
                    "FE8_PROJECT=restoration-of-grado",
                    "FE8_PROJECT_PROFILE=reference",
                    "MODERN_ROM_SIZE=32M",
                    "EXPANSION_ENABLED_LOCALES=en,fr",
                ],
                obj_rel=eu_obj,
            )
            self.assertIn("gLocalizedFontEuSystemWidths", eu_sizes)
            self.assertIn("gLocalizedFontEuTalkWidths", eu_sizes)
            self.assertNotIn("gLocalizedFontJaSystemWidths", eu_sizes)
            self.assertNotIn("gLocalizedFontZhHansSystemWidths", eu_sizes)


if __name__ == "__main__":
    unittest.main()
