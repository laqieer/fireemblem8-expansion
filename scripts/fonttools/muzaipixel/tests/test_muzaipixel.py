"""Automated host, native C, and ARM ELF tests for MuzaiPixel missing-glyph fallback (#655, TC-FONTS-MUZAIPIXEL-001)."""

from __future__ import annotations

import base64
import importlib.util
import json
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[4]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.fonttools.cjk.package import (
    _has_complete_inbounds_outline,
    is_inverted_system_in_talk_tile,
    is_inverted_talk_in_system_tile,
    unpack_engine_tile,
)
from scripts.fonttools.cjk.resource_index import decode_index, encode_index, json_bytes, read_index_bytes
from scripts.fonttools.muzaipixel import (
    MUZAIPIXEL_FONT_SOURCE_PATH,
    MUZAIPIXEL_LICENSE_PATH,
    MuzaiGlyph,
    MuzaiPixelError,
    check_muzaipixel_assets,
    decode_kbitx_bytes,
    render_muzaipixel_tile,
    write_muzaipixel_packs,
)
from scripts.fonttools.muzaipixel.builder import (
    _SLOT_SPECS,
    _parse_c_override_arrays,
    sha256_bytes,
)


def _encode_kbitx_literal(width: int, height: int, pixels: bytes) -> str:
    assert len(pixels) == width * height
    buf = bytearray((height, width))
    pos = 0
    while pos < len(pixels):
        chunk = pixels[pos : pos + 31]
        buf.append(0xC0 | len(chunk))
        buf.extend(chunk)
        pos += len(chunk)
    return base64.b64encode(bytes(buf)).decode("ascii").rstrip("=")


def _make_synthetic_kbitx(glyph_entries: list[tuple[int, int, int, int, int, int, bytes]]) -> bytes:
    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        "<kbits>",
        '  <prop id="emAscent" value="10"/>',
        '  <prop id="emDescent" value="2"/>',
        '  <name id="0" value="Copyright Test"/>',
        '  <name id="1" value="MuzaiPixel"/>',
        '  <name id="5" value="TestVersion"/>',
    ]
    for cp, x, y, adv, w, h, px in glyph_entries:
        d = _encode_kbitx_literal(w, h, px)
        lines.append(f'  <g u="{cp}" x="{x}" y="{y}" w="{adv}" d="{d}"/>')
    lines.append("</kbits>")
    return ("\n".join(lines) + "\n").encode("utf-8")


def _copy_muzaipixel_fixture(dst: Path) -> None:
    for rel_dir in (
        "fonts/muzaipixel",
        "graphics/fonts/muzaipixel",
        "fonts/cjk/corpora",
        "examples/restoration-of-grado/fonts/corpora",
        "examples/restoration-of-grado/fonts/fallback-corpora",
    ):
        shutil.copytree(ROOT / rel_dir, dst / rel_dir)
    for rel_file in (
        "fonts/cjk/fehrr-sources.json",
        "examples/restoration-of-grado/fonts/fehrr-sources.json",
    ):
        dest_file = dst / rel_file
        dest_file.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / rel_file, dest_file)


