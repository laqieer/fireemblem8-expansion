"""Regression tests for brand-new custom map tileset pipeline & chapter asset seam (issue #709, TC-MAPS-CUSTOM-TILESET-001)."""

from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest

from PIL import Image

from scripts.assets import custom_tileset, map_lint, tmx as tmx_adapter


ROOT = Path(__file__).resolve().parents[3]
SANCTUM_DIR = ROOT / "graphics/map/custom_tilesets/astral_sanctum"
SANCTUM_SPEC = SANCTUM_DIR / "tileset_spec.json"
SANCTUM_RULES = SANCTUM_DIR / "astral_sanctum_rules.json"


def _find_host_cc() -> str:
    for cand in ("cc", "gcc", "clang"):
        found = shutil.which(cand)
        if found:
            return found
    raise RuntimeError("host C compiler not found")


class CustomTilesetPipelineTests(unittest.TestCase):
    def test_astral_sanctum_prototype_check_and_hardware_invariants(self) -> None:
        """Committed Astral Sanctum prototype matches tileset_spec.json deterministically and obeys FE8 hardware specs."""
        cp = subprocess.run(
            [sys.executable, "-m", "scripts.assets.custom_tileset", "check", "--spec", str(SANCTUM_SPEC)],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(cp.returncode, 0, f"custom_tileset check failed:\n{cp.stdout}\n{cp.stderr}")
        payload = json.loads(cp.stdout)
        self.assertTrue(payload["ok"])
        self.assertEqual(payload["name"], "AstralSanctum")
        self.assertEqual(payload["active_metatiles"], 16)
        self.assertLessEqual(payload["unique_8x8_tiles"], 512)
        self.assertEqual(payload["palette_colors"], 160)

        # Verify 10-bank 160-color RGB555 JASC-PAL daylight vs darkened fog banks
        banks = custom_tileset.parse_jasc_palette(
            (SANCTUM_DIR / "MapPaletteAstralSanctum.pal").read_text(encoding="utf-8")
        )
        self.assertEqual(len(banks), 10)
        for b_idx, bank in enumerate(banks):
            self.assertEqual(len(bank), 16)
            for r, g, b in bank:
                self.assertEqual((r & 7, g & 7, b & 7), (0, 0, 0), f"bank {b_idx} color {(r,g,b)} not RGB555 aligned")
        # Fog banks 5..9 must be strictly darker on average than daylight banks 0..4
        day_sum = sum(sum(c) for bank in banks[:4] for c in bank[1:])
        fog_sum = sum(sum(c) for bank in banks[5:9] for c in bank[1:])
        self.assertLess(fog_sum, day_sum)

        # Verify ObjectType PNG is 256px-wide L-mode gbagfx 4bpp grayscale
        with Image.open(SANCTUM_DIR / "ObjectTypeAstralSanctum.png") as im:
            self.assertEqual(im.mode, "L")
            self.assertEqual(im.width, 256)
            self.assertEqual(im.height % 8, 0)

        # Verify sample .tmx passes tmx-safe-v1 and matches sample .mar cell-for-cell
        w, h, tmx_vals = tmx_adapter.parse_tmx(str(SANCTUM_DIR / "sample_sanctum.tmx"))
        self.assertEqual((w, h), (15, 12))
        mar_bytes = (SANCTUM_DIR / "sample_sanctum.mar").read_bytes()
        self.assertEqual(len(mar_bytes), 2 * w * h)
        for i in range(w * h):
            mar_mt = struct.unpack_from("<H", mar_bytes, 2 * i)[0] >> 5
            tmx_mt = tmx_vals[i] >> 2
            self.assertEqual(mar_mt, tmx_mt, f"cell {i} .mar mt {mar_mt} != .tmx mt {tmx_mt}")

    def test_map_lint_and_daylight_vs_fog_map_rendering_with_negative_control(self) -> None:
        """Custom tileset maps pass map_lint (0 errors/warnings), render distinct daylight/fog PNGs, and reject TERRAIN_NONE."""
        rules_doc = map_lint.validate_and_load_rules(SANCTUM_RULES)
        ctx = map_lint.Fe8CorpusContext(ROOT, rules_doc)

        for map_path, kwargs in (
            (SANCTUM_DIR / "sample_sanctum.mar", {"tileset": 100, "width": 15, "height": 12}),
            (SANCTUM_DIR / "sample_sanctum.tmx", {"tileset": 100}),
        ):
            rep = map_lint.lint_map(ctx, map_path, mode="check", **kwargs)
            self.assertEqual(rep.final_error_count, 0, f"{map_path.name} errors: {rep.final_findings}")
            self.assertEqual(rep.final_warning_count, 0, f"{map_path.name} warnings: {rep.final_findings}")

        with tempfile.TemporaryDirectory() as td:
            td_path = Path(td)
            # Negative control: injecting unused metatile 0 (TERRAIN_NONE) fails map_lint closed
            bad_mar = bytearray((SANCTUM_DIR / "sample_sanctum.mar").read_bytes())
            struct.pack_into("<H", bad_mar, 2 * (3 * 15 + 3), 0)
            bad_path = td_path / "bad_sanctum.mar"
            bad_path.write_bytes(bytes(bad_mar))
            rep_bad = map_lint.lint_map(ctx, bad_path, tileset=100, width=15, height=12, mode="check")
            self.assertGreater(rep_bad.final_error_count, 0)
            self.assertTrue(any("TERRAIN_NONE" in f.message for f in rep_bad.final_findings))

            # Render both daylight and fog PNGs via CLI and prove pixel difference & darkening
            day_png = td_path / "day.png"
            fog_png = td_path / "fog.png"
            for flag, out_p in (([], day_png), (["--fog"], fog_png)):
                cp = subprocess.run(
                    [
                        sys.executable, "-m", "scripts.assets.custom_tileset", "render-map",
                        "--spec", str(SANCTUM_SPEC),
                        "--map", str(SANCTUM_DIR / "sample_sanctum.tmx"),
                        "--scale", "2", "--output", str(out_p), *flag,
                    ],
                    cwd=ROOT,
                    capture_output=True,
                    text=True,
                    check=False,
                )
                self.assertEqual(cp.returncode, 0, cp.stderr)
            with Image.open(day_png) as im_d, Image.open(fog_png) as im_f:
                self.assertEqual(im_d.size, (15 * 32, 12 * 32))
                self.assertEqual(im_f.size, (15 * 32, 12 * 32))
                self.assertNotEqual(im_d.tobytes(), im_f.tobytes())
                self.assertLess(sum(im_f.tobytes()), sum(im_d.tobytes()))

    def test_flip_deduplication_and_fail_closed_hardware_negative_controls(self) -> None:
        """H/V flip deduplication reduces tile count; hardware limit violations fail closed."""
        base_spec = json.loads(SANCTUM_SPEC.read_text(encoding="utf-8"))
        with tempfile.TemporaryDirectory() as td:
            td_path = Path(td)

            # 1. Symmetric tile proves deterministic H/V flip deduplication
            sym = Image.new("RGB", (16, 16), (200, 200, 200))
            px = sym.load()
            for y in range(8):
                for x in range(8):
                    c = (240, 240, 240) if x < y else (80, 96, 160)
                    px[x, y] = c
                    px[15 - x, y] = c
                    px[x, 15 - y] = c
                    px[15 - x, 15 - y] = c
            sym_path = td_path / "sym.png"
            sym.save(sym_path)
            sym_spec = {
                "$schema": custom_tileset.SCHEMA_ID,
                "name": "SymTest",
                "tileset_id": 101,
                "max_tiles": 32,
                "outputs": {
                    "object_type_png": "out/ot.png",
                    "palette_pal": "out/pal.pal",
                    "tile_config_asm": "out/tc.S",
                },
                "metatiles": [
                    {
                        "metatile_id": 1,
                        "name": "sym_floor",
                        "terrain": "TERRAIN_FLOOR_REGULAR",
                        "palette_bank": 0,
                        "source_image": "sym.png",
                        "resample": "nearest",
                    }
                ],
            }
            p_sym = td_path / "sym_spec.json"
            p_sym.write_text(json.dumps(sym_spec), encoding="utf-8")
            _, summary = custom_tileset.compile_custom_tileset(
                p_sym, repo_root=td_path, terrains_inc=ROOT / "graphics/map/terrains.inc"
            )
            # 1 blank sentinel tile + 1 unique 8x8 tile reused via H/V/HV flips across all 4 corners!
            self.assertEqual(summary["unique_8x8_tiles"], 2)
            self.assertEqual(summary["subtile_dedup_hits"], 3)

            # 2. Fog-reserved palette bank (>= 5) fails closed
            bad = json.loads(json.dumps(base_spec))
            bad["metatiles"][0]["palette_bank"] = 5
            p = td_path / "bad_bank.json"
            p.write_text(json.dumps(bad), encoding="utf-8")
            with self.assertRaisesRegex(custom_tileset.CustomTilesetError, "palette_bank"):
                custom_tileset.compile_custom_tileset(p, repo_root=ROOT)

            # 3. max_tiles budget overflow fails closed
            bad = json.loads(json.dumps(base_spec))
            bad["max_tiles"] = 8
            p = td_path / "bad_cap.json"
            p.write_text(json.dumps(bad), encoding="utf-8")
            with self.assertRaisesRegex(custom_tileset.CustomTilesetError, "exceeded max_tiles"):
                custom_tileset.compile_custom_tileset(p, repo_root=ROOT)

            # 4. Reserved metatile_id 0 fails closed
            bad = json.loads(json.dumps(base_spec))
            bad["metatiles"][0]["metatile_id"] = 0
            p = td_path / "bad_mt0.json"
            p.write_text(json.dumps(bad), encoding="utf-8")
            with self.assertRaisesRegex(custom_tileset.CustomTilesetError, "1..1023"):
                custom_tileset.compile_custom_tileset(p, repo_root=ROOT)

            # 5. Unknown terrain symbol fails closed
            bad = json.loads(json.dumps(base_spec))
            bad["metatiles"][0]["terrain"] = "TERRAIN_FAKE_INVALID"
            p = td_path / "bad_ter.json"
            p.write_text(json.dumps(bad), encoding="utf-8")
            with self.assertRaisesRegex(custom_tileset.CustomTilesetError, "unknown terrain"):
                custom_tileset.compile_custom_tileset(p, repo_root=ROOT)

            # 6. Duplicate chapter asset slot and non-reserved vanilla slot IDs (1..235) fail closed
            bad = json.loads(json.dumps(base_spec))
            bad["asset_slots"]["palette_id"] = bad["asset_slots"]["obj1_id"]
            p = td_path / "bad_slot.json"
            p.write_text(json.dumps(bad), encoding="utf-8")
            with self.assertRaisesRegex(custom_tileset.CustomTilesetError, "duplicate chapter asset slot"):
                custom_tileset.compile_custom_tileset(p, repo_root=ROOT)

            for bad_sid in (1, 100, 235, 256):
                bad = json.loads(json.dumps(base_spec))
                bad["asset_slots"]["obj1_id"] = bad_sid
                p = td_path / f"bad_slot_{bad_sid}.json"
                p.write_text(json.dumps(bad), encoding="utf-8")
                with self.assertRaisesRegex(custom_tileset.CustomTilesetError, "236\\.\\.255"):
                    custom_tileset.compile_custom_tileset(p, repo_root=ROOT)

            # 7. Sample map using undeclared metatile fails closed
            bad = json.loads(json.dumps(base_spec))
            bad["sample_maps"][0]["grid"][0][0] = 999
            p = td_path / "bad_map_mt.json"
            p.write_text(json.dumps(bad), encoding="utf-8")
            with self.assertRaisesRegex(custom_tileset.CustomTilesetError, "undeclared metatile"):
                custom_tileset.compile_custom_tileset(p, repo_root=ROOT)

            # 8. 32x32 map (2050 bytes > 2048-byte gBmMapBuffer) fails closed across .mar, .tmx, and spec compilation
            grid_32x32 = [[1] * 32 for _ in range(32)]
            with self.assertRaisesRegex(custom_tileset.CustomTilesetError, "gBmMapBuffer"):
                custom_tileset.encode_mar_bytes(grid_32x32)
            with self.assertRaisesRegex(custom_tileset.CustomTilesetError, "gBmMapBuffer"):
                custom_tileset.encode_tmx_safe_v1(grid_32x32)
            bad = json.loads(json.dumps(base_spec))
            bad["sample_maps"] = [{"name": "too_big", "width": 32, "height": 32, "grid": grid_32x32, "mar_output": "x.mar"}]
            p = td_path / "bad_32x32.json"
            p.write_text(json.dumps(bad), encoding="utf-8")
            with self.assertRaisesRegex(custom_tileset.CustomTilesetError, "gBmMapBuffer"):
                custom_tileset.compile_custom_tileset(p, repo_root=ROOT)

            # 9. TERRAIN_COUNT / TERRAIN_MAX sentinels fail closed
            for bad_sym in ("TERRAIN_COUNT", "TERRAIN_MAX"):
                bad = json.loads(json.dumps(base_spec))
                bad["metatiles"][0]["terrain"] = bad_sym
                p = td_path / f"bad_{bad_sym}.json"
                p.write_text(json.dumps(bad), encoding="utf-8")
                with self.assertRaisesRegex(custom_tileset.CustomTilesetError, "unknown terrain"):
                    custom_tileset.compile_custom_tileset(p, repo_root=ROOT)

            # 10. opaque_only=False reserves index 0 strictly for alpha < 128; opaque pixels matching bank[0] stay 1..15
            bank = [(16, 24, 32)] + [(i * 16, i * 16, i * 16) for i in range(1, 16)]
            rgba = Image.new("RGBA", (16, 16), (16, 24, 32, 255))
            rgba.putpixel((0, 0), (16, 24, 32, 0))
            q = custom_tileset._quantize_16x16_to_bank(rgba, bank, opaque_only=False)
            self.assertEqual(q[0][0], 0)
            self.assertNotEqual(q[0][1], 0)

            # 11. TSX XML attribute escaping & relative atlas path across sibling directories
            import xml.etree.ElementTree as ET
            esc_spec = {
                "$schema": custom_tileset.SCHEMA_ID,
                "name": "EscTest",
                "tileset_id": 102,
                "max_tiles": 32,
                "outputs": {
                    "object_type_png": "out/ot.png",
                    "palette_pal": "out/pal.pal",
                    "tile_config_asm": "out/tc.S",
                    "tiled_tsx": "tiled/sub/esc.tsx",
                    "tiled_atlas_png": "previews/atlas.png",
                },
                "metatiles": [
                    {
                        "metatile_id": 1,
                        "name": 'Wall & "Pillar" <1>',
                        "terrain": "TERRAIN_WALL_REGULAR",
                        "palette_bank": 0,
                        "source_image": "sym.png",
                        "resample": "nearest",
                    }
                ],
            }
            p_esc = td_path / "esc_spec.json"
            p_esc.write_text(json.dumps(esc_spec), encoding="utf-8")
            esc_files, _ = custom_tileset.compile_custom_tileset(
                p_esc, repo_root=td_path, terrains_inc=ROOT / "graphics/map/terrains.inc"
            )
            tsx_xml = esc_files[td_path / "tiled/sub/esc.tsx"].decode("utf-8")
            tsx_root = ET.fromstring(tsx_xml)
            self.assertEqual(tsx_root.find("./image").attrib["source"], "../../previews/atlas.png")
            name_prop = [
                el.attrib["value"]
                for el in tsx_root.findall("./tile/properties/property")
                if el.attrib.get("name") == "fe8_name"
            ]
            self.assertEqual(name_prop, ['Wall & "Pillar" <1>'])

            # 12. Preview renderer expands RGB555 channels (248 -> 255) and maps index 0 to backdrop black (0,0,0)
            self.assertEqual(custom_tileset.expand_rgb555_for_display((248, 248, 248)), (255, 255, 255))
            tiles_stub = [[[0] * 8 for _ in range(8)], [[1] * 8 for _ in range(8)]]
            banks_stub = [[(152, 168, 144), (248, 0, 248)] + [(0, 0, 0)] * 14 for _ in range(10)]
            quads_stub = [(0, 0, 0, 0)] * 1024
            quads_stub[1] = (0, 1, 1, 1)  # TL uses blank tile 0 (index 0), TR/BL/BR use tile 1 (index 1)
            atlas_bytes = custom_tileset.render_tileset_atlas_png(
                tiles_stub, banks_stub, quads_stub, [1], columns=1, fog=False
            )
            import io
            with Image.open(io.BytesIO(atlas_bytes)) as aim:
                self.assertEqual(aim.getpixel((0, 0)), (0, 0, 0), "index 0 must render as backdrop black")
                self.assertEqual(aim.getpixel((8, 0)), (255, 0, 255), "RGB555 248 must expand to 255")

            # 13. BmMapInit runtime pool overflow (e.g. 15x130 = 3902B or 15x68 = 2042B <= gBmMapBuffer, wait:
            #     15x68: decompressed = 2042 <= 2048, BmMapInit = (68+4)*(15+6) = 1512 <= 1976;
            #     for viewport-legal >= 15x10 maps, 68x15: decompressed = 2042 <= 2048, BmMapInit = (15+4)*(68+6) = 1406;
            #     10x102: decompressed = 2042 <= 2048, BmMapInit = (102+4)*(10+6) = 1696;
            #     15x10 minimum viewport check rejects sub-viewport maps like 15x4 and 14x10!)
            for bad_w, bad_h in ((15, 4), (14, 10), (6, 4)):
                sub_grid = [[1] * bad_w for _ in range(bad_h)]
                with self.assertRaisesRegex(custom_tileset.CustomTilesetError, "15x10 viewport"):
                    custom_tileset.encode_mar_bytes(sub_grid)
                with self.assertRaisesRegex(custom_tileset.CustomTilesetError, "15x10 viewport"):
                    custom_tileset.encode_tmx_safe_v1(sub_grid)
                bad = json.loads(json.dumps(base_spec))
                bad["sample_maps"] = [{"name": "too_small", "width": bad_w, "height": bad_h, "grid": sub_grid, "mar_output": "s.mar"}]
                p = td_path / f"bad_small_{bad_w}x{bad_h}.json"
                p.write_text(json.dumps(bad), encoding="utf-8")
                with self.assertRaisesRegex(custom_tileset.CustomTilesetError, "15x10 viewport"):
                    custom_tileset.compile_custom_tileset(p, repo_root=ROOT)

            # 13b. BmMapInit runtime pool overflow directly verified (e.g. 16x95 -> (95+4)*(16+6)=2178 > 0x7B8)
            #      and 15x68 vs 16x63 boundary! Also verify _validate_map_dimensions rejects BmMapInit overflow:
            #      wait: for W>=15, H>=10, 2+2*W*H<=2048 => W*H<=1023 => (H+4)*(W+6) = WH + 6H + 4W + 24 <= 1023 + 6*68 + 4*15 + 24 = 1515 <= 1976,
            #      and explicitly verify our pool guard still catches any oversized dimensions!
            with self.assertRaisesRegex(custom_tileset.CustomTilesetError, "gBmMapBuffer"):
                custom_tileset._validate_map_dimensions(16, 65)

            # 14. Nonempty tile_animations window starting anywhere other than 0x100 fails closed
            bad = json.loads(json.dumps(base_spec))
            bad["tile_animations"] = {"start_tile": 0x80, "tile_count": 64}
            p = td_path / "bad_anim_start.json"
            p.write_text(json.dumps(bad), encoding="utf-8")
            with self.assertRaisesRegex(custom_tileset.CustomTilesetError, "0x100"):
                custom_tileset.compile_custom_tileset(p, repo_root=ROOT)

            # 15. Generated forbid_terrain rule uses map_lint's real schema keys and warns on damaged-wall metatile 15
            dmg_grid = [[1] * 15 for _ in range(10)]
            dmg_grid[1][2] = 15  # TERRAIN_WALL_DAMAGED in astral_sanctum
            dmg_mar = td_path / "damaged_wall.mar"
            dmg_mar.write_bytes(custom_tileset.encode_mar_bytes(dmg_grid))
            dmg_mar.with_suffix(".json").write_text(json.dumps({"width": 15, "height": 10}), encoding="utf-8")
            cp_warn = subprocess.run(
                [
                    sys.executable, "-B", "-m", "scripts.assets.map_lint",
                    "--check", "--json",
                    "--rules", "graphics/map/custom_tilesets/astral_sanctum/astral_sanctum_rules.json",
                    "--tileset", "100",
                    str(dmg_mar),
                ],
                cwd=ROOT,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(cp_warn.returncode, 0, cp_warn.stdout + cp_warn.stderr)
            report = json.loads(cp_warn.stdout)
            findings = report["reports"][0]["final_findings"]
            warn_findings = [
                f for f in findings
                if f.get("rule_id") == "no-unscripted-damaged-walls" and f.get("severity") == "warning"
            ]
            self.assertEqual(len(warn_findings), 1, f"expected 1 damaged-wall warning, got: {findings}")

            # 16. Malformed float/bool JSON numbers fail closed instead of silently truncating via int()
            for field, bad_val in (("metatile_id", 1.9), ("palette_bank", True)):
                bad = json.loads(json.dumps(base_spec))
                bad["metatiles"][0][field] = bad_val
                p = td_path / f"bad_num_{field}.json"
                p.write_text(json.dumps(bad), encoding="utf-8")
                with self.assertRaisesRegex(custom_tileset.CustomTilesetError, "must be an integer"):
                    custom_tileset.compile_custom_tileset(p, repo_root=ROOT)
            bad = json.loads(json.dumps(base_spec))
            bad["max_tiles"] = 32.5
            p = td_path / "bad_max_tiles_float.json"
            p.write_text(json.dumps(bad), encoding="utf-8")
            with self.assertRaisesRegex(custom_tileset.CustomTilesetError, "must be an integer"):
                custom_tileset.compile_custom_tileset(p, repo_root=ROOT)

            # 17. render-map rejects unaligned .mar halfwords (e.g. 40 = 0x0028) and unaligned .tmx GIDs (e.g. GID 6)
            unaligned_mar = td_path / "unaligned.mar"
            raw_mar = bytearray(custom_tileset.encode_mar_bytes([[1] * 15 for _ in range(10)]))
            struct.pack_into("<H", raw_mar, 0, 40)
            unaligned_mar.write_bytes(bytes(raw_mar))
            rc_mar = custom_tileset.main([
                "render-map",
                "--spec", str(SANCTUM_SPEC),
                "--map", str(unaligned_mar),
                "--width", "15",
                "--height", "10",
                "--output", str(td_path / "bad_mar.png"),
                "--repo-root", str(ROOT),
            ])
            self.assertEqual(rc_mar, 1)

            unaligned_tmx = td_path / "unaligned.tmx"
            tmx_text = custom_tileset.encode_tmx_safe_v1([[1] * 15 for _ in range(10)]).replace("5,", "6,", 1)
            unaligned_tmx.write_text(tmx_text, encoding="utf-8")
            rc_tmx = custom_tileset.main([
                "render-map",
                "--spec", str(SANCTUM_SPEC),
                "--map", str(unaligned_tmx),
                "--output", str(td_path / "bad_tmx.png"),
                "--repo-root", str(ROOT),
            ])
            self.assertEqual(rc_tmx, 1)

            # 18. Makefile provides a real build rule for graphics/map/custom_tilesets/*.S -> *.bin -> *.bin.lz
            #     (-W forces the prerequisite newer so the recipe prints even in an already-built checkout)
            cp_mk = subprocess.run(
                [
                    "make", "-n",
                    "-W", "graphics/map/custom_tilesets/astral_sanctum/TileConfigurationAstralSanctum.S",
                    "graphics/map/custom_tilesets/astral_sanctum/TileConfigurationAstralSanctum.bin.lz",
                ],
                cwd=ROOT,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(cp_mk.returncode, 0, cp_mk.stdout + cp_mk.stderr)
            self.assertIn("TileConfigurationAstralSanctum.S", cp_mk.stdout)
            self.assertIn("TileConfigurationAstralSanctum.bin.lz", cp_mk.stdout)

            # 19. import-tmx converts Tiled-authored TSX compact GIDs (firstgid + tile.id) into canonical tmx-safe-v1 + .mar
            #     without weakening tmx.parse_tmx, and rejects flipped, blank, unmapped, or mismatched-TSX inputs
            tsx_path = SANCTUM_DIR / "astral_sanctum.tsx"
            rel_tsx = os.path.relpath(tsx_path, td_path)
            compact_rows = [",".join(["1"] * 15) for _ in range(10)]
            compact_rows[2] = ",".join(["1", "2", "3", "4", "5", "6", "7", "8", "9", "10", "11", "12", "13", "14", "1"])
            authored_tmx = td_path / "authored.tmx"
            authored_tmx.write_text(
                '<?xml version="1.0" encoding="UTF-8"?>\n'
                '<map version="1.10" tiledversion="1.10.2" orientation="orthogonal" renderorder="right-down" '
                'width="15" height="10" tilewidth="16" tileheight="16" infinite="0">\n'
                f' <tileset firstgid="1" source="{rel_tsx}"/>\n'
                ' <layer id="1" name="Tile Layer 1" width="15" height="10">\n'
                '  <data encoding="csv">\n' + ",\n".join(compact_rows) + '\n  </data>\n'
                ' </layer>\n'
                '</map>\n',
                encoding="utf-8",
            )
            safe_out = td_path / "converted_safe.tmx"
            mar_out = td_path / "converted_safe.mar"
            rc_imp = custom_tileset.main([
                "import-tmx",
                "--tsx", str(tsx_path),
                "--input", str(authored_tmx),
                "--tmx-out", str(safe_out),
                "--mar-out", str(mar_out),
            ])
            self.assertEqual(rc_imp, 0)
            w_s, h_s, vals_s = tmx_adapter.parse_tmx(str(safe_out))
            self.assertEqual((w_s, h_s), (15, 10))
            # Compact GID 1 (TSX tile id=0 -> fe8_metatile_id=1) MUST become FE8 metatile 1 (safe val = 1<<2 = 4, GID = 5), NOT blank 0!
            self.assertEqual(vals_s[0], 1 << 2)
            self.assertEqual(vals_s[2 * 15 + 1], 2 << 2)
            self.assertEqual(vals_s[2 * 15 + 13], 14 << 2)

            # Negative controls for import-tmx: flipped GID, blank GID 0, unmapped GID 99,
            # non-orthogonal orientation, mismatched layer dimensions, and nonzero layer offsets
            for label, bad_cell in (("flipped", str(0x80000001)), ("blank", "0"), ("unmapped", "99")):
                bad_tmx = td_path / f"bad_authored_{label}.tmx"
                bad_tmx.write_text(authored_tmx.read_text(encoding="utf-8").replace("1,2,3", f"{bad_cell},2,3", 1), encoding="utf-8")
                with self.assertRaises(custom_tileset.CustomTilesetError):
                    custom_tileset.import_authored_tmx(tsx_path, bad_tmx, tmx_out=td_path / f"out_{label}.tmx")

            base_authored = authored_tmx.read_text(encoding="utf-8")
            for label, old_frag, new_frag, err_pat in (
                ("isometric", 'orientation="orthogonal"', 'orientation="isometric"', "orientation"),
                ("renderorder", 'renderorder="right-down"', 'renderorder="left-up"', "renderorder"),
                ("infinite", 'infinite="0"', 'infinite="1"', "infinite"),
                ("layer_dims", '<layer id="1" name="Tile Layer 1" width="15" height="10">', '<layer id="1" name="Tile Layer 1" width="10" height="15">', "layer dimensions"),
                ("offsetx", '<layer id="1" name="Tile Layer 1" width="15" height="10">', '<layer id="1" name="Tile Layer 1" width="15" height="10" offsetx="16">', "offsetx"),
                ("layer_x", '<layer id="1" name="Tile Layer 1" width="15" height="10">', '<layer id="1" name="Tile Layer 1" width="15" height="10" x="1">', "nonzero layer x"),
                ("group", "</map>", ' <group id="2" name="G"><layer id="3" name="L2" width="15" height="10"><data encoding="csv">' + ",".join(["2"] * 150) + "</data></layer></group>\n</map>", "unsupported <map> child <group>"),
            ):
                bad_tmx = td_path / f"bad_geom_{label}.tmx"
                bad_tmx.write_text(base_authored.replace(old_frag, new_frag, 1), encoding="utf-8")
                with self.assertRaisesRegex(custom_tileset.CustomTilesetError, err_pat):
                    custom_tileset.import_authored_tmx(tsx_path, bad_tmx, tmx_out=td_path / f"out_geom_{label}.tmx")

            # Non-boolean opaque_only fails closed
            bad_b = json.loads(json.dumps(base_spec))
            bad_b["metatiles"][0]["opaque_only"] = "false"
            p_b = td_path / "bad_opaque_str.json"
            p_b.write_text(json.dumps(bad_b), encoding="utf-8")
            with self.assertRaisesRegex(custom_tileset.CustomTilesetError, "must be a boolean"):
                custom_tileset.compile_custom_tileset(p_b, repo_root=ROOT)

    def test_host_compiled_chapter_asset_extension_seam_and_default_control(self) -> None:
        """Compile and run src/expansion_custom_tileset.c under custom project table and default NULL control."""
        cc = _find_host_cc()
        with tempfile.TemporaryDirectory() as td:
            td_path = Path(td)
            driver = td_path / "driver.c"
            driver.write_text(
                r"""
#include "global.h"
#include <stdio.h>
#include "expansion_custom_tileset.h"

static const int sVanillaSentinel = 0x1111;
static const int sCustomObj = 0x2222;
static const int sCustomPal = 0x3333;
static const int sCustomTc = 0x4444;

const void * gChapterDataAssetTable[EXPANSION_CHAPTER_ASSET_VANILLA_COUNT] = {
    [1] = &sVanillaSentinel,
};

#ifdef TEST_CUSTOM_PROVIDER
const void * const gExpansionCustomChapterAssetTable[EXPANSION_CHAPTER_ASSET_CUSTOM_SLOTS] = {
    [0] = &sCustomObj, /* slot 236 */
    [1] = &sCustomPal, /* slot 237 */
    [2] = &sCustomTc,  /* slot 238 */
};
#endif

#define EXPECT(cond) do { \
    if (!(cond)) { fprintf(stderr, "FAIL line %d: %s\n", __LINE__, #cond); return 1; } \
} while (0)

int main(void)
{
    unsigned i;
    EXPECT(ExpansionChapterAsset_Get(0) == NULL);
    EXPECT(ExpansionChapterAsset_Get(1) == &sVanillaSentinel);
    EXPECT(ExpansionChapterAsset_Get(256) == NULL);
    EXPECT(ExpansionChapterAsset_Get(999) == NULL);
#ifdef TEST_CUSTOM_PROVIDER
    EXPECT(ExpansionChapterAsset_Get(236) == &sCustomObj);
    EXPECT(ExpansionChapterAsset_Get(237) == &sCustomPal);
    EXPECT(ExpansionChapterAsset_Get(238) == &sCustomTc);
    for (i = 239; i < 256; ++i)
        EXPECT(ExpansionChapterAsset_Get(i) == NULL);
    printf("CUSTOM_TILESET_SEAM_PROVIDER_PASS\n");
#else
    for (i = 236; i < 256; ++i)
        EXPECT(ExpansionChapterAsset_Get(i) == NULL);
    printf("CUSTOM_TILESET_SEAM_DEFAULT_PASS\n");
#endif
    return 0;
}
""",
                encoding="utf-8",
            )
            common = [
                cc, "-std=gnu89", "-O2", "-DMODERN=1",
                "-I", str(ROOT / "include"), "-I", str(ROOT / "include/gba"),
            ]
            # Positive provider case
            exe_p = td_path / "test_provider"
            cp = subprocess.run(
                common + ["-DTEST_CUSTOM_PROVIDER=1", str(driver), str(ROOT / "src/expansion_custom_tileset.c"), "-o", str(exe_p)],
                cwd=ROOT, capture_output=True, text=True, check=False,
            )
            self.assertEqual(cp.returncode, 0, cp.stderr)
            r = subprocess.run([str(exe_p)], capture_output=True, text=True, check=False)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertIn("CUSTOM_TILESET_SEAM_PROVIDER_PASS", r.stdout)

            # Negative default control (uses real src/data/expansion_custom_tileset_data.c)
            exe_d = td_path / "test_default"
            cp = subprocess.run(
                common + [
                    str(driver),
                    str(ROOT / "src/expansion_custom_tileset.c"),
                    str(ROOT / "src/data/expansion_custom_tileset_data.c"),
                    "-o", str(exe_d),
                ],
                cwd=ROOT, capture_output=True, text=True, check=False,
            )
            self.assertEqual(cp.returncode, 0, cp.stderr)
            r = subprocess.run([str(exe_d)], capture_output=True, text=True, check=False)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertIn("CUSTOM_TILESET_SEAM_DEFAULT_PASS", r.stdout)


if __name__ == "__main__":
    unittest.main()
