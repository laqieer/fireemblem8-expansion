"""Automated verification for Restoration of Grado project CJK fonts (#326, TC-GRADO-CJK-FONTS-001)."""

from __future__ import annotations

import importlib.util
import json
import os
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