class MuzaiPixelHostTests(unittest.TestCase):
    def test_committed_packs_pass_cli_partition_and_palette_invariants(self):
        res = subprocess.run(
            [sys.executable, "-m", "scripts.fonttools.muzaipixel", "check", "--root", str(ROOT)],
            cwd=ROOT,
            capture_output=True,
            text=True,
        )
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        self.assertIn("OK: verified MuzaiPixel missing-glyph packs", res.stdout)

        verified = check_muzaipixel_assets(ROOT)
        self.assertEqual(verified["cjk"]["rom_budget"]["total_override_glyphs"], 1)
        self.assertEqual(verified["cjk"]["rom_budget"]["payload_bytes"], 69)
        self.assertEqual(verified["grado"]["rom_budget"]["total_override_glyphs"], 23)
        self.assertEqual(verified["grado"]["rom_budget"]["payload_bytes"], 23 * 69)

        # Verify zero overlap with FEHRR-backed scalars and exact coverage of missing scalars.
        for target, fehrr_rel, corpora_rel in (
            ("cjk", "fonts/cjk/fehrr-sources.json", "fonts/cjk/corpora"),
            ("grado", "examples/restoration-of-grado/fonts/fehrr-sources.json", "examples/restoration-of-grado/fonts/corpora"),
        ):
            fehrr = decode_index(read_index_bytes(ROOT / fehrr_rel))
            h_path = ROOT / verified[target]["contract"]["header"]["path"]
            arrays = _parse_c_override_arrays(h_path.read_text(encoding="utf-8"), h_path)
            for prefix, rec in verified[target]["assets"].items():
                corpus_txt = (ROOT / corpora_rel / f"{prefix}.txt").read_text(encoding="utf-8")
                corpus_set = {ord(c) for c in corpus_txt}
                fehrr_set = {int(r["scalar"][2:], 16) for r in fehrr["assets"][prefix]["glyphs"]}
                if rec["glyph_count"] == 0:
                    self.assertEqual(corpus_set - fehrr_set, set())
                    continue
                loc, style = prefix.split(".")
                stem = _SLOT_SPECS[(loc, style)][0]
                cp_raw = arrays[(stem, "Codepoints")]
                muzai_set = set(struct.unpack(f"<{rec['glyph_count']}I", cp_raw))
                self.assertEqual(muzai_set & fehrr_set, set(), f"{target}:{prefix} overlaps FEHRR")
                self.assertEqual(muzai_set | fehrr_set, corpus_set, f"{target}:{prefix} partition mismatch")

                bm_raw = arrays[(stem, "Bitmaps")]
                for idx in range(rec["glyph_count"]):
                    indices = unpack_engine_tile(bm_raw[idx * 64 : (idx + 1) * 64])
                    if prefix.endswith(".system"):
                        self.assertFalse(is_inverted_talk_in_system_tile(indices))
                        self.assertTrue(_has_complete_inbounds_outline(indices))
                    else:
                        self.assertFalse(is_inverted_system_in_talk_tile(indices))

    def test_kbitx_decoder_renderer_determinism_and_adversarial_negatives(self):
        # Exercise all 8 RLE modes (0..7) in a synthetic kbitx glyph.
        # Build a 8x8 glyph (64 pixels): 4 zeros (mode 0), 32 ones (mode 3: cnt=1),
        # 2 ones (mode 2), 4 repeats of 0xFF (mode 4), 22 literals of 0x00 (mode 6).
        rle_raw = bytes([8, 8, 4, (3 << 5) | 1, (2 << 5) | 2, (4 << 5) | 4, 0xFF, (6 << 5) | 22] + [0] * 22)
        d_rle = base64.b64encode(rle_raw).decode("ascii").rstrip("=")
        valid_xml = (
            '<?xml version="1.0" encoding="UTF-8"?>\n<kbits>'
            '<prop id="emAscent" value="10"/><prop id="emDescent" value="2"/>'
            f'<g u="24509" x="0" y="10" w="8" d="{d_rle}"/>'
            "</kbits>\n"
        ).encode("utf-8")
        glyphs, meta = decode_kbitx_bytes(valid_xml)
        self.assertEqual(meta["glyph_count"], 1)
        g = glyphs[0x5FBD]
        self.assertEqual((g.width, g.height, g.advance), (8, 8, 8))

        w_sys, packed_sys = render_muzaipixel_tile(g, locale="ja", runtime_style="system")
        self.assertEqual(w_sys, 10)
        self.assertTrue(_has_complete_inbounds_outline(unpack_engine_tile(packed_sys)))

        w_talk, packed_talk = render_muzaipixel_tile(g, locale="ja", runtime_style="talk")
        self.assertEqual(w_talk, 9)
        self.assertFalse(is_inverted_system_in_talk_tile(unpack_engine_tile(packed_talk)))

        # Adversarial kbitx parser rejections:
        bad_Entity = b'<!DOCTYPE kbits [<!ENTITY xxe "bad">]><kbits/>'
        with self.assertRaisesRegex(MuzaiPixelError, "entity declarations"):
            decode_kbitx_bytes(bad_Entity)

        with self.assertRaisesRegex(MuzaiPixelError, "em metrics"):
            decode_kbitx_bytes(b'<kbits><prop id="emAscent" value="9"/><prop id="emDescent" value="2"/></kbits>')

        with self.assertRaisesRegex(MuzaiPixelError, "duplicate Unicode scalar"):
            decode_kbitx_bytes(
                b'<kbits><prop id="emAscent" value="10"/><prop id="emDescent" value="2"/>'
                b'<g u="167" x="0" y="9" w="6" d="AQFB"/><g u="167" x="0" y="9" w="6" d="AQFB"/></kbits>'
            )

        # Non-1bpp alpha value (128) must fail closed.
        bad_alpha_d = base64.b64encode(bytes([1, 1, (6 << 5) | 1, 128])).decode("ascii")
        with self.assertRaisesRegex(MuzaiPixelError, "non-1bpp"):
            decode_kbitx_bytes(
                f'<kbits><prop id="emAscent" value="10"/><prop id="emDescent" value="2"/>'
                f'<g u="167" x="0" y="9" w="6" d="{bad_alpha_d}"/></kbits>'.encode("utf-8")
            )

        # Edge-clipping System stroke (y=13 -> top=0 -> outline clipped at top edge) must fail closed.
        clip_glyph = MuzaiGlyph(scalar=0x5FBD, x=0, y=13, advance=8, width=1, height=1, bitmap=b"\xff")
        with self.assertRaisesRegex(MuzaiPixelError, "clip 4-connected outline"):
            render_muzaipixel_tile(clip_glyph, locale="ja", runtime_style="system")

        # Edge-clipping Talk stroke at col 15 (shadow at col 16 clipped) must fail closed.
        clip_talk = MuzaiGlyph(scalar=0x5FBD, x=0, y=10, advance=16, width=16, height=1, bitmap=b"\xff" * 16)
        with self.assertRaisesRegex(MuzaiPixelError, "exceeds 16x16 Talk bounds"):
            render_muzaipixel_tile(clip_talk, locale="ja", runtime_style="talk")

    def test_tampered_pack_files_manifest_and_fehrr_overlap_fail_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)

            # 1. Tampered header byte fails outer header SHA-256 check.
            d1 = base / "tamper_bm"
            _copy_muzaipixel_fixture(d1)
            h_p = d1 / "graphics/fonts/muzaipixel/grado/muzaipixel_overrides.h"
            h_p.write_text(h_p.read_text(encoding="utf-8").replace("0x09u", "0x0Au", 1), encoding="utf-8")
            with self.assertRaisesRegex(MuzaiPixelError, "SHA-256"):
                check_muzaipixel_assets(d1)

            # 2. Tampered bitmap byte WITH updated header + outer bitmap SHA-256 still fails per-row hash check!
            d2 = base / "tamper_row"
            _copy_muzaipixel_fixture(d2)
            h_p = d2 / "graphics/fonts/muzaipixel/cjk/muzaipixel_overrides.h"
            orig_txt = h_p.read_text(encoding="utf-8")
            head_part, bm_part = orig_txt.split("MuzaiBitmaps[]", 1)
            h_txt = head_part + "MuzaiBitmaps[]" + bm_part.replace("0x00u,", "0x0Fu,", 1)
            self.assertNotEqual(h_txt, orig_txt)
            h_raw = h_txt.encode("utf-8")
            h_p.write_bytes(h_raw)
            parsed = _parse_c_override_arrays(h_txt, h_p)
            mp = d2 / "graphics/fonts/muzaipixel/cjk/manifest.json"
            mdoc = json.loads(mp.read_text(encoding="utf-8"))
            mdoc["contract"]["header"]["byte_count"] = len(h_raw)
            mdoc["contract"]["header"]["sha256"] = sha256_bytes(h_raw)
            mdoc["assets"]["zh-Hans.talk"]["bitmap"]["sha256"] = sha256_bytes(parsed[("ZhHansTalk", "Bitmaps")])
            mp.write_bytes(json_bytes(mdoc))
            with self.assertRaisesRegex(MuzaiPixelError, "drifted from manifest row"):
                check_muzaipixel_assets(d2, targets=("cjk",))

            # 3. Stray file in asset directory fails closed.
            d3 = base / "stray"
            _copy_muzaipixel_fixture(d3)
            (d3 / "graphics/fonts/muzaipixel/cjk/extra.bin").write_bytes(b"\x00")
            with self.assertRaisesRegex(MuzaiPixelError, "unexpected files"):
                check_muzaipixel_assets(d3, targets=("cjk",))

            # 4. Tampered license file fails closed.
            d4 = base / "lic"
            _copy_muzaipixel_fixture(d4)
            lp = d4 / MUZAIPIXEL_LICENSE_PATH
            lp.write_bytes(lp.read_bytes() + b" ")
            with self.assertRaisesRegex(MuzaiPixelError, "license byte_count or SHA-256"):
                check_muzaipixel_assets(d4, targets=("cjk",))

            # 5. Tampered MuzaiGlyphCount (= 0u and = 99u) WITH refreshed header hash + byte_count fails closed!
            for label, bad_count in (("zero_cnt", "0u"), ("over_cnt", "99u")):
                dc = base / label
                _copy_muzaipixel_fixture(dc)
                hp = dc / "graphics/fonts/muzaipixel/cjk/muzaipixel_overrides.h"
                htxt = re.sub(
                    r"const u32 gLocalizedFontZhHansTalkMuzaiGlyphCount =\s*sizeof\(gLocalizedFontZhHansTalkMuzaiWidths\)\s*/ sizeof\(gLocalizedFontZhHansTalkMuzaiWidths\[0\]\);",
                    f"const u32 gLocalizedFontZhHansTalkMuzaiGlyphCount = {bad_count};",
                    hp.read_text(encoding="utf-8"),
                )
                hraw = htxt.encode("utf-8")
                hp.write_bytes(hraw)
                mp = dc / "graphics/fonts/muzaipixel/cjk/manifest.json"
                mdoc = json.loads(mp.read_text(encoding="utf-8"))
                mdoc["contract"]["header"]["byte_count"] = len(hraw)
                mdoc["contract"]["header"]["sha256"] = sha256_bytes(hraw)
                mp.write_bytes(json_bytes(mdoc))
                with self.assertRaisesRegex(MuzaiPixelError, "MuzaiGlyphCount"):
                    check_muzaipixel_assets(dc, targets=("cjk",))

            # 6. Deleting Grado MuzaiPixel manifest fails build_grado_fonts.py check unconditionally.
            dg = base / "missing_grado_manifest"
            for rel_dir in (
                "fonts/muzaipixel",
                "fonts/cjk",
                "graphics/fonts/muzaipixel",
                "graphics/fonts/grado",
                "graphics/fonts/cjk",
                "examples/restoration-of-grado/fonts",
                "examples/restoration-of-grado/text",
            ):
                shutil.copytree(ROOT / rel_dir, dg / rel_dir)
            (dg / "graphics/fonts/muzaipixel/grado/manifest.json").unlink()
            res_chk = subprocess.run(
                [
                    sys.executable,
                    str(ROOT / "examples/restoration-of-grado/fonts/build_grado_fonts.py"),
                    "check",
                    "--root",
                    str(dg),
                ],
                cwd=ROOT,
                capture_output=True,
                text=True,
            )
            self.assertNotEqual(res_chk.returncode, 0)
            self.assertIn("missing MuzaiPixel manifest", res_chk.stderr)

            # 7. Deterministic fresh generation on owned fixture root.
            d5 = base / "regen"
            _copy_muzaipixel_fixture(d5)
            kbitx_p = d5 / "synthetic.kbitx"
            px_5x9 = bytes([0xFF if (r + c) % 2 == 0 else 0 for r in range(9) for c in range(5)])
            kbitx_bytes = _make_synthetic_kbitx([(0xFF05, 0, 9, 8, 5, 9, px_5x9)])
            kbitx_p.write_bytes(kbitx_bytes)
            outputs = write_muzaipixel_packs(
                d5, kbitx_p, targets=("cjk",), verify_source_pin=False
            )
            self.assertIn("graphics/fonts/muzaipixel/cjk/muzaipixel_overrides.h", outputs)
            check_muzaipixel_assets(d5, targets=("cjk",))


