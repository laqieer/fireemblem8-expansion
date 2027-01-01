"""Exercise optional Grado derivatives through the existing asset producers."""

from pathlib import Path
import json
import shlex
import shutil
import subprocess
import sys
import tempfile
import unittest

from PIL import Image


ROOT = Path(__file__).resolve().parents[3]
ASSETS = ROOT / "examples/restoration-of-grado/assets"


class GradoVisualAssetTests(unittest.TestCase):
    def test_project_profiles_keep_visual_and_state_providers_separate(self):
        for profile in ("primary", "en-backup", "ja-backup", "zh-Hans-backup", "reference"):
            with self.subTest(profile=profile):
                result = subprocess.run(
                    [
                        "make", "-sf", "project_selection.mk",
                        "--eval=probe:;@printf '%s\\n' '$(FE8_PROJECT_CODE_REPLACEMENTS)'",
                        "probe", "FE8_PROJECT=restoration-of-grado",
                        "FE8_PROJECT_PROFILE=" + profile,
                    ],
                    cwd=ROOT, capture_output=True, text=True, check=True, timeout=30,
                )
                replacements = dict(item.split("=", 1) for item in result.stdout.split())
                if profile == "reference":
                    self.assertIn("src/savemenu.c", replacements)
                    self.assertNotIn("src/cg.c", replacements)
                else:
                    # M0B release profiles unify #325 visual providers and #327 state/save providers.
                    self.assertIn("src/cg.c", replacements)
                    self.assertIn("src/savemenu.c", replacements)
                config = subprocess.run(
                    [
                        "make", "-sf", "project_selection.mk", "project-selection-config",
                        "FE8_PROJECT=restoration-of-grado", "FE8_PROJECT_PROFILE=" + profile,
                    ],
                    cwd=ROOT, capture_output=True, text=True, check=True, timeout=30,
                )
                selection = json.loads(config.stdout)
                self.assertEqual(selection["profile"], profile)
                self.assertEqual(
                    selection["asset_manifest"],
                    None if profile == "reference"
                    else "examples/restoration-of-grado/assets/manifest.json",
                )
                self.assertEqual(
                    selection["settings"]["EXPANSION_SAVE_COMPAT_EPOCH"], "256",
                )
                if profile == "reference":
                    self.assertEqual(selection["settings"], {"EXPANSION_SAVE_COMPAT_EPOCH": "256"})
                else:
                    self.assertEqual(selection["settings"]["MODERN_ROM_SIZE"], "32M")
                    self.assertEqual(selection["settings"]["EXPANSION_ROM_TITLE"], "GRADO RESTOR")

    def test_early_portrait_packages_alias_complete_live_entries(self):
        registry = json.loads((ROOT / "assets/portrait_registry.json").read_text())["entries"]
        expected = {
            "amelia": 25,
            "duessel": 37,
            "natasha": 17,
            "knoll": 41,
        }
        by_id = {entry["id"]: entry for entry in registry}
        for package, portrait_id in expected.items():
            with self.subTest(package=package):
                metadata = json.loads(
                    (ROOT / f"assets/portraits/{package}/metadata.json").read_text()
                )
                entry = by_id[portrait_id]
                components = metadata["alias"]["components"]
                self.assertEqual(metadata["portraitId"], portrait_id)
                self.assertEqual(metadata["anchors"]["mouth"], [entry["xMouth"], entry["yMouth"]])
                self.assertEqual(metadata["anchors"]["eyes"], [entry["xEyes"], entry["yEyes"]])
                self.assertEqual(metadata["blinkKind"], entry["blinkKind"])
                self.assertEqual(
                    components,
                    {
                        "img": entry["img"],
                        "imgChibi": entry["imgChibi"],
                        "pal": entry["pal"],
                        "imgMouth": entry["imgMouth"],
                    },
                )
                for suffix in ("img", "imgChibi", "imgMouth"):
                    self.assertTrue((ROOT / f"graphics/portrait/{components[suffix]}.png").is_file())
                self.assertTrue((ROOT / f"graphics/portrait/{components['pal']}.agbpal").is_file())

    def test_original_early_portrait_packages_generate_complete_valid_components(self):
        """#325/#330/#534: All 10 generated Grado portraits use valid slots, 32x4 2D tilesets, and non-overlapping 1-based anchors."""
        import struct

        def _lz77_decompress(blob):
            self.assertEqual(blob[0], 0x10)
            size = int.from_bytes(blob[1:4], "little")
            out = bytearray()
            pos = 4
            while len(out) < size:
                flags = blob[pos]
                pos += 1
                for bit in range(8):
                    if len(out) >= size:
                        break
                    if flags & (0x80 >> bit):
                        hi, lo = blob[pos], blob[pos + 1]
                        pos += 2
                        length = ((hi >> 4) & 0xF) + 3
                        disp = (((hi & 0xF) << 8) | lo) + 1
                        for _ in range(length):
                            out.append(out[-disp])
                    else:
                        out.append(blob[pos])
                        pos += 1
            return bytes(out)

        def _tile_bytes(sheet, tx, ty):
            raw = sheet.crop((tx * 8, ty * 8, tx * 8 + 8, ty * 8 + 8)).tobytes()
            packed = bytearray()
            for i in range(0, 64, 2):
                packed.append(raw[i] | (raw[i + 1] << 4))
            return bytes(packed)

        # Verify all 27 original Grado portraits (#566) use adapterVersion 2 (96x80 full bust).
        manifest = json.loads((ASSETS / "manifest.json").read_text(encoding="utf-8"))
        expected = {}
        for rec in manifest["assets"]:
            if rec.get("kind") == "formatted-portrait-package" and rec["sources"][0].startswith("graphics/portraits/grado/"):
                slug = Path(rec["sources"][0]).parent.name
                expected[slug] = (
                    rec["ownership"]["portraitId"],
                    rec["ownership"]["symbol"],
                    rec["id"],
                    rec["options"]["adapterVersion"],
                )
        self.assertEqual(len(expected), 27)
        (ROOT / "build").mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="grado-orig-portraits-", dir=ROOT / "build") as directory:
            out_dir = Path(directory) / "generated/assets"
            generated = subprocess.run(
                [
                    sys.executable, "-B", "-m", "scripts.assets",
                    "--manifest", str(ASSETS / "manifest.json"),
                    "--out-dir", str(out_dir), "--item-id-cap", "0xCD", "generate",
                ],
                cwd=ROOT, capture_output=True, text=True, timeout=60,
            )
            self.assertEqual(generated.returncode, 0, generated.stdout + generated.stderr)
            portrait_inc = (out_dir / "portrait_data.inc").read_text(encoding="utf-8")
            portrait_hdr = (out_dir / "portrait_components.h").read_text(encoding="utf-8")

            tsa = (ROOT / "graphics/misc/gBattleForecast_0.tsa.bin").read_bytes()
            tw, th = tsa[0] + 1, tsa[1] + 1
            self.assertEqual((tw, th), (10, 9))
            tsa_rows = [
                [struct.unpack_from("<H", tsa, 2 + (r * tw + c) * 2)[0] & 0x3FF for c in range(tw)]
                for r in range(th)
            ]
            tsa_rows.reverse()

            for name, (portrait_id, symbol, asset_id, adapter_ver) in expected.items():
                with self.subTest(portrait=name):
                    self.assertEqual(adapter_ver, 2)
                    pdir = ROOT / "graphics/portraits/grado" / name
                    meta = json.loads((pdir / "metadata.json").read_text(encoding="utf-8"))
                    self.assertEqual(meta["portraitId"], portrait_id)
                    self.assertEqual(meta["symbol"], symbol)
                    self.assertEqual(meta["blinkKind"], "FACE_BLINK_NORMAL")
                    self.assertEqual(meta["alias"], {"mode": "generated", "components": {}})
                    ex, ey = meta["anchors"]["eyes"]
                    mx, my = meta["anchors"]["mouth"]
                    self.assertTrue(2 <= ex <= 6 and 2 <= mx <= 6 and 0 <= ey <= 7 and 0 <= my <= 7)
                    self.assertGreaterEqual(my - ey, 2, "blink and mouth 32x16 frames must not overlap")
                    with Image.open(pdir / f"{name}.png") as sheet:
                        self.assertEqual(sheet.mode, "P")
                        self.assertEqual(sheet.size, (128, 112))
                        self.assertEqual(sheet.info.get("transparency"), 0)
                        pal = sheet.getpalette()
                        self.assertEqual(len(pal), 48)
                        # Verify v2 96x80 direct FE8 anchor coordinates (x * 8, y * 8).
                        main_eye = sheet.crop((ex * 8, ey * 8, ex * 8 + 32, ey * 8 + 16)).tobytes()
                        main_mouth = sheet.crop((mx * 8, my * 8, mx * 8 + 32, my * 8 + 16)).tobytes()
                        eye_open = sheet.crop((96, 48, 128, 64)).tobytes()
                        eye_closed = sheet.crop((96, 64, 128, 80)).tobytes()
                        mouth_closed = sheet.crop((0, 80, 32, 96)).tobytes()
                        mouth_open = sheet.crop((32, 80, 64, 96)).tobytes()
                        mouth_half = sheet.crop((64, 80, 96, 96)).tobytes()
                        minimug = sheet.crop((96, 16, 128, 48)).tobytes()
                        self.assertEqual(meta["frames"].get("mouthHalf"), [64, 80, 32, 16])
                        self.assertEqual(mouth_closed, main_mouth)
                        self.assertNotEqual(mouth_half, mouth_closed)
                        self.assertNotEqual(mouth_open, mouth_closed)
                        self.assertNotEqual(mouth_open, mouth_half)
                        self.assertNotEqual(eye_open, main_eye)
                        self.assertNotEqual(eye_closed, main_eye)
                        self.assertNotEqual(eye_open, eye_closed)

                        # Verify 3-state mouth frames stay strictly aligned to the character's
                        # drawn resting mouth, never clip the 32x16 frame border, and never stamp
                        # harsh outline-black (palette idx 1, lum < 25) rectangles (#612).
                        pal_lums = [
                            0.299 * pal[ci * 3] + 0.587 * pal[ci * 3 + 1] + 0.114 * pal[ci * 3 + 2]
                            for ci in range(16)
                        ]
                        mouth_bboxes = {}
                        mouth_diffs = {}
                        for mouth_label, mouth_patch in (("mouthHalf", mouth_half), ("mouthOpen", mouth_open)):
                            changed = [
                                (px, py)
                                for py in range(16)
                                for px in range(32)
                                if main_mouth[py * 32 + px] != mouth_patch[py * 32 + px]
                            ]
                            diff_px = len(changed)
                            border_diff = sum(
                                1 for px, py in changed if py in (0, 15) or px in (0, 31)
                            )
                            new_outline_black = sum(
                                1
                                for px, py in changed
                                if mouth_patch[py * 32 + px] == 1
                                and main_mouth[py * 32 + px] != 1
                                and pal_lums[1] < 25.0
                            )
                            self.assertTrue(
                                4 <= diff_px <= 24,
                                f"{name} {mouth_label} diff_px={diff_px} outside compact FE8 mouth range [4, 24]",
                            )
                            self.assertEqual(
                                border_diff, 0,
                                f"{name} {mouth_label} clips 32x16 mouth frame border (border_diff={border_diff})",
                            )
                            self.assertEqual(
                                new_outline_black, 0,
                                f"{name} {mouth_label} introduces harsh outline-black pixels (idx=1, count={new_outline_black})",
                            )
                            xs = [px for px, _ in changed]
                            ys = [py for _, py in changed]
                            bbox = (min(xs), min(ys), max(xs), max(ys))
                            self.assertLessEqual(
                                bbox[2] - bbox[0] + 1, 8,
                                f"{name} {mouth_label} mouth bbox too wide: {bbox}",
                            )
                            self.assertLessEqual(
                                bbox[3] - bbox[1] + 1, 4,
                                f"{name} {mouth_label} mouth bbox too tall: {bbox}",
                            )
                            mouth_bboxes[mouth_label] = bbox
                            mouth_diffs[mouth_label] = diff_px
                        self.assertGreaterEqual(mouth_diffs["mouthOpen"], mouth_diffs["mouthHalf"])
                        hb, ob = mouth_bboxes["mouthHalf"], mouth_bboxes["mouthOpen"]
                        self.assertTrue(
                            ob[0] <= hb[0] and ob[1] <= hb[1] and hb[2] <= ob[2] and hb[3] <= ob[3],
                            f"{name} mouthHalf bbox {hb} must nest inside mouthOpen bbox {ob}",
                        )
                        shifted_mouth = sheet.crop(((mx + 1) * 8, my * 8, (mx + 1) * 8 + 32, my * 8 + 16)).tobytes()
                        shifted_mouth_diff = sum(a != b for a, b in zip(shifted_mouth, mouth_open))
                        self.assertGreater(
                            shifted_mouth_diff, 48,
                            f"{name} +1-tile horizontal mouth shift must fail alignment threshold",
                        )

                        # Verify blink frames remain pixel-aligned to main_eye (catching any 1-tile anchor shift).
                        for eye_label, eye_patch in (("eyeOpen", eye_open), ("eyeClosed", eye_closed)):
                            diff_px = sum(a != b for a, b in zip(main_eye, eye_patch))
                            border_diff = sum(
                                1
                                for py in range(16)
                                for px in range(32)
                                if (py in (0, 15) or px in (0, 31))
                                and main_eye[py * 32 + px] != eye_patch[py * 32 + px]
                            )
                            self.assertLessEqual(
                                diff_px, 128,
                                f"{name} {eye_label} misaligned against main_eye (diff={diff_px}/512)",
                            )
                            self.assertLessEqual(
                                border_diff, 8,
                                f"{name} {eye_label} border misaligned against main_eye (border_diff={border_diff})",
                            )
                        shifted_eye = sheet.crop(((ex + 1) * 8, ey * 8, (ex + 1) * 8 + 32, ey * 8 + 16)).tobytes()
                        shifted_diff = sum(a != b for a, b in zip(shifted_eye, eye_closed))
                        self.assertGreater(
                            shifted_diff, 128,
                            f"{name} +1-tile horizontal eye shift must fail alignment threshold",
                        )
                        self.assertTrue(any(px != 0 for px in minimug))
                        self.assertTrue(any(sheet.crop((0, 79, 96, 80)).tobytes()), "bottom row y=79 must be non-empty")
                        for y in range(48):
                            self.assertFalse(any(sheet.crop((0, y, 16, y + 1)).tobytes()))
                            self.assertFalse(any(sheet.crop((80, y, 96, y + 1)).tobytes()))
                        self.assertEqual(_tile_bytes(sheet, 9, 0), b"\x00" * 32)
                        pal_lines = (pdir / f"{name}.pal").read_text(encoding="ascii").splitlines()
                        self.assertEqual(pal_lines[:3], ["JASC-PAL", "0100", "16"])
                        parsed_pal = [int(v) for line in pal_lines[3:] for v in line.split()]
                        self.assertEqual(parsed_pal, pal)
                        gdir = out_dir / "portraits" / asset_id
                        self.assertEqual((gdir / "main.4bpp").stat().st_size, 3840)
                        self.assertEqual((gdir / "minimug.4bpp").stat().st_size, 512)
                        self.assertEqual((gdir / "eyes.4bpp").stat().st_size, 512)
                        mouth_bin = (gdir / "mouth.4bpp").read_bytes()
                        self.assertEqual(len(mouth_bin), 1536)
                        expected_open = b"".join(
                            _tile_bytes(sheet, 4 + dx, 10 + dy) for dy in range(2) for dx in range(4)
                        )
                        expected_half = b"".join(
                            _tile_bytes(sheet, 8 + dx, 10 + dy) for dy in range(2) for dx in range(4)
                        )
                        expected_closed = b"".join(
                            _tile_bytes(sheet, 0 + dx, 10 + dy) for dy in range(2) for dx in range(4)
                        )
                        self.assertEqual(
                            mouth_bin,
                            (expected_open + expected_half + expected_closed) * 2,
                            f"{name} mouth.4bpp must pack (open + half + closed) * 2",
                        )
                        self.assertEqual((gdir / "palette.agbpal").stat().st_size, 32)
                        self.assertGreater((gdir / "minimug.4bpp.lz").stat().st_size, 4)
                        decomp = _lz77_decompress((gdir / "tileset.4bpp.lz").read_bytes())
                        self.assertEqual(len(decomp), 4096)
                        # Verify BG 80x72 TSA region (cols 1..10, rows 0..8 of 96x80)
                        for ty in range(9):
                            for tx in range(10):
                                idx = tsa_rows[ty][tx]
                                self.assertEqual(
                                    decomp[idx * 32:(idx + 1) * 32],
                                    _tile_bytes(sheet, tx + 1, ty),
                                    f"{name} tile ({tx + 1},{ty}) -> 0x{idx:02X}",
                                )
                        # Verify dialogue row 9 (y=72..79) & outer shoulders (cols 0, 11) are packed
                        for tx in range(4):
                            self.assertEqual(decomp[(0x30 + tx) * 32:(0x31 + tx) * 32], _tile_bytes(sheet, tx + 2, 9))
                            self.assertEqual(decomp[(0x70 + tx) * 32:(0x71 + tx) * 32], _tile_bytes(sheet, tx + 6, 9))
                        for r_idx, src_row in enumerate((6, 7, 8, 9)):
                            self.assertEqual(decomp[(r_idx * 32 + 0x14) * 32:(r_idx * 32 + 0x15) * 32], _tile_bytes(sheet, 0, src_row))
                            self.assertEqual(decomp[(r_idx * 32 + 0x17) * 32:(r_idx * 32 + 0x18) * 32], _tile_bytes(sheet, 11, src_row))
                        for dy in range(2):
                            for dx in range(4):
                                eo_idx = dy * 32 + 0x18 + dx
                                ec_idx = (dy + 2) * 32 + 0x18 + dx
                                m_idx = dy * 32 + 0x1C + dx
                                self.assertEqual(
                                    decomp[eo_idx * 32:(eo_idx + 1) * 32],
                                    _tile_bytes(sheet, 12 + dx, 6 + dy),
                                )
                                self.assertEqual(
                                    decomp[ec_idx * 32:(ec_idx + 1) * 32],
                                    _tile_bytes(sheet, 12 + dx, 8 + dy),
                                )
                                # 0x1C..0x1F and 0x3C..0x3F hold resting mouthClosed for BG PutFace80x72_*
                                # and remain dedicated slots for OBJ FaceMouth_Loop runtime DMA.
                                self.assertEqual(
                                    decomp[m_idx * 32:(m_idx + 1) * 32],
                                    _tile_bytes(sheet, dx, 10 + dy),
                                )
                    self.assertIn(f"portrait_{symbol}_tileset", portrait_inc)
                    self.assertIn(f"portrait_{symbol}_mouth", portrait_inc)
                    self.assertIn(f"portrait_{symbol}_tileset", portrait_hdr)

            # Verify generic enemy Class Cards (portrait == 0), CH-04 villager portraits, and zero [FID_Vendor] (#566).
            chars_doc = json.loads((ROOT / "examples/restoration-of-grado/data/characters.json").read_text(encoding="utf-8"))
            by_id = {c["character"]: c for c in chars_doc["characters"] if "character" in c}
            by_cid = {c["characterId"]: c for c in chars_doc["characters"] if "characterId" in c}
            self.assertEqual(by_id["CHARACTER_BANDIT_CH5"]["portrait"], 0)
            self.assertEqual(by_cid[0x67]["portrait"], 0)
            self.assertEqual(by_id["CHARACTER_KLIMT"]["portrait"], 96)
            self.assertEqual(by_id["CHARACTER_DARA"]["portrait"], 90)
            self.assertEqual(by_id["CHARACTER_ISMAIRE"]["portrait"], 97)
            self.assertEqual(by_id["CHARACTER_HAYDEN"]["portrait"], 93)
            for loc in ("en", "ja", "zh-Hans"):
                cat_txt = (ROOT / f"examples/restoration-of-grado/text/catalog.{loc}.json").read_text(encoding="utf-8")
                self.assertNotIn("[FID_Vendor]", cat_txt)

            # Negative control: default assets/manifest.json omits all portrait_Grado* symbols.
            default_out = Path(directory) / "default_out/generated/assets"
            default_gen = subprocess.run(
                [
                    sys.executable, "-B", "-m", "scripts.assets",
                    "--manifest", str(ROOT / "assets/manifest.json"),
                    "--out-dir", str(default_out), "--item-id-cap", "0xCD", "generate",
                ],
                cwd=ROOT, capture_output=True, text=True, timeout=60,
            )
            self.assertEqual(default_gen.returncode, 0, default_gen.stdout + default_gen.stderr)
            self.assertNotIn("portrait_Grado", (default_out / "portrait_data.inc").read_text(encoding="utf-8"))
            self.assertNotIn("portrait_Grado", (default_out / "portrait_components.h").read_text(encoding="utf-8"))

    def test_static_carriers_use_existing_tsa_and_palette_consumers(self):
        carriers = {
            "graphics/bg/grado_imperial_tomb.png": 6,
            "graphics/bg/grado_council_hall.png": 6,
            "graphics/bg/grado_lyon_library.png": 6,
            "graphics/bg/grado_white_tents.png": 6,
            "graphics/bg/grado_winter_road.png": 6,
            "graphics/bg/grado_phantom_rift.png": 6,
            "graphics/cg/grado_funeral_omen.png": 6,
            "graphics/cg/grado_title.png": 6,
            "graphics/cg/grado_council_decree.png": 6,
            "graphics/cg/grado_lyon_letters.png": 6,
            "graphics/cg/grado_phantom_city.png": 6,
            "graphics/cg/grado_dream_sealed.png": 6,
        }
        (ROOT / "build").mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="grado-static-carriers-", dir=ROOT / "build") as directory:
            output = Path(directory)
            unsupported = subprocess.run(
                [
                    sys.executable, "-B", str(ASSETS / "static/derive_visuals.py"), "derive",
                    str(ROOT / "graphics/bg/grado_imperial_tomb.png"),
                    str(output / "unsupported.png"), "--banks", "9",
                ],
                cwd=ROOT, capture_output=True, text=True, timeout=30,
            )
            self.assertNotEqual(unsupported.returncode, 0)
            for filename, bank_limit in carriers.items():
                with self.subTest(filename=filename):
                    source = ROOT / filename
                    image = Image.open(source)
                    self.assertEqual(image.mode, "P")
                    self.assertEqual(image.size, (240, 160))
                    self.assertLessEqual(image.getextrema()[1] // 16 + 1, bank_limit)
                    self.assertTrue(all(pixel & 15 for pixel in image.tobytes()))
                    raw = output / (source.stem + ".feimg2.bin")
                    tsa = output / (source.stem + ".fetsa2.bin")
                    converted = subprocess.run(
                        [
                            sys.executable, "-B", str(ROOT / "scripts/gfxtools/tsa_generator.py"),
                            str(source), str(raw), str(tsa),
                        ],
                        cwd=ROOT, capture_output=True, text=True, timeout=30,
                    )
                    self.assertEqual(converted.returncode, 0, converted.stdout + converted.stderr)
                    self.assertLessEqual(len(raw.read_bytes()), 10 * 0x800)
                    tilemap = tsa.read_bytes()
                    self.assertEqual(tilemap[:2], bytes((29, 19)))
                    self.assertEqual(len(tilemap), 2 + 30 * 20 * 2)
                    banks = {
                        (int.from_bytes(tilemap[offset:offset + 2], "little") >> 12) & 15
                        for offset in range(2, len(tilemap), 2)
                    }
                    self.assertLessEqual(max(banks) + 1, bank_limit)
                    tiles = raw.read_bytes()
                    for offset in range(2, len(tilemap), 2):
                        tile = int.from_bytes(tilemap[offset:offset + 2], "little") & 0x3FF
                        pixels = tiles[tile * 32:(tile + 1) * 32]
                        self.assertEqual(len(pixels), 32)
                        self.assertTrue(all(value & 15 and value >> 4 for value in pixels))
                    if source.parent.name == "cg":
                        split = subprocess.run(
                            [
                                sys.executable, "-B",
                                str(ASSETS / "static/derive_visuals.py"), "split-cg",
                                str(raw), str(output / (source.stem + "_part")),
                            ],
                            cwd=ROOT, capture_output=True, text=True, timeout=30,
                        )
                        self.assertEqual(split.returncode, 0, split.stdout + split.stderr)
                        parts = [
                            (output / f"{source.stem}_part_{part}.bin").read_bytes()
                            for part in range(10)
                        ]
                        self.assertTrue(all(len(part) == 0x800 for part in parts))
                        self.assertEqual(b"".join(parts)[:len(raw.read_bytes())], raw.read_bytes())

    def test_derivation_reserves_transparent_index_in_every_bank(self):
        with tempfile.TemporaryDirectory(prefix="grado-opaque-") as directory:
            output = Path(directory)
            source = output / "source.png"
            image = Image.new("RGB", (240, 160))
            image.putdata([
                (x % 256, y % 256, (x + y) % 256)
                for y in range(160) for x in range(240)
            ])
            image.save(source)
            for mode in ("strip", "tile-cluster"):
                for banks in (6, 8):
                    with self.subTest(mode=mode, banks=banks):
                        target = output / f"{mode}-banks-{banks}.png"
                        result = subprocess.run(
                            [sys.executable, "-B", str(ASSETS / "static/derive_visuals.py"),
                             "derive", str(source), str(target), "--banks", str(banks), "--mode", mode],
                            cwd=ROOT, capture_output=True, text=True, timeout=30,
                        )
                        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                        with Image.open(target) as derived:
                            pixels = derived.tobytes()
                            pal = derived.getpalette()[:banks * 16 * 3]
                        self.assertEqual({value // 16 for value in pixels}, set(range(banks)))
                        self.assertTrue(all(value & 15 for value in pixels))
                        if mode == "tile-cluster":
                            self.assertTrue(all(c % 8 == 0 for c in pal))
            # Low-color / flat-letterboxed regression: tile-cluster must not crash when clusters have < 15 colors
            # and must keep all 6 banks populated with opaque RGB555 indices.
            low_color = output / "low-color.png"
            lc_img = Image.new("RGB", (240, 160), (0, 0, 0))
            for y in range(40, 120):
                for x in range(240):
                    lc_img.putpixel((x, y), (64, 96, 128) if x < 120 else (160, 128, 96))
            lc_img.save(low_color)
            lc_out = output / "low-color-out.png"
            lc_res = subprocess.run(
                [sys.executable, "-B", str(ASSETS / "static/derive_visuals.py"),
                 "derive", str(low_color), str(lc_out), "--banks", "6", "--mode", "tile-cluster"],
                cwd=ROOT, capture_output=True, text=True, timeout=30,
            )
            self.assertEqual(lc_res.returncode, 0, lc_res.stdout + lc_res.stderr)
            with Image.open(lc_out) as lc_derived:
                lc_pixels = lc_derived.tobytes()
                lc_pal = lc_derived.getpalette()[: 6 * 16 * 3]
            self.assertEqual({value // 16 for value in lc_pixels}, set(range(6)))
            self.assertTrue(all(value & 15 for value in lc_pixels))
            self.assertTrue(all(c % 8 == 0 for c in lc_pal))

    def test_generated_cg_partitions_are_ignored_and_owned_by_both_clean_targets(self):
        partitions = {
            f"graphics/cg/{carrier}_part_{index}.bin"
            for carrier in (
                "grado_funeral_omen", "grado_title",
                "grado_council_decree", "grado_lyon_letters",
                "grado_phantom_city", "grado_dream_sealed",
            )
            for index in range(10)
        }
        ignored = subprocess.run(
            ["git", "check-ignore", "--stdin"], input="\n".join(sorted(partitions)) + "\n",
            cwd=ROOT, capture_output=True, text=True, timeout=30,
        )
        self.assertEqual(set(ignored.stdout.splitlines()), partitions, ignored.stderr)
        for target in ("clean", "clean_fast"):
            with self.subTest(target=target):
                result = subprocess.run(
                    ["make", "--no-print-directory", "-n", target, "NODEP=1"],
                    cwd=ROOT, capture_output=True, text=True, timeout=60,
                )
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                removals = set()
                for line in result.stdout.splitlines():
                    words = shlex.split(line)
                    if words and words[0] == "rm":
                        removals.update(words[1:])
                self.assertTrue(partitions <= removals, partitions - removals)

    def test_carrier_rules_retain_png_input_with_native_sibling_ordering(self):
        for prefix in (
            "graphics/bg/grado_imperial_tomb", "graphics/bg/grado_council_hall",
            "graphics/bg/grado_lyon_library", "graphics/bg/grado_white_tents",
            "graphics/bg/grado_winter_road", "graphics/bg/grado_phantom_rift",
            "graphics/cg/grado_funeral_omen", "graphics/cg/grado_title",
            "graphics/cg/grado_council_decree", "graphics/cg/grado_lyon_letters",
            "graphics/cg/grado_phantom_city", "graphics/cg/grado_dream_sealed",
        ):
            for changed in (
                prefix + ".png", "scripts/gfxtools/tsa_generator.py", "scripts/gfxtools/tsa2.py",
            ):
                with self.subTest(prefix=prefix, changed=changed):
                    result = subprocess.run(
                        ["make", "--no-print-directory", "-n", "-W", changed,
                         "--eval", f"{prefix}.fetsa2.bin: {prefix}.feimg2.bin",
                         prefix + ".feimg2.bin", "FE8_PROJECT=restoration-of-grado",
                         "FE8_PROJECT_PROFILE=primary", "MODERN_CONFIG=release"],
                        cwd=ROOT, capture_output=True, text=True, timeout=60,
                    )
                    self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                    commands = [
                        shlex.split(line) for line in result.stdout.splitlines()
                        if line.startswith("scripts/gfxtools/tsa_generator.py ")
                    ]
                    self.assertEqual(commands, [[
                        "scripts/gfxtools/tsa_generator.py", prefix + ".png",
                        prefix + ".feimg2.bin", prefix + ".fetsa2.bin",
                    ]])

    def test_splitter_changes_invalidate_both_partition_families(self):
        with tempfile.TemporaryDirectory(prefix="grado-partition-make-") as directory:
            work = Path(directory)
            script = Path("examples/restoration-of-grado/assets/static/derive_visuals.py")
            (work / script).parent.mkdir(parents=True)
            shutil.copyfile(ROOT / script, work / script)
            (work / "graphics/cg").mkdir(parents=True)
            for carrier in (
                "grado_funeral_omen", "grado_title",
                "grado_council_decree", "grado_lyon_letters",
                "grado_phantom_city", "grado_dream_sealed",
            ):
                with self.subTest(carrier=carrier):
                    raw = f"graphics/cg/{carrier}.feimg2.bin"
                    prefix = f"graphics/cg/{carrier}_part"
                    data = bytes(range(256)) * 10
                    (work / raw).write_bytes(data)
                    command = [
                        "make", "--no-print-directory", "-f", str(ROOT / "graphics_file_rules.mk"),
                        "-o", raw, prefix + "_0.bin",
                    ]
                    built = subprocess.run(
                        command, cwd=work, capture_output=True, text=True, timeout=30,
                    )
                    self.assertEqual(built.returncode, 0, built.stdout + built.stderr)
                    self.assertEqual(
                        b"".join((work / f"{prefix}_{part}.bin").read_bytes() for part in range(10)),
                        data + bytes(10 * 0x800 - len(data)),
                    )
                    fresh = subprocess.run(
                        [*command, "-q"], cwd=work, capture_output=True, text=True, timeout=30,
                    )
                    self.assertEqual(fresh.returncode, 0, fresh.stdout + fresh.stderr)
                    stale = subprocess.run(
                        [*command, "-n", "-W", str(script)],
                        cwd=work, capture_output=True, text=True, timeout=30,
                    )
                    self.assertEqual(stale.returncode, 0, stale.stdout + stale.stderr)
                    commands = [
                        shlex.split(line) for line in stale.stdout.splitlines()
                        if line.startswith("python3 -B ")
                    ]
                    self.assertEqual(commands, [[
                        "python3", "-B", str(script), "split-cg", raw, prefix,
                    ]])

    def test_map_derivatives_produce_native_configuration_indices(self):
        samples = {
            "CH00": ((0, 0, 1704), (2, 4, 1996), (4, 3, 2492), (14, 5, 2876), (12, 1, 1808)),
            "CH02": ((0, 0, 2604), (7, 10, 2904), (4, 9, 3280), (14, 1, 2492), (7, 4, 3280)),
        }
        (ROOT / "build").mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="grado-native-maps-", dir=ROOT / "build") as directory:
            output = Path(directory) / "generated/assets"
            generated = subprocess.run(
                [
                    sys.executable, "-B", "-m", "scripts.assets",
                    "--manifest", str(ASSETS / "manifest.json"),
                    "--out-dir", str(output), "--item-id-cap", "0xCD", "generate",
                ],
                cwd=ROOT, capture_output=True, text=True, timeout=30,
            )
            self.assertEqual(generated.returncode, 0, generated.stdout + generated.stderr)
            sources = {
                "CH00": ROOT / "graphics/map/layout/grado/CH00.mar",
                "CH02": output / "tmx/CH2_MAIN_MAP.mar",
            }
            for chapter, source in sources.items():
                with self.subTest(chapter=chapter):
                    binary = Path(directory) / f"{chapter}.bin"
                    converted = subprocess.run(
                        [sys.executable, "-B", str(ROOT / "scripts/mar_to_map.py"),
                         str(source), str(binary)],
                        cwd=ROOT, capture_output=True, text=True, timeout=30,
                    )
                    self.assertEqual(converted.returncode, 0, converted.stdout + converted.stderr)
                    native = binary.read_bytes()
                    self.assertEqual(native[:2], bytes((16, 12)))
                    self.assertEqual(len(native), 386)
                    self.assertTrue(all(
                        int.from_bytes(native[index:index + 2], "little") % 4 == 0
                        for index in range(2, len(native), 2)
                    ))
                    for x, y, expected in samples[chapter]:
                        offset = 2 + 2 * (16 * y + x)
                        self.assertEqual(int.from_bytes(native[offset:offset + 2], "little"), expected)
            for manifest, size, first_tile in (
                (ROOT / "assets/manifest.json", 15, 520),
                (ASSETS / "manifest.json", 16, 2604),
            ):
                with self.subTest(manifest=manifest):
                    regenerated = subprocess.run(
                        [
                            sys.executable, "-B", "-m", "scripts.assets",
                            "--manifest", str(manifest), "--out-dir", str(output),
                            "--item-id-cap", "0xCD", "generate",
                        ],
                        cwd=ROOT, capture_output=True, text=True, timeout=30,
                    )
                    self.assertEqual(regenerated.returncode, 0, regenerated.stdout + regenerated.stderr)
                    converted = subprocess.run(
                        [sys.executable, "-B", str(ROOT / "scripts/mar_to_map.py"),
                         str(output / "tmx/CH2_MAIN_MAP.mar"), str(Path(directory) / "selected.bin")],
                        cwd=ROOT, capture_output=True, text=True, timeout=30,
                    )
                    self.assertEqual(converted.returncode, 0, converted.stdout + converted.stderr)
                    native = (Path(directory) / "selected.bin").read_bytes()
                    self.assertEqual(native[:2], bytes((size, size if size == 15 else 12)))
                    self.assertEqual(int.from_bytes(native[2:4], "little"), first_tile)

    def test_odo_skin_palette_is_warm_peach_and_synced_with_opanim(self):
        """TC-GRADO-ODO-SKIN-001: Odo's skin uses a dedicated warm FE8 peach ramp
        disjoint from his metallic gold armor trim and synced with OpAnimFaceOdo."""
        odo_dir = ROOT / "graphics/portraits/grado/odo"
        op_dir = ROOT / "graphics/op_anim/grado"

        def parse_jasc(path: Path) -> list[tuple[int, int, int]]:
            lines = path.read_text(encoding="ascii").splitlines()
            self.assertEqual(lines[:3], ["JASC-PAL", "0100", "16"])
            return [tuple(int(v) for v in line.split()) for line in lines[3:19]]

        odo_pal = parse_jasc(odo_dir / "odo.pal")
        op_pal = parse_jasc(op_dir / "OpAnimFaceOdo.pal")
        # Entries 1..15 are identical GBA RGB555 colors (every channel 8-aligned).
        self.assertEqual(odo_pal[1:], op_pal[1:])
        for idx in range(1, 16):
            self.assertTrue(all(ch % 8 == 0 for ch in odo_pal[idx]), f"non-RGB555 entry {idx}: {odo_pal[idx]}")

        # Dedicated warm FE8 peach skin ramp (13=light, 10=midtone, 9=shadow)
        # strictly distinct from yellow-gold armor trim (14=bright gold, 12=mid gold, 8=dark gold).
        skin_light = odo_pal[13]
        skin_mid = odo_pal[10]
        skin_shadow = odo_pal[9]
        gold_bright = odo_pal[14]
        gold_mid = odo_pal[12]
        gold_shadow = odo_pal[8]

        self.assertEqual(skin_light, (248, 208, 152))
        self.assertEqual(skin_mid, (232, 168, 112))
        self.assertEqual(skin_shadow, (192, 120, 72))
        self.assertEqual(gold_bright, (248, 224, 96))
        self.assertEqual(gold_mid, (200, 176, 88))
        self.assertEqual(gold_shadow, (152, 128, 80))

        with Image.open(odo_dir / "odo.png") as odo, Image.open(op_dir / "OpAnimFaceOdo.png") as op:
            self.assertEqual(odo.mode, "P")
            self.assertEqual(op.mode, "P")
            odo_png_pal = [tuple(odo.getpalette()[i:i + 3]) for i in range(0, 48, 3)]
            op_png_pal = [tuple(op.getpalette()[i:i + 3]) for i in range(0, 48, 3)]
            self.assertEqual(odo_png_pal, odo_pal)
            self.assertEqual(op_png_pal, op_pal)

            # Face, neck, chibi face, blink frames, and mouth frames must use warm skin
            # indices (13, 10, 9) and never leak gold armor trim indices (8, 12, 14).
            skin_boxes = (
                ("main_face", (28, 18, 52, 44)),
                ("main_neck", (33, 50, 39, 57)),
                ("chibi_face", (102, 26, 113, 41)),
                ("eye_open", (108, 50, 126, 62)),
                ("eye_closed", (108, 66, 126, 78)),
                ("mouth_closed", (12, 82, 30, 93)),
                ("mouth_open", (44, 82, 62, 93)),
                ("mouth_half", (76, 82, 94, 93)),
            )
            for label, (x0, y0, x1, y1) in skin_boxes:
                vals = [odo.getpixel((x, y)) for y in range(y0, y1) for x in range(x0, x1)]
                self.assertIn(13, vals, f"{label} missing warm skin light index 13")
                self.assertIn(10, vals, f"{label} missing warm skin midtone index 10")
                self.assertIn(9, vals, f"{label} missing warm skin shadow index 9")
                self.assertNotIn(14, vals, f"{label} leaked yellow gold index 14 onto skin")
                self.assertNotIn(12, vals, f"{label} leaked mustard gold index 12 onto skin")
                self.assertNotIn(8, vals, f"{label} leaked olive gold shadow index 8 onto skin")

            # Armor gold trim regions must keep metallic gold indices (8, 12, 14) and zero skin light (13).
            armor_gold_boxes = (
                ("gorget_trim", (32, 59, 46, 69)),
                ("right_pauldron_trim", (66, 66, 78, 78)),
            )
            for label, (x0, y0, x1, y1) in armor_gold_boxes:
                vals = [odo.getpixel((x, y)) for y in range(y0, y1) for x in range(x0, x1)]
                self.assertIn(14, vals, f"{label} lost bright gold index 14")
                self.assertIn(12, vals, f"{label} lost mid gold index 12")
                self.assertIn(8, vals, f"{label} lost dark gold shadow index 8")
                self.assertNotIn(13, vals, f"{label} leaked skin light index 13 onto armor trim")

            # Full bidirectional 64x120 OpAnimFaceOdo parity against odo.png:
            # 1) Top 64x64: columns x < 16 are clipped outside the OAM window (0);
            #    columns 16..63 match odo.png shifted by dx=-6, dy=0 identically.
            top_nonzero = 0
            for y in range(64):
                for x in range(64):
                    expected = 0 if x < 16 else odo.getpixel((x - 6, y))
                    actual = op.getpixel((x, y))
                    self.assertEqual(
                        actual,
                        expected,
                        f"OpAnimFaceOdo top mismatch at ({x},{y}): got {actual}, expected {expected}",
                    )
                    if actual != 0:
                        top_nonzero += 1
            self.assertGreater(top_nonzero, 2000)

            # 2) Lower 64x56 (y=64..119, 56 8x8 OAM tiles): every active tile
            #    matches its exact 8x8 source tile in odo.png and every unused tile is 0.
            lower_tile_map = {
                (4, 8): (58, 8),
                (0, 9): (58, 16), (4, 9): (58, 24),
                (0, 10): (58, 32), (4, 10): (58, 40), (5, 10): (66, 40),
                (0, 11): (58, 48), (1, 11): (66, 48), (4, 11): (58, 56), (5, 11): (66, 56),
                (2, 12): (10, 64), (3, 12): (18, 64), (6, 12): (10, 72), (7, 12): (18, 72),
                (0, 13): (26, 64), (1, 13): (34, 64), (2, 13): (42, 64), (3, 13): (50, 64),
                (4, 13): (26, 72), (5, 13): (34, 72), (6, 13): (42, 72), (7, 13): (50, 72),
                (0, 14): (58, 64), (1, 14): (66, 64), (4, 14): (58, 72), (5, 14): (66, 72),
            }
            lower_nonzero = 0
            for ty in range(8, 15):
                for tx in range(8):
                    src = lower_tile_map.get((tx, ty))
                    for py in range(8):
                        for px in range(8):
                            actual = op.getpixel((tx * 8 + px, ty * 8 + py))
                            expected = 0 if src is None else odo.getpixel((src[0] + px, src[1] + py))
                            self.assertEqual(
                                actual,
                                expected,
                                f"OpAnimFaceOdo lower tile ({tx},{ty}) mismatch at ({px},{py})",
                            )
                            if actual != 0:
                                lower_nonzero += 1
            self.assertGreater(lower_nonzero, 1000)