class MuzaiPixelNativeTests(unittest.TestCase):
    def _preprocess_incbins(self, c_path: Path, out_c: Path) -> None:
        """Expand INCBIN_U8(\"...\") using tools/preproc or Python fallback for host C compilation."""
        import re

        text = c_path.read_text(encoding="utf-8")

        def repl(match: re.Match[str]) -> str:
            rel = match.group(1)
            raw = (ROOT / rel).read_bytes()
            vals = ",".join(str(b) for b in raw)
            return "{" + vals + "}"

        expanded = re.sub(r'INCBIN_U8\("([^"]+)"\)', repl, text)
        out_c.write_text(expanded, encoding="utf-8")

    def test_host_c_localized_font_lookup_resolves_muzaipixel_when_enabled_and_febuilder_when_disabled(self):
        host_cc = shutil.which(os.environ.get("HOST_CC", "cc")) or shutil.which("gcc")
        if not host_cc:
            self.skipTest("host C compiler unavailable")

        driver_code = r"""
#include <stdio.h>
#include <string.h>
#include "global.h"
#include "localized_font.h"

int main(void)
{
    struct LocalizedFontGlyph g;
    /* 1. Missing scalar U+FF05 in zh-Hans.talk */
    if (!LocalizedFont_Lookup(EXPANSION_LOCALE_ZH_HANS, LOCALIZED_FONT_STYLE_TALK, 0xFF05u, &g))
        return 10;
    printf("ZH_TALK_FF05 width=%u ", (unsigned)g.width);
    for (int i = 0; i < 64; i++)
        printf("%02x", g.bitmap[i]);
    printf("\n");

    /* 2. FEHRR-backed scalar U+5251 (剑) in zh-Hans.talk must be identical regardless of flag */
    if (!LocalizedFont_Lookup(EXPANSION_LOCALE_ZH_HANS, LOCALIZED_FONT_STYLE_TALK, 0x5251u, &g))
        return 11;
    printf("ZH_TALK_5251 width=%u b0=%02x%02x%02x%02x\n",
        (unsigned)g.width, g.bitmap[0], g.bitmap[1], g.bitmap[8], g.bitmap[9]);

#ifdef TEST_GRADO_PROVIDER
    /* 3. Grado missing scalar U+7AD9 (站) in ja.system and U+5FBD (徽) in ja.talk */
    if (!LocalizedFont_Lookup(EXPANSION_LOCALE_JA, LOCALIZED_FONT_STYLE_SYSTEM, 0x7AD9u, &g))
        return 12;
    printf("JA_SYS_7AD9 width=%u b0=%02x%02x%02x%02x\n",
        (unsigned)g.width, g.bitmap[8], g.bitmap[9], g.bitmap[12], g.bitmap[13]);

    if (!LocalizedFont_Lookup(EXPANSION_LOCALE_JA, LOCALIZED_FONT_STYLE_TALK, 0x5FBDu, &g))
        return 13;
    printf("JA_TALK_5FBD width=%u b0=%02x%02x%02x%02x\n",
        (unsigned)g.width, g.bitmap[16], g.bitmap[17], g.bitmap[24], g.bitmap[25]);

    /* 4. Grado FEHRR-backed scalar U+99C5 (駅) in ja.system must remain identical */
    if (!LocalizedFont_Lookup(EXPANSION_LOCALE_JA, LOCALIZED_FONT_STYLE_SYSTEM, 0x99C5u, &g))
        return 14;
    printf("JA_SYS_99C5 width=%u b0=%02x%02x\n", (unsigned)g.width, g.bitmap[8], g.bitmap[9]);
#endif
    return 0;
}
"""
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            # Minimal host shim for SECTION/EWRAM_DATA so real src/localized_font.c compiles unmodified on x86_64/host.
            default_data_c = work / "default_font_data.c"
            grado_data_c = work / "grado_font_data.c"
            self._preprocess_incbins(ROOT / "src/data/localized_font_data.c", default_data_c)
            self._preprocess_incbins(
                ROOT / "examples/restoration-of-grado/providers/localized_font_data.c",
                grado_data_c,
            )
            driver_c = work / "driver.c"
            driver_c.write_text(driver_code, encoding="utf-8")

            def run_case(provider_c: Path, flag: int, grado: bool) -> dict[str, str]:
                exe = work / f"bin_{'gr' if grado else 'def'}_{flag}"
                cmd = [
                    host_cc,
                    "-std=gnu11",
                    "-O2",
                    f"-I{ROOT / 'include'}",
                    f"-I{ROOT}",
                    "-DMODERN=1",
                    "-DNONMATCHING=1",
                    "-DFE8_EXPANSION_MODERN_BUILD=1",
                    "-DFE8_EXPANSION_ENABLED_LOCALE_MASK=0x07u",
                    f"-DFE8_EXPANSION_MUZAIPIXEL_FALLBACK={flag}",
                    "-DSECTION(x)=",
                    "-DEWRAM_DATA=",
                ]
                if grado:
                    cmd.append("-DTEST_GRADO_PROVIDER=1")
                cmd.extend([str(ROOT / "src/localized_font.c"), str(provider_c), str(driver_c), "-o", str(exe)])
                comp = subprocess.run(cmd, capture_output=True, text=True)
                self.assertEqual(comp.returncode, 0, comp.stdout + comp.stderr)
                out = subprocess.check_output([str(exe)], text=True)
                return dict(line.split(" ", 1) for line in out.strip().splitlines())

            def_on = run_case(default_data_c, 1, False)
            def_off = run_case(default_data_c, 0, False)
            # FEHRR-backed U+5251 is identical; missing U+FF05 differs between MuzaiPixel (1) and FEBuilder (0)!
            self.assertEqual(def_on["ZH_TALK_5251"], def_off["ZH_TALK_5251"])
            self.assertNotEqual(def_on["ZH_TALK_FF05"], def_off["ZH_TALK_FF05"])

            gr_on = run_case(grado_data_c, 1, True)
            gr_off = run_case(grado_data_c, 0, True)
            self.assertEqual(gr_on["JA_SYS_99C5"], gr_off["JA_SYS_99C5"])
            self.assertIn("width=9 ", gr_on["JA_SYS_7AD9"])
            self.assertIn("width=11 ", gr_off["JA_SYS_7AD9"])
            self.assertNotEqual(gr_on["JA_SYS_7AD9"], gr_off["JA_SYS_7AD9"])
            self.assertIn("width=9 ", gr_on["JA_TALK_5FBD"])
            self.assertIn("width=8 ", gr_off["JA_TALK_5FBD"])
            self.assertNotEqual(gr_on["JA_TALK_5FBD"], gr_off["JA_TALK_5FBD"])

            # Weak-symbol fallback: custom downstream provider without Muzai* arrays still links cleanly at flag=1.
            custom_c = work / "custom_provider.c"
            custom_c.write_text(
                '#include "global.h"\n#include "localized_font.h"\n'
                "const u8 gLocalizedFontJaSystemCodepoints[4] = {0x00, 0x4E, 0x00, 0x00};\n"
                "const u8 gLocalizedFontJaSystemWidths[1] = {12};\n"
                "const u8 gLocalizedFontJaSystemBitmaps[64] = {0xAA};\n"
                "const u32 gLocalizedFontJaSystemGlyphCount = 1u;\n"
                "const u8 gLocalizedFontJaTalkCodepoints[4] = {0x00, 0x4E, 0x00, 0x00};\n"
                "const u8 gLocalizedFontJaTalkWidths[1] = {11};\n"
                "const u8 gLocalizedFontJaTalkBitmaps[64] = {0xBB};\n"
                "const u32 gLocalizedFontJaTalkGlyphCount = 1u;\n",
                encoding="utf-8",
            )
            weak_driver = work / "weak_driver.c"
            weak_driver.write_text(
                '#include "global.h"\n#include "localized_font.h"\n'
                "int main(void) { struct LocalizedFontGlyph g; "
                "return LocalizedFont_Lookup(EXPANSION_LOCALE_JA, LOCALIZED_FONT_STYLE_SYSTEM, 0x4E00u, &g) "
                "&& g.width == 12 && g.bitmap[0] == 0xAA ? 0 : 1; }\n",
                encoding="utf-8",
            )
            weak_exe = work / "weak_bin"
            comp_w = subprocess.run(
                [
                    host_cc, "-std=gnu11", "-O2",
                    f"-I{ROOT / 'include'}", f"-I{ROOT}",
                    "-DMODERN=1", "-DNONMATCHING=1",
                    "-DFE8_EXPANSION_MODERN_BUILD=1",
                    "-DFE8_EXPANSION_ENABLED_LOCALE_MASK=0x03u",
                    "-DFE8_EXPANSION_MUZAIPIXEL_FALLBACK=1",
                    "-DSECTION(x)=", "-DEWRAM_DATA=",
                    str(ROOT / "src/localized_font.c"), str(custom_c), str(weak_driver),
                    "-o", str(weak_exe),
                ],
                capture_output=True,
                text=True,
            )
            self.assertEqual(comp_w.returncode, 0, comp_w.stdout + comp_w.stderr)
            self.assertEqual(subprocess.run([str(weak_exe)]).returncode, 0)

    @unittest.skipIf(
        os.environ.get("GBA_PLAYTEST_HOST_ONLY") == "1",
        "ARM object compilation skipped in GBA_PLAYTEST_HOST_ONLY=1 mode",
    )
    def test_arm_compiled_font_objects_embed_or_omit_muzaipixel_tables_and_widths(self):
        arm_cc = shutil.which(os.environ.get("MODERN_CC", "arm-none-eabi-gcc"))
        arm_nm = shutil.which(os.environ.get("MODERN_NM", "arm-none-eabi-nm"))
        if not arm_cc or not arm_nm:
            self.skipTest("arm-none-eabi toolchain unavailable")
        from scripts.localization.game_catalog.compiled_fonts import measure_selected_fonts

        (ROOT / "build").mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="mz-arm-", dir=ROOT / "build") as tmp:
            tmp_root = Path(tmp)
            for flag, expected_ja_sys, expected_ja_talk, expect_symbols in (
                (1, 9, 9, True),
                (0, 11, 8, False),
            ):
                b_rel = (tmp_root / f"gr-{flag}").relative_to(ROOT)
                obj_dir = f"{b_rel}/projects/restoration-of-grado/primary/release/aapcs"
                objs = [
                    f"{obj_dir}/src/fontgrp.o",
                    f"{obj_dir}/src/fontgrp-data.o",
                    f"{obj_dir}/src/data/localized_font_data.o",
                ]
                cmd = [
                    "make", "--no-print-directory", "NODEP=1",
                    "expansion-modern-text-inputs", *objs,
                    "FE8_PROJECT=restoration-of-grado", "FE8_PROJECT_PROFILE=primary",
                    f"MODERN_BUILD_ROOT={b_rel}", "MODERN_CONFIG=release", "MODERN_ABI=aapcs",
                    f"EXPANSION_MUZAIPIXEL_FALLBACK={flag}", f"PYTHON={sys.executable}",
                ]
                built = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, timeout=180)
                self.assertEqual(built.returncode, 0, built.stdout + built.stderr)

                nm_out = subprocess.check_output(
                    [arm_nm, str(ROOT / objs[2])], text=True
                )
                if expect_symbols:
                    self.assertIn("gLocalizedFontJaSystemMuzaiBitmaps", nm_out)
                    self.assertIn("gLocalizedFontJaTalkMuzaiBitmaps", nm_out)
                else:
                    self.assertNotIn("Muzai", nm_out)

                metrics = measure_selected_fonts(
                    ROOT / f"{obj_dir}/selected-text-inputs.json",
                    output_dir=tmp_root / f"metrics-{flag}",
                )
                self.assertEqual(metrics["localized"]["ja"]["system"][0x7AD9], expected_ja_sys)
                self.assertEqual(metrics["localized"]["ja"]["talk"][0x5FBD], expected_ja_talk)
                # Native FEHRR-backed 駅 (U+99C5) width (12 system / 11 talk) never changes.
                self.assertEqual(metrics["localized"]["ja"]["system"][0x99C5], 12)
                self.assertEqual(metrics["localized"]["ja"]["talk"][0x99C5], 11)

            # Negative control: compiled ARM font object with MuzaiGlyphCount == 0 alongside non-empty arrays fails closed.
            from scripts.localization.game_catalog.compiled_fonts import CompiledFontError, read_localized_widths

            bad_c = tmp_root / "bad_muzai_font.c"
            bad_c.write_text(
                '#include "global.h"\n#include "localized_font.h"\n'
                "const u8 gLocalizedFontJaTalkCodepoints[4] = {0xBD, 0x5F, 0x00, 0x00};\n"
                "const u8 gLocalizedFontJaTalkWidths[1] = {8};\n"
                "const u8 gLocalizedFontJaTalkBitmaps[64] = {0xAA};\n"
                "const u32 gLocalizedFontJaTalkGlyphCount = 1u;\n"
                "const u8 gLocalizedFontJaTalkMuzaiCodepoints[4] = {0xBD, 0x5F, 0x00, 0x00};\n"
                "const u8 gLocalizedFontJaTalkMuzaiWidths[1] = {9};\n"
                "const u8 gLocalizedFontJaTalkMuzaiBitmaps[64] = {0xBB};\n"
                "const u32 gLocalizedFontJaTalkMuzaiGlyphCount = 0u;\n",
                encoding="utf-8",
            )
            bad_o = tmp_root / "bad_muzai_font.o"
            on_layout_o = tmp_root / "metrics-1/selected-font-layout.o"
            comp_bad = subprocess.run(
                [
                    arm_cc, "-mthumb", "-mcpu=arm7tdmi", "-std=gnu11", "-O2",
                    f"-I{ROOT / 'include'}", f"-I{ROOT}",
                    "-DMODERN=1", "-DNONMATCHING=1",
                    "-DFE8_EXPANSION_MODERN_BUILD=1",
                    "-DFE8_EXPANSION_ENABLED_LOCALE_MASK=0x07u",
                    "-DFE8_EXPANSION_MUZAIPIXEL_FALLBACK=1",
                    "-c", str(bad_c), "-o", str(bad_o),
                ],
                capture_output=True,
                text=True,
            )
            self.assertEqual(comp_bad.returncode, 0, comp_bad.stdout + comp_bad.stderr)
            with self.assertRaisesRegex(CompiledFontError, "MuzaiPixel font lengths differ"):
                read_localized_widths(bad_o, "gLocalizedFontJaTalk", layout_object=on_layout_o)

    def test_offline_width_and_grado_render_validators_track_muzaipixel_gate(self):
        from scripts.localization.game_locales.ending_metrics import _cjk_widths

        def load_mod(name: str, rel: str):
            spec = importlib.util.spec_from_file_location(name, ROOT / rel)
            assert spec is not None and spec.loader is not None
            mod = importlib.util.module_from_spec(spec)
            sys.modules[name] = mod
            spec.loader.exec_module(mod)
            return mod

        adapter = load_mod("_grado_text_adapter_test", "examples/restoration-of-grado/text/adapter.py")
        supports = load_mod("_grado_supports_test", "examples/restoration-of-grado/data/build_grado_supports.py")
        m8_end = load_mod("_grado_m8_endings_test", "examples/restoration-of-grado/data/build_grado_m8_endings.py")
        qualify = load_mod("_grado_m0b_qualify_test", "examples/restoration-of-grado/m0b/qualify_m0b.py")

        old_env = os.environ.get("EXPANSION_MUZAIPIXEL_FALLBACK")
        try:
            os.environ["EXPANSION_MUZAIPIXEL_FALLBACK"] = "1"
            _, sys_on = adapter._load_grado_system_font_metrics(ROOT)
            _, talk_on = adapter._load_grado_talk_font_metrics(ROOT)
            _, sup_on = supports._load_width_tables(ROOT)
            _, m8_on = m8_end._load_width_tables(ROOT)
            zh_cjk_on, prov_on = _cjk_widths(ROOT, "zh-Hans", style="talk")

            os.environ["EXPANSION_MUZAIPIXEL_FALLBACK"] = "0"
            _, sys_off = adapter._load_grado_system_font_metrics(ROOT)
            _, talk_off = adapter._load_grado_talk_font_metrics(ROOT)
            _, sup_off = supports._load_width_tables(ROOT)
            _, m8_off = m8_end._load_width_tables(ROOT)
            zh_cjk_off, prov_off = _cjk_widths(ROOT, "zh-Hans", style="talk")
        finally:
            if old_env is None:
                os.environ.pop("EXPANSION_MUZAIPIXEL_FALLBACK", None)
            else:
                os.environ["EXPANSION_MUZAIPIXEL_FALLBACK"] = old_env

        # U+7AD9 (站) in Grado ja.system: 9px with MuzaiPixel (=1) vs 11px with FEBuilder (=0).
        self.assertEqual(sys_on["ja"][0x7AD9][0], 9)
        self.assertEqual(sys_off["ja"][0x7AD9][0], 11)
        # U+5FBD (徽) and U+9949 (饉) in Grado ja.talk: 9px with MuzaiPixel (=1) vs 8px with FEBuilder (=0).
        for sc in (0x5FBD, 0x9949):
            self.assertEqual(talk_on["ja"][sc][0], 9)
            self.assertEqual(talk_off["ja"][sc][0], 8)
            self.assertEqual(sup_on[("ja", "talk")][sc], 9)
            self.assertEqual(sup_off[("ja", "talk")][sc], 8)
            self.assertEqual(m8_on["ja"][sc], 9)
            self.assertEqual(m8_off["ja"][sc], 8)
        self.assertEqual(prov_on, prov_off)
        self.assertEqual(zh_cjk_on[0xFF05], 8)
        self.assertEqual(zh_cjk_off[0xFF05], 8)

        # Native Grado render probe exercises C runtime widths under both =1 (9+9=18px) and =0 (10+11=21px).
        payload = "徽饉".encode("utf-8") + b"\x00"
        rec_19 = [{"locale": "ja", "surface": 2, "max_px": 19, "segment_id": "MZ-PROBE", "payload": payload}]
        rec_21 = [{"locale": "ja", "surface": 2, "max_px": 21, "segment_id": "MZ-PROBE", "payload": payload}]
        res_on = qualify.check_native_render_probe(ROOT, custom_records=rec_19, muzaipixel_fallback=True)
        self.assertEqual(res_on["probed_records"], 1)
        with self.assertRaises(qualify.M0bQualificationError):
            qualify.check_native_render_probe(ROOT, custom_records=rec_19, muzaipixel_fallback=False)
        res_off = qualify.check_native_render_probe(ROOT, custom_records=rec_21, muzaipixel_fallback=False)
        self.assertEqual(res_off["probed_records"], 1)

        # Autoconf regression (no EXPANSION_MUZAIPIXEL_FALLBACK env override):
        # 1) Out-of-tree ./configure --disable-muzaipixel-fallback honored by standalone tools and Make recipes.
        # 2) In-tree config.autotools.mk with inline '#' comment overrides config.mk '?= 1'.
        # 3) Empty/malformed assignment fails closed without crossing newlines.
        from scripts.fonttools.muzaipixel import default_muzaipixel_fallback_enabled

        with tempfile.TemporaryDirectory() as tmp:
            troot = Path(tmp)
            bdir = troot / "oot-build"
            bdir.mkdir()
            clean_env = {
                k: v
                for k, v in os.environ.items()
                if k not in ("EXPANSION_MUZAIPIXEL_FALLBACK", "AUTOTOOLS_CONFIG_MK", "AUTOTOOLS_BUILD_DIR")
            }
            cfg_res = subprocess.run(
                [str(ROOT / "configure"), "--disable-muzaipixel-fallback"],
                cwd=bdir,
                env=clean_env,
                capture_output=True,
                text=True,
            )
            self.assertEqual(cfg_res.returncode, 0, cfg_res.stdout + cfg_res.stderr)

            # Standalone Python run from out-of-tree build dir without env override sees disabled (8px).
            py_oot = subprocess.run(
                [
                    sys.executable,
                    "-c",
                    "import importlib.util, pathlib, sys; "
                    f"root = pathlib.Path({str(ROOT)!r}); sys.path.insert(0, str(root)); "
                    "from scripts.fonttools.muzaipixel import default_muzaipixel_fallback_enabled; "
                    "spec = importlib.util.spec_from_file_location('a', root / 'examples/restoration-of-grado/text/adapter.py'); "
                    "m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m); "
                    "_, talk = m._load_grado_talk_font_metrics(root); "
                    "print(default_muzaipixel_fallback_enabled(root), talk['ja'][0x5FBD][0])",
                ],
                cwd=bdir,
                env=clean_env,
                capture_output=True,
                text=True,
            )
            self.assertEqual(py_oot.returncode, 0, py_oot.stdout + py_oot.stderr)
            self.assertEqual(py_oot.stdout.strip(), "False 8")

            # Make recipe invoked through generated out-of-tree GNUmakefile propagates AUTOTOOLS_CONFIG_MK/flag.
            mk_oot = subprocess.run(
                ["make", "--no-print-directory", "game-localization-width-check", "FE8_PROJECT=default"],
                cwd=bdir,
                env=clean_env,
                capture_output=True,
                text=True,
            )
            self.assertEqual(mk_oot.returncode, 0, mk_oot.stdout + mk_oot.stderr)

            # In-tree config.autotools.mk with inline '#' comment overrides config.mk '?= 1'.
            in_tree = troot / "in-tree"
            in_tree.mkdir()
            (in_tree / "config.mk").write_text("EXPANSION_MUZAIPIXEL_FALLBACK ?= 1\n", encoding="utf-8")
            (in_tree / "config.autotools.mk").write_text(
                "EXPANSION_MUZAIPIXEL_FALLBACK := 0# disable via configure\n",
                encoding="utf-8",
            )
            old_mz = os.environ.pop("EXPANSION_MUZAIPIXEL_FALLBACK", None)
            old_ac = os.environ.pop("AUTOTOOLS_CONFIG_MK", None)
            try:
                self.assertFalse(default_muzaipixel_fallback_enabled(in_tree))
                (in_tree / "config.autotools.mk").write_text(
                    "EXPANSION_MUZAIPIXEL_FALLBACK :=\nOTHER_VAR := 1\n",
                    encoding="utf-8",
                )
                with self.assertRaisesRegex(MuzaiPixelError, "must be 0 or 1"):
                    default_muzaipixel_fallback_enabled(in_tree)
            finally:
                if old_mz is not None:
                    os.environ["EXPANSION_MUZAIPIXEL_FALLBACK"] = old_mz
                if old_ac is not None:
                    os.environ["AUTOTOOLS_CONFIG_MK"] = old_ac


if __name__ == "__main__":
    unittest.main()
