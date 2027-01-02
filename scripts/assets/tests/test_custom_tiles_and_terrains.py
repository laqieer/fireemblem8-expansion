"""Regression tests for custom map tiles and custom terrain extension seam (issue #708, TC-MAPS-CUSTOM-TERRAIN-001)."""

from __future__ import annotations

import json
from pathlib import Path
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest

from PIL import Image

from scripts.assets import custom_tiles, map_lint


ROOT = Path(__file__).resolve().parents[3]
GRADO = ROOT / "examples/restoration-of-grado"
SPEC_PATH = GRADO / "assets/tiles/grado_tc10_custom_tiles.json"
CUSTOM_TERRAINS_JSON = GRADO / "data/custom_terrains.json"
GRADO_RULES = GRADO / "assets/map_rules.json"
VANILLA_RULES = ROOT / "scripts/assets/fe8_map_rules.json"


def _find_host_cc() -> str:
    for cand in ("cc", "gcc", "clang"):
        found = shutil.which(cand)
        if found:
            return found
    raise RuntimeError("host C compiler not found")


class CustomTilesAndTerrainsTests(unittest.TestCase):
    def test_custom_tiles_cli_check_and_idempotent_roundtrip(self) -> None:
        """Grado ObjectType10.png & TileConfiguration10.S match grado_tc10_custom_tiles.json deterministically."""
        cp = subprocess.run(
            [sys.executable, "-m", "scripts.assets.custom_tiles", "check", "--spec", str(SPEC_PATH)],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(cp.returncode, 0, f"custom_tiles check failed:\n{cp.stdout}\n{cp.stderr}")
        payload = json.loads(cp.stdout)
        self.assertTrue(payload["ok"])
        self.assertEqual(payload["metatile_count"], 4)
        ids = [m["metatile_id"] for m in payload["metatiles"]]
        self.assertEqual(ids, [1016, 1017, 1018, 1019])
        terrains = [m["terrain"] for m in payload["metatiles"]]
        self.assertEqual(
            terrains,
            ["TERRAIN_CUSTOM_0", "TERRAIN_CUSTOM_0", "TERRAIN_CUSTOM_1", "TERRAIN_CUSTOM_1"],
        )

    def test_vanilla_object_type_10_and_tile_config_10_untouched_negative_control(self) -> None:
        """Vanilla graphics/map/{ObjectType10.png,TileConfiguration10.S} keep metatiles 1016..1020 as TERRAIN_NONE."""
        vanilla_quads, vanilla_terrains = custom_tiles._parse_tile_config_asm(
            (ROOT / "graphics/map/TileConfiguration10.S").read_text(encoding="utf-8")
        )
        grado_quads, grado_terrains = custom_tiles._parse_tile_config_asm(
            (ROOT / "graphics/map/grado/TileConfiguration10.S").read_text(encoding="utf-8")
        )
        for mt in (1016, 1017, 1018, 1019, 1020):
            self.assertEqual(vanilla_terrains[mt], "TERRAIN_NONE", f"vanilla TC10 mt {mt} must remain TERRAIN_NONE")
            self.assertEqual(vanilla_quads[mt], (0x000E, 0x000E, 0x000E, 0x000E))
        self.assertEqual(grado_terrains[1016], "TERRAIN_CUSTOM_0")
        self.assertEqual(grado_terrains[1017], "TERRAIN_CUSTOM_0")
        self.assertEqual(grado_terrains[1018], "TERRAIN_CUSTOM_1")
        self.assertEqual(grado_terrains[1019], "TERRAIN_CUSTOM_1")
        self.assertEqual(grado_terrains[1020], "TERRAIN_ARMORY")

        # Every non-extended metatile (outside 1016..1020) matches vanilla byte-for-byte
        for mt in range(1024):
            if mt not in (1016, 1017, 1018, 1019, 1020):
                self.assertEqual(grado_quads[mt], vanilla_quads[mt], f"TC10 mt {mt} quad drifted")
                self.assertEqual(grado_terrains[mt], vanilla_terrains[mt], f"TC10 mt {mt} terrain drifted")

        # Every non-extended 8x8 tile outside 0x160..0x16F (custom props) & 0x174..0x177 (Armory) matches vanilla
        v_grid, v_max = custom_tiles._read_object_type_grid(ROOT / "graphics/map/ObjectType10.png")
        g_grid, g_max = custom_tiles._read_object_type_grid(ROOT / "graphics/map/grado/ObjectType10.png")
        self.assertEqual((v_max, g_max), (768, 768))
        extended_tiles = set(range(0x160, 0x170)) | set(range(0x174, 0x178))
        for tid in range(768):
            if tid not in extended_tiles:
                self.assertEqual(
                    custom_tiles._extract_subtile(g_grid, tid),
                    custom_tiles._extract_subtile(v_grid, tid),
                    f"ObjectType10 tile 0x{tid:03X} unexpectedly modified",
                )

    def test_custom_tiles_fail_closed_negative_controls(self) -> None:
        """custom_tiles rejects bad palette banks, tile overflows, clobbered base tiles, and unknown terrains."""
        base_spec = json.loads(SPEC_PATH.read_text(encoding="utf-8"))
        with tempfile.TemporaryDirectory() as td:
            td_path = Path(td)

            # 1. Palette bank 5 (reserved for fog-of-war) must fail
            bad_bank = json.loads(json.dumps(base_spec))
            bad_bank["metatiles"][0]["palette_bank"] = 5
            p1 = td_path / "bad_bank.json"
            p1.write_text(json.dumps(bad_bank), encoding="utf-8")
            with self.assertRaisesRegex(custom_tiles.CustomTileError, "palette_bank"):
                custom_tiles.build_custom_tileset_outputs(p1, repo_root=ROOT)

            # 2. Tile slot >= max_tiles (768) must fail
            bad_slot = json.loads(json.dumps(base_spec))
            bad_slot["metatiles"][0]["tile_slots"] = [768, 769, 770, 771]
            p2 = td_path / "bad_slot.json"
            p2.write_text(json.dumps(bad_slot), encoding="utf-8")
            with self.assertRaisesRegex(custom_tiles.CustomTileError, "out of range"):
                custom_tiles.build_custom_tileset_outputs(p2, repo_root=ROOT)

            # 3. Overwriting an active vanilla tile slot (tile 0x001) without allow_overwrite_tiles must fail
            bad_clobber = json.loads(json.dumps(base_spec))
            bad_clobber["metatiles"][0]["tile_slots"] = [1, 353, 354, 355]
            p3 = td_path / "bad_clobber.json"
            p3.write_text(json.dumps(bad_clobber), encoding="utf-8")
            with self.assertRaisesRegex(custom_tiles.CustomTileError, "already used"):
                custom_tiles.build_custom_tileset_outputs(p3, repo_root=ROOT)

            # 4. Unknown or sentinel terrain symbols (TERRAIN_MAX / TERRAIN_COUNT) must fail closed
            for bad_sym in ("TERRAIN_NONEXISTENT", "TERRAIN_MAX", "TERRAIN_COUNT"):
                bad_ter = json.loads(json.dumps(base_spec))
                bad_ter["metatiles"][0]["terrain"] = bad_sym
                p4 = td_path / f"bad_ter_{bad_sym}.json"
                p4.write_text(json.dumps(bad_ter), encoding="utf-8")
                with self.assertRaisesRegex(custom_tiles.CustomTileError, "unknown or out-of-range terrain"):
                    custom_tiles.build_custom_tileset_outputs(p4, repo_root=ROOT)

            # 5. Oversized source sheet (>1024 tiles = 32 KiB BG VRAM) fails even with valid slots < 1024
            tall_png = td_path / "tall.png"
            Image.new("L", (256, 264), 255).save(tall_png)
            tall_spec = json.loads(json.dumps(base_spec))
            tall_spec["base_object_type_png"] = str(tall_png)
            tall_spec.pop("max_tiles", None)
            tall_spec["metatiles"][0]["tile_slots"] = [768, 769, 770, 771]
            p5 = td_path / "bad_vram_sheet.json"
            p5.write_text(json.dumps(tall_spec), encoding="utf-8")
            with self.assertRaisesRegex(custom_tiles.CustomTileError, "exceeding GBA 10-bit BG VRAM/TSA limit 1024"):
                custom_tiles.build_custom_tileset_outputs(p5, repo_root=ROOT)

            # 5b. Tile slot >= 0x400 (10-bit GBA TSA limit) fails on a legal 256x256 (1024-tile) sheet
            full_png = td_path / "full1024.png"
            Image.new("L", (256, 256), 255).save(full_png)
            tsa_spec = json.loads(json.dumps(base_spec))
            tsa_spec["base_object_type_png"] = str(full_png)
            tsa_spec.pop("max_tiles", None)
            tsa_spec["metatiles"][0]["tile_slots"] = [1024, 1025, 1026, 1027]
            p5b = td_path / "bad_tsa10.json"
            p5b.write_text(json.dumps(tsa_spec), encoding="utf-8")
            with self.assertRaisesRegex(custom_tiles.CustomTileError, "out of range 0..1023"):
                custom_tiles.build_custom_tileset_outputs(p5b, repo_root=ROOT)

            # 6. opaque_only=False reserves index 0 strictly for alpha < 128; opaque pixels matching color 0 never map to 0
            bank = [(10, 20, 30)] + [(i * 15, i * 15, i * 15) for i in range(1, 16)]
            rgba = Image.new("RGBA", (16, 16), (10, 20, 30, 255))
            rgba.putpixel((0, 0), (10, 20, 30, 0))
            qgrid = custom_tiles.quantize_tile_16x16(rgba, bank, resample="nearest", opaque_only=False)
            self.assertEqual(qgrid[0][0], 0, "transparent pixel must map to palette index 0")
            self.assertNotEqual(qgrid[0][1], 0, "opaque pixel matching color 0 must NOT map to transparent index 0")

            # 7. L-mode PNG decoding matches tools/gbagfx ConvertBitDepth low-nibble + inversion (0x10 -> index 15)
            gray_png = td_path / "gray_gbagfx.png"
            g_im = Image.new("L", (256, 8), 0xFF)
            g_im.putpixel((0, 0), 0x10)
            g_im.putpixel((1, 0), 0x00)
            g_im.putpixel((2, 0), 17 * 15)
            g_im.save(gray_png)
            dec_grid, _ = custom_tiles._read_object_type_grid(gray_png)
            self.assertEqual(dec_grid[0][0], 15)
            self.assertEqual(dec_grid[0][1], 15)
            self.assertEqual(dec_grid[0][2], 0)

            # 8. render-preview emits a non-blank valid PNG across MapPalette18 and AnotherShrinePalette
            preview_png = td_path / "preview.png"
            custom_tiles.render_preview_sheet(
                SPEC_PATH,
                preview_png,
                extra_palettes=[ROOT / "graphics/map/AnotherShrinePalette.pal"],
                scale=4,
                repo_root=ROOT,
            )
            with Image.open(preview_png) as im:
                self.assertGreater(im.width, 200)
                self.assertGreater(im.height, 200)

            # 9. Malformed float/bool JSON numbers fail closed instead of silently truncating via int()
            for label, mutator in (
                ("float_metatile_id", lambda s: s["metatiles"][0].__setitem__("metatile_id", 1.9)),
                ("float_tile_slots", lambda s: s["metatiles"][0].__setitem__("tile_slots", [0.9, 1.9, 2.9, 3.9])),
                ("float_palette_bank", lambda s: s["metatiles"][0].__setitem__("palette_bank", -0.5)),
                ("bool_palette_bank", lambda s: s["metatiles"][0].__setitem__("palette_bank", True)),
                ("float_allow_overwrite_tiles", lambda s: s.__setitem__("allow_overwrite_tiles", [1.5])),
            ):
                bad = json.loads(json.dumps(base_spec))
                mutator(bad)
                p9 = td_path / f"bad_{label}.json"
                p9.write_text(json.dumps(bad), encoding="utf-8")
                with self.assertRaisesRegex(custom_tiles.CustomTileError, "must be an integer"):
                    custom_tiles.build_custom_tileset_outputs(p9, repo_root=ROOT)

            # 10. Non-boolean opaque_only (e.g. string "false") fails closed instead of coercing via bool()
            for bad_bool in ("false", 0, 1, None):
                bad = json.loads(json.dumps(base_spec))
                bad["metatiles"][0]["opaque_only"] = bad_bool
                p10 = td_path / f"bad_bool_{type(bad_bool).__name__}_{bad_bool}.json"
                p10.write_text(json.dumps(bad), encoding="utf-8")
                with self.assertRaisesRegex(custom_tiles.CustomTileError, "must be a boolean"):
                    custom_tiles.build_custom_tileset_outputs(p10, repo_root=ROOT)

            # 11. Assembler '@' comments containing 'metatile ...' examples do not corrupt _parse_tile_config_asm
            tc_with_comment = (
                "@ Example: metatile 0x000E, 0x000E, 0x000E, 0x000E\n"
                + (ROOT / "graphics/map/grado/TileConfiguration10.S").read_text(encoding="utf-8")
            )
            quads_c, terrains_c = custom_tiles._parse_tile_config_asm(tc_with_comment)
            self.assertEqual(len(quads_c), 1024)
            self.assertEqual(len(terrains_c), 1024)

    def test_ch05_and_ch05x_place_custom_library_tiles_and_lint_with_negative_control(self) -> None:
        """CH05 & CH05X place both TERRAIN_CUSTOM_0 & TERRAIN_CUSTOM_1; Grado rules pass, vanilla rules fail closed."""
        _, grado_terrains = custom_tiles._parse_tile_config_asm(
            (ROOT / "graphics/map/grado/TileConfiguration10.S").read_text(encoding="utf-8")
        )
        for ch_key, (w, h) in (("CH05", (17, 12)), ("CH05X", (15, 11))):
            raw = (ROOT / f"graphics/map/layout/grado/{ch_key}.mar").read_bytes()
            mts = [struct.unpack_from("<H", raw, 2 * i)[0] >> 5 for i in range(w * h)]
            trs = [grado_terrains[m] for m in mts]
            self.assertGreater(trs.count("TERRAIN_CUSTOM_0"), 0, f"{ch_key} must place Bookshelf tiles")
            self.assertGreater(trs.count("TERRAIN_CUSTOM_1"), 0, f"{ch_key} must place Study Desk tiles")

        # Positive: Grado ruleset lints CH05 & CH05X cleanly (0 errors, 0 warnings)
        grado_rules_doc = map_lint.validate_and_load_rules(GRADO_RULES)
        ctx_grado = map_lint.Fe8CorpusContext(ROOT, grado_rules_doc)
        for ch_key, (w, h) in (("CH05", (17, 12)), ("CH05X", (15, 11))):
            rep = map_lint.lint_map(
                ctx_grado,
                ROOT / f"graphics/map/layout/grado/{ch_key}.mar",
                tileset=10,
                width=w,
                height=h,
                mode="check",
            )
            self.assertEqual(rep.final_error_count, 0, f"{ch_key} unexpected errors: {rep.final_findings}")
            self.assertEqual(rep.final_warning_count, 0, f"{ch_key} unexpected warnings: {rep.final_findings}")

        # Negative control: ruleset pointing at Grado TC10 WITHOUT declaring custom_terrains fails closed!
        undeclared_doc = json.loads(GRADO_RULES.read_text(encoding="utf-8"))
        undeclared_doc.pop("custom_terrains", None)
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "no_custom.json"
            p.write_text(json.dumps(undeclared_doc), encoding="utf-8")
            ctx_bad = map_lint.Fe8CorpusContext(ROOT, map_lint.validate_and_load_rules(p))
            rep_bad = map_lint.lint_map(
                ctx_bad,
                ROOT / "graphics/map/layout/grado/CH05.mar",
                tileset=10,
                width=17,
                height=12,
                mode="check",
            )
            self.assertGreater(rep_bad.final_error_count, 0)
            self.assertTrue(
                any("undeclared custom terrain TERRAIN_CUSTOM_" in f.message for f in rep_bad.final_findings),
                f"Expected undeclared custom terrain error, got {rep_bad.final_findings}",
            )

            # Negative control 2: disabling allowed_metatiles STILL enforces custom_terrains registration unconditionally!
            disabled_doc = json.loads(GRADO_RULES.read_text(encoding="utf-8"))
            disabled_doc.pop("custom_terrains", None)
            for r in disabled_doc["rules"]:
                if r.get("kind") == "allowed_metatiles":
                    r["enabled"] = False
            p_dis = Path(td) / "disabled_allowed.json"
            p_dis.write_text(json.dumps(disabled_doc), encoding="utf-8")
            ctx_dis = map_lint.Fe8CorpusContext(ROOT, map_lint.validate_and_load_rules(p_dis))
            rep_dis = map_lint.lint_map(
                ctx_dis,
                ROOT / "graphics/map/layout/grado/CH05.mar",
                tileset=10,
                width=17,
                height=12,
                mode="check",
            )
            self.assertGreater(rep_dis.final_error_count, 0)
            self.assertTrue(
                any(
                    f.rule_id == "declared-custom-terrains" and "undeclared custom terrain TERRAIN_CUSTOM_" in f.message
                    for f in rep_dis.final_findings
                ),
                f"Expected unconditional declared-custom-terrains error, got {rep_dis.final_findings}",
            )

    def test_trilingual_localization_and_wiki_integration_parity(self) -> None:
        """Localized names exist in en/ja/zh-Hans within 40px HUD width and propagate into Wiki data & renders."""
        ct_doc = json.loads(CUSTOM_TERRAINS_JSON.read_text(encoding="utf-8"))
        self.assertEqual(ct_doc["$schema"], "fe8.custom-terrains.v1")
        self.assertEqual(len(ct_doc["terrains"]), 2)

        from scripts.localization.game_locales.ending_metrics import _ascii_widths
        widths = _ascii_widths(ROOT)

        expected_msgs = {
            "UI-NAME-TERRAIN-BOOKSHELF": {"en": "Shelf[X]", "ja": "本棚[X]", "zh-Hans": "书架[X]"},
            "UI-NAME-TERRAIN-STUDY-DESK": {"en": "Desk[X]", "ja": "書机[X]", "zh-Hans": "书桌[X]"},
        }
        for loc in ("en", "ja", "zh-Hans"):
            cat = json.loads((GRADO / f"text/catalog.{loc}.json").read_text(encoding="utf-8"))["strings"]
            for seg_id, vals in expected_msgs.items():
                self.assertEqual(cat.get(seg_id), vals[loc], f"{loc} {seg_id} mismatch")
            if loc == "en":
                for seg_id, vals in expected_msgs.items():
                    plain = vals["en"].replace("[X]", "")
                    px = sum(widths[ord(c)] for c in plain)
                    self.assertLessEqual(px, 40, f"English HUD terrain label {plain!r} ({px}px) exceeds 40px")

        # Verify Wiki data_loader & i18n surface both custom terrains and render non-blank CH05 PNG
        wiki_dir = str(GRADO / "wiki")
        if wiki_dir not in sys.path:
            sys.path.insert(0, wiki_dir)
        import data_loader  # type: ignore[import-not-found]
        import generate_wiki  # type: ignore[import-not-found]
        import i18n  # type: ignore[import-not-found]
        import render_maps  # type: ignore[import-not-found]

        self.assertEqual(generate_wiki.TERRAIN_CHAR["TERRAIN_CUSTOM_0"], "b")
        self.assertNotEqual(generate_wiki.TERRAIN_CHAR["TERRAIN_CUSTOM_0"], "B")
        self.assertEqual(generate_wiki.TERRAIN_CHAR["TERRAIN_CUSTOM_1"], "d")
        for loc in ("en", "ja", "zh-Hans"):
            self.assertIn("`b`", generate_wiki.MAP_LEGEND[loc])
            self.assertIn("`d`", generate_wiki.MAP_LEGEND[loc])

        g = data_loader.load_game_data(ROOT)
        self.assertEqual(g.terrain_stats["terrainAvoid"]["TERRAIN_CUSTOM_0"], 0)
        self.assertEqual(g.terrain_stats["terrainAvoid"]["TERRAIN_CUSTOM_1"], 10)
        self.assertEqual(g.terrain_stats["terrainDefense"]["TERRAIN_CUSTOM_1"], 1)
        self.assertEqual(g.terrain_stats["terrainResistance"]["TERRAIN_CUSTOM_1"], 2)
        self.assertEqual(g.move_costs["CommonT1"]["TERRAIN_CUSTOM_0"], -1)
        self.assertEqual(g.move_costs["CommonT1"]["TERRAIN_CUSTOM_1"], 1)
        self.assertEqual(g.move_costs["HorseT1"]["TERRAIN_CUSTOM_1"], 2)
        for loc in ("en", "ja", "zh-Hans"):
            self.assertIn(loc, i18n.TERRAIN_NAMES["TERRAIN_CUSTOM_0"])
            self.assertIn(loc, i18n.TERRAIN_NAMES["TERRAIN_CUSTOM_1"])

        im = render_maps.ChapterMapRenderer(g).render_chapter_image(g.chapters_by_key["CH05"])
        self.assertGreater(im.width, 400)
        self.assertGreater(im.height, 400)

    def test_host_compiled_custom_terrain_c_seam_positive_and_default_control(self) -> None:
        """Compile and run real src/expansion_custom_terrain.c under both Grado provider and default empty control."""
        cc = _find_host_cc()
        with tempfile.TemporaryDirectory() as td:
            td_path = Path(td)
            # Generate real Grado constants/msg.h from release_texts.txt so GRADO_MSG_UI_NAME_TERRAIN_* resolve!
            inc_dir = td_path / "inc"
            (inc_dir / "constants").mkdir(parents=True)
            cp_txt = subprocess.run(
                [
                    sys.executable, "-B", str(ROOT / "scripts/texttools/textprocess.py"),
                    str(GRADO / "text/release_texts.txt"),
                    str(GRADO / "text/textdefs.txt"),
                    str(td_path / "msg_data.c"),
                    str(inc_dir / "constants/msg.h"),
                    "utf8",
                ],
                cwd=ROOT,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(cp_txt.returncode, 0, cp_txt.stderr)

            # Generate real data_movecost.c & data_terrainstats.c so all 47 movecost + 8 terrainstats tables are real!
            gen_dir = td_path / "gen"
            gen_dir.mkdir()
            for tbl in ("movecost", "terrainstats"):
                cp_g = subprocess.run(
                    [
                        sys.executable, "-m", "scripts.generated_data", "generate",
                        "--table", tbl, "--out-dir", str(gen_dir),
                    ],
                    cwd=ROOT,
                    capture_output=True,
                    text=True,
                    check=False,
                )
                self.assertEqual(cp_g.returncode, 0, cp_g.stderr)

            driver = td_path / "driver.c"
            driver.write_text(
                r"""
#include "global.h"
#include <stdio.h>
#include <stdlib.h>
#include "bm.h"
#include "constants/msg.h"
#include "expansion_custom_terrain.h"

struct PlaySt gPlaySt;

#define EXPECT(cond) do { \
    if (!(cond)) { \
        fprintf(stderr, "FAIL line %d: %s\n", __LINE__, #cond); \
        return 1; \
    } \
} while (0)

int main(void)
{
    u8 working[EXPANSION_TERRAIN_MAX + 8];
    int i;

    /* Vanilla fast-path invariant holds identically in BOTH default and Grado builds */
    EXPECT(ExpansionTerrain_GetMoveCost(TerrainTable_MovCost_CommonT1Normal, TERRAIN_PLAINS) == 1);
    EXPECT(ExpansionTerrain_GetMoveCost(TerrainTable_MovCost_CommonT1Normal, TERRAIN_WALL_REGULAR) == -1);
    EXPECT(ExpansionTerrain_GetAvoid(TerrainTable_Avo_Common, TERRAIN_FORT) == 20);
    EXPECT(ExpansionTerrain_GetDefense(TerrainTable_Def_Common, TERRAIN_FORT) == 2);
    EXPECT(ExpansionTerrain_GetAvoid(TerrainTable_Avo_Fly, TERRAIN_FORT) == 0);
    EXPECT(ExpansionTerrain_GetHealAmount(TERRAIN_FORT) == 20);
    EXPECT(ExpansionTerrain_GetNameMsgId(TERRAIN_PLAINS) == 0x01C5);
    EXPECT(ExpansionTerrain_GetBanimFallbackTerrain(TERRAIN_PILLAR) == TERRAIN_PILLAR);

    /* Guard bytes past EXPANSION_TERRAIN_MAX (0x50) must NEVER be touched */
    for (i = 0; i < (int)sizeof(working); ++i)
        working[i] = 0xA5;

#ifdef TEST_GRADO_PROVIDER
    /* Bookshelf (TERRAIN_CUSTOM_0 = 0x41): impassable for all 17 profiles across Normal/Rain/Snow */
    EXPECT(ExpansionCustomTerrain_GetDef(TERRAIN_CUSTOM_0) != NULL);
    EXPECT(ExpansionTerrain_GetNameMsgId(TERRAIN_CUSTOM_0) == GRADO_MSG_UI_NAME_TERRAIN_BOOKSHELF);
    EXPECT(ExpansionTerrain_GetMoveCost(TerrainTable_MovCost_CommonT1Normal, TERRAIN_CUSTOM_0) == -1);
    EXPECT(ExpansionTerrain_GetMoveCost(TerrainTable_MovCost_FlyNormal, TERRAIN_CUSTOM_0) == -1);
    EXPECT(ExpansionTerrain_GetMoveCost(TerrainTable_MovCost_FlyRain, TERRAIN_CUSTOM_0) == -1);
    EXPECT(ExpansionTerrain_GetMoveCost(TerrainTable_MovCost_FlySnow, TERRAIN_CUSTOM_0) == -1);
    EXPECT(ExpansionTerrain_GetMoveCost(TerrainTable_MovCost_DemonKing, TERRAIN_CUSTOM_0) == -1);
    EXPECT(ExpansionTerrain_GetMoveCost(TerrainMoveCost_Ballista, TERRAIN_CUSTOM_0) == -1);
    EXPECT(ExpansionTerrain_GetMoveCost(TerrainTable_MovCost_BerserkerNormal, TERRAIN_CUSTOM_0) == -1);
    EXPECT(ExpansionTerrain_GetAvoid(TerrainTable_Avo_Common, TERRAIN_CUSTOM_0) == 0);
    EXPECT(ExpansionTerrain_GetDefense(TerrainTable_Def_Common, TERRAIN_CUSTOM_0) == 0);
    EXPECT(ExpansionTerrain_GetResistance(TerrainTable_Res_Common, TERRAIN_CUSTOM_0) == 0);
    EXPECT(ExpansionTerrain_GetBanimFallbackTerrain(TERRAIN_CUSTOM_0) == TERRAIN_WALL_REGULAR);

    /* Study Desk (TERRAIN_CUSTOM_1 = 0x42): distinct per-class movement costs & combat bonuses */
    EXPECT(ExpansionCustomTerrain_GetDef(TERRAIN_CUSTOM_1) != NULL);
    EXPECT(ExpansionTerrain_GetNameMsgId(TERRAIN_CUSTOM_1) == GRADO_MSG_UI_NAME_TERRAIN_STUDY_DESK);
    EXPECT(ExpansionTerrain_GetMoveCost(TerrainTable_MovCost_CommonT1Normal, TERRAIN_CUSTOM_1) == 1);
    EXPECT(ExpansionTerrain_GetMoveCost(TerrainTable_MovCost_MagicNormal, TERRAIN_CUSTOM_1) == 1);
    EXPECT(ExpansionTerrain_GetMoveCost(TerrainTable_MovCost_ThiefNormal, TERRAIN_CUSTOM_1) == 1);
    EXPECT(ExpansionTerrain_GetMoveCost(TerrainTable_MovCost_FlyNormal, TERRAIN_CUSTOM_1) == 1);
    EXPECT(ExpansionTerrain_GetMoveCost(TerrainTable_MovCost_ArmorNormal, TERRAIN_CUSTOM_1) == 2);
    EXPECT(ExpansionTerrain_GetMoveCost(TerrainTable_MovCost_HorseT1Normal, TERRAIN_CUSTOM_1) == 2);
    EXPECT(ExpansionTerrain_GetMoveCost(TerrainTable_MovCost_HorseT2Rain, TERRAIN_CUSTOM_1) == 2);
    EXPECT(ExpansionTerrain_GetMoveCost(TerrainTable_MovCost_AnimalT2Snow, TERRAIN_CUSTOM_1) == 2);
    EXPECT(ExpansionTerrain_GetMoveCost(TerrainTable_MovCost_BerserkerNormal, TERRAIN_CUSTOM_1) == 2);
    EXPECT(ExpansionTerrain_GetMoveCost(TerrainMoveCost_Ballista, TERRAIN_CUSTOM_1) == 2);
    EXPECT(ExpansionTerrain_GetAvoid(TerrainTable_Avo_Common, TERRAIN_CUSTOM_1) == 10);
    EXPECT(ExpansionTerrain_GetDefense(TerrainTable_Def_Common, TERRAIN_CUSTOM_1) == 1);
    EXPECT(ExpansionTerrain_GetResistance(TerrainTable_Res_Common, TERRAIN_CUSTOM_1) == 2);
    EXPECT(ExpansionTerrain_GetAvoid(TerrainTable_Avo_Fly, TERRAIN_CUSTOM_1) == 0);
    EXPECT(ExpansionTerrain_GetDefense(TerrainTable_Def_Fly, TERRAIN_CUSTOM_1) == 0);
    EXPECT(ExpansionTerrain_GetResistance(TerrainTable_Res_Fly, TERRAIN_CUSTOM_1) == 0);
    EXPECT(ExpansionTerrain_GetBanimFallbackTerrain(TERRAIN_CUSTOM_1) == TERRAIN_FLOOR_REGULAR);

    /* FillWorkingMoveCosts populates 0x41..0x4F cleanly without touching guard bytes >= 0x50 */
    ExpansionTerrain_FillWorkingMoveCosts(TerrainTable_MovCost_HorseT1Normal, working);
    EXPECT(working[TERRAIN_CUSTOM_0] == (u8)-1);
    EXPECT(working[TERRAIN_CUSTOM_1] == 2);
    EXPECT(working[TERRAIN_CUSTOM_2] == (u8)-1);
    for (i = EXPANSION_TERRAIN_MAX; i < (int)sizeof(working); ++i)
        EXPECT(working[i] == 0xA5);

    /* Passable-walls AI helper converts impassable custom slots to cost 1 while preserving passable costs */
    ExpansionTerrain_FillWorkingMoveCostsPassableWalls(TerrainTable_MovCost_HorseT1Normal, working);
    EXPECT(working[TERRAIN_CUSTOM_0] == 1);
    EXPECT(working[TERRAIN_CUSTOM_1] == 2);
    EXPECT(working[TERRAIN_CUSTOM_2] == 1);
    for (i = EXPANSION_TERRAIN_MAX; i < (int)sizeof(working); ++i)
        EXPECT(working[i] == 0xA5);

    /* Inactive / out-of-range slots fail closed */
    EXPECT(ExpansionCustomTerrain_GetDef(TERRAIN_CUSTOM_2) == NULL);
    EXPECT(ExpansionCustomTerrain_GetDef(EXPANSION_TERRAIN_MAX) == NULL);
    EXPECT(ExpansionCustomTerrain_GetDef(-1) == NULL);
    EXPECT(ExpansionTerrain_GetNameMsgId(TERRAIN_CUSTOM_2) == 0x01C4);
    EXPECT(ExpansionTerrain_GetBanimFallbackTerrain(TERRAIN_CUSTOM_2) == TERRAIN_NONE);
    printf("CUSTOM_TERRAIN_GRADO_PASS\n");
#else
    /* Negative control: default FE8_PROJECT=default ships 0 active custom terrains */
    for (i = EXPANSION_TERRAIN_CUSTOM_BASE; i < EXPANSION_TERRAIN_MAX; ++i)
    {
        EXPECT(ExpansionCustomTerrain_GetDef(i) == NULL);
        EXPECT(ExpansionTerrain_GetMoveCost(TerrainTable_MovCost_CommonT1Normal, i) == -1);
        EXPECT(ExpansionTerrain_GetMoveCost(TerrainTable_MovCost_FlyNormal, i) == -1);
        EXPECT(ExpansionTerrain_GetAvoid(TerrainTable_Avo_Common, i) == 0);
        EXPECT(ExpansionTerrain_GetDefense(TerrainTable_Def_Common, i) == 0);
        EXPECT(ExpansionTerrain_GetResistance(TerrainTable_Res_Common, i) == 0);
        EXPECT(ExpansionTerrain_GetHealAmount(i) == 0);
        EXPECT(ExpansionTerrain_GetHealsStatus(i) == 0);
        EXPECT(ExpansionTerrain_GetNameMsgId(i) == 0x01C4);
        EXPECT(ExpansionTerrain_GetBanimFallbackTerrain((u16)i) == TERRAIN_NONE);
    }
    ExpansionTerrain_FillWorkingMoveCosts(TerrainTable_MovCost_CommonT1Normal, working);
    for (i = EXPANSION_TERRAIN_CUSTOM_BASE; i < EXPANSION_TERRAIN_MAX; ++i)
        EXPECT(working[i] == (u8)-1);
    for (i = EXPANSION_TERRAIN_MAX; i < (int)sizeof(working); ++i)
        EXPECT(working[i] == 0xA5);
    printf("CUSTOM_TERRAIN_DEFAULT_CONTROL_PASS\n");
#endif
    return 0;
}
""",
                encoding="utf-8",
            )

            common_flags = [
                cc, "-std=gnu89", "-O2", "-DMODERN=1",
                "-I", str(inc_dir), "-I", str(ROOT / "include"), "-I", str(ROOT / "include/gba"),
                "-Wno-pointer-sign",
            ]
            base_srcs = [
                str(driver),
                str(ROOT / "src/expansion_custom_terrain.c"),
                str(ROOT / "src/data_terrains.c"),
                str(gen_dir / "data_movecost.c"),
                str(gen_dir / "data_terrainstats.c"),
            ]

            for label, data_src, extra_define, expected_token in (
                (
                    "grado",
                    str(GRADO / "providers/expansion_custom_terrain_data.c"),
                    ["-DTEST_GRADO_PROVIDER=1"],
                    "CUSTOM_TERRAIN_GRADO_PASS",
                ),
                (
                    "default",
                    str(ROOT / "src/data/expansion_custom_terrain_data.c"),
                    [],
                    "CUSTOM_TERRAIN_DEFAULT_CONTROL_PASS",
                ),
            ):
                exe = td_path / f"test_{label}"
                cp_c = subprocess.run(
                    common_flags + extra_define + base_srcs + [data_src, "-o", str(exe)],
                    cwd=ROOT,
                    capture_output=True,
                    text=True,
                    check=False,
                )
                self.assertEqual(cp_c.returncode, 0, f"host compile ({label}) failed:\n{cp_c.stderr}")
                cp_r = subprocess.run([str(exe)], capture_output=True, text=True, check=False)
                self.assertEqual(cp_r.returncode, 0, f"host run ({label}) failed:\n{cp_r.stdout}\n{cp_r.stderr}")
                self.assertIn(expected_token, cp_r.stdout)

            # 3. Real production MakeTerrainHealTargetList (src/bmtarget.c) + ApplyHazardHealing
            #    (src/bmusailment.c) + GetTerrainHealAmount/GetTerrainHealsStatus (src/bmmap.c) +
            #    uiselecttarget.c + shared-weather DemonKing/Ballista movement resolution!
            heal_driver = td_path / "heal_driver.c"
            heal_driver.write_text(
                r"""
#include "global.h"
#include <stdio.h>
#include <string.h>
#include "bm.h"
#include "bmbattle.h"
#include "bmmap.h"
#include "bmmind.h"
#include "bmunit.h"
#include "hardware.h"
#include "uiselecttarget.h"
#include "expansion_custom_terrain.h"

void MakeTerrainHealTargetList(int faction);
void ApplyHazardHealing(ProcPtr proc, struct Unit * unit, int hp, int status);

struct PlaySt gPlaySt;
struct BmSt gBmSt;
u8 gGenericBuffer[0x2000];
u16 gBG3TilemapBuffer[0x400];
u16 gBG2TilemapBuffer[0x400];
u16 gPaletteBuffer[0x200];
struct LCDControlBuffer gLCDControlBuffer;
struct BattleUnit gBattleActor;
struct BattleHit * gBattleHitIterator;
struct ActionData gActionData;
struct Unit * gActiveUnit;

static u8 sTerrainGrid[8][8];
static u8 * sTerrainRows[8];
static struct CharacterData sTestChar = { .number = 1 };
static struct ClassData sTestClass = { .number = 1 };
static struct Unit sTestUnits[4];

struct Unit * GetUnit(int id)
{
    if (id == 1) return &sTestUnits[1];
    if (id == 2) return &sTestUnits[2];
    return &sTestUnits[0];
}
int GetUnitCurrentHp(struct Unit * u) { return u->curHP; }
int GetUnitMaxHp(struct Unit * u) { return u->maxHP; }
void SetUnitStatus(struct Unit * u, int status) { u->statusIndex = (u8)status; u->statusDuration = (status != 0) ? 5 : 0; }
void AddUnitHp(struct Unit * u, int amount)
{
    int hp = (int)u->curHP + amount;
    if (hp < 0) hp = 0;
    if (hp > (int)u->maxHP) hp = (int)u->maxHP;
    u->curHP = (s8)hp;
}
void UnitKill(struct Unit * u) { u->state |= US_DEAD; }
void DropRescueOnDeath(ProcPtr proc, struct Unit * u) { (void)proc; (void)u; }
char * GetStringFromIndex(int idx) { (void)idx; return ""; }
void Decompress(const void * src, void * dst) { (void)src; (void)dst; }
void CopyToPaletteBuffer(const void * src, int dst, int size) { (void)src; (void)dst; (void)size; }
void BG_EnableSyncByMask(int mask) { (void)mask; }
void BG_SetPosition(u16 bg, u16 x, u16 y) { (void)bg; (void)x; (void)y; }
void SetBackgroundTileDataOffset(int bg, int off) { (void)bg; (void)off; }
void RegisterBlankTile(int tile) { (void)tile; }
s8 IsActiveEventTextTypeOnMap(void) { return 0; }
const struct ROMChapterData * GetROMChapterStruct(unsigned ch) { (void)ch; return NULL; }
const void * GetChapterMapPointer(unsigned ch) { (void)ch; return NULL; }
const struct MapChange * GetMapChange(int id) { (void)id; return NULL; }
void RefreshAllLightRunes(void) {}
void RefreshTorchlightsOnBmMap(void) {}
void RefreshUnitsOnBmMap(void) {}
void RefreshMinesOnBmMap(void) {}
void EnablePaletteSync(void) {}
const void * gChapterDataAssetTable[236] = { 0 };

/* Active custom terrain slot 2: healAmount=15, healsStatus=1, AND distinct weather costs for DemonKing & Ballista! */
const struct ExpansionCustomTerrainDef
    gExpansionCustomTerrainTable[EXPANSION_TERRAIN_CUSTOM_SLOTS] = {
    [2] = {
        .active = 1,
        .banimFallbackTerrain = TERRAIN_FORT,
        .nameMsgId = 0x01CE,
        .avoidCommon = 15,
        .defenseCommon = 2,
        .resistanceCommon = 3,
        .healAmount = 15,
        .healsStatus = 1,
        .defaultMoveCost = 1,
        .movCost = {
            [EXPANSION_TERRAIN_WEATHER_NORMAL] = {
                [EXPANSION_MOVE_PROFILE_DEMON_KING] = 1,
                [EXPANSION_MOVE_PROFILE_BALLISTA] = 2,
            },
            [EXPANSION_TERRAIN_WEATHER_RAIN] = {
                [EXPANSION_MOVE_PROFILE_DEMON_KING] = 3,
                [EXPANSION_MOVE_PROFILE_BALLISTA] = 4,
            },
            [EXPANSION_TERRAIN_WEATHER_SNOW] = {
                [EXPANSION_MOVE_PROFILE_DEMON_KING] = 5,
                [EXPANSION_MOVE_PROFILE_BALLISTA] = -1,
            },
        },
    },
};

#define EXPECT(cond) do { \
    if (!(cond)) { fprintf(stderr, "FAIL line %d: %s\n", __LINE__, #cond); return 1; } \
} while (0)

int main(void)
{
    int i;
    u8 working[EXPANSION_TERRAIN_MAX];

    for (i = 0; i < 8; ++i)
        sTerrainRows[i] = sTerrainGrid[i];
    gBmMapTerrain = sTerrainRows;
    gBmMapSize.x = 8;
    gBmMapSize.y = 8;

    /* 1. Active healing custom terrain (TERRAIN_CUSTOM_2) vs inactive control (TERRAIN_CUSTOM_3)
     *    through REAL production MakeTerrainHealTargetList + ApplyHazardHealing + GetTerrainHealAmount/HealsStatus! */
    sTerrainGrid[2][2] = TERRAIN_CUSTOM_2;
    sTerrainGrid[3][3] = TERRAIN_CUSTOM_3;

    memset(sTestUnits, 0, sizeof(sTestUnits));
    sTestUnits[1].pCharacterData = &sTestChar;
    sTestUnits[1].pClassData = &sTestClass;
    sTestUnits[1].index = 1;
    sTestUnits[1].xPos = 2;
    sTestUnits[1].yPos = 2;
    sTestUnits[1].maxHP = 40;
    sTestUnits[1].curHP = 25;
    sTestUnits[1].statusIndex = UNIT_STATUS_POISON;
    sTestUnits[1].statusDuration = 3;

    sTestUnits[2].pCharacterData = &sTestChar;
    sTestUnits[2].pClassData = &sTestClass;
    sTestUnits[2].index = 2;
    sTestUnits[2].xPos = 3;
    sTestUnits[2].yPos = 3;
    sTestUnits[2].maxHP = 40;
    sTestUnits[2].curHP = 25;
    sTestUnits[2].statusIndex = UNIT_STATUS_POISON;
    sTestUnits[2].statusDuration = 3;

    MakeTerrainHealTargetList(FACTION_BLUE);
    /* Unit 1 on TERRAIN_CUSTOM_2 produces 2 targets (HP heal = 6, status heal = -1); Unit 2 on inactive TERRAIN_CUSTOM_3 produces 0! */
    EXPECT(GetSelectTargetCount() == 2);
    for (i = 0; i < GetSelectTargetCount(); ++i)
    {
        struct SelectTarget * t = GetTarget(i);
        struct Unit * u = GetUnit(t->uid);
        EXPECT(t->uid == 1);
        if (t->extra < 0)
            ApplyHazardHealing(NULL, u, 0, 0);
        else
        {
            EXPECT(t->extra == 6);
            ApplyHazardHealing(NULL, u, t->extra, -1);
        }
    }
    EXPECT(sTestUnits[1].curHP == 31);
    EXPECT(sTestUnits[1].statusIndex == UNIT_STATUS_NONE);
    /* Inactive control unit 2 untouched! */
    EXPECT(sTestUnits[2].curHP == 25);
    EXPECT(sTestUnits[2].statusIndex == UNIT_STATUS_POISON);

    /* 2. Shared-weather DemonKing & Ballista tables resolve live gPlaySt.chapterWeatherId in direct & working-cost fills! */
    gPlaySt.chapterWeatherId = WEATHER_FINE;
    EXPECT(ExpansionTerrain_GetMoveCost(TerrainTable_MovCost_DemonKing, TERRAIN_CUSTOM_2) == 1);
    EXPECT(ExpansionTerrain_GetMoveCost(TerrainMoveCost_Ballista, TERRAIN_CUSTOM_2) == 2);
    ExpansionTerrain_FillWorkingMoveCosts(TerrainTable_MovCost_DemonKing, working);
    EXPECT(working[TERRAIN_CUSTOM_2] == 1);

    gPlaySt.chapterWeatherId = WEATHER_RAIN;
    EXPECT(ExpansionTerrain_GetMoveCost(TerrainTable_MovCost_DemonKing, TERRAIN_CUSTOM_2) == 3);
    EXPECT(ExpansionTerrain_GetMoveCost(TerrainMoveCost_Ballista, TERRAIN_CUSTOM_2) == 4);
    ExpansionTerrain_FillWorkingMoveCosts(TerrainMoveCost_Ballista, working);
    EXPECT(working[TERRAIN_CUSTOM_2] == 4);

    gPlaySt.chapterWeatherId = WEATHER_SNOW;
    EXPECT(ExpansionTerrain_GetMoveCost(TerrainTable_MovCost_DemonKing, TERRAIN_CUSTOM_2) == 5);
    EXPECT(ExpansionTerrain_GetMoveCost(TerrainMoveCost_Ballista, TERRAIN_CUSTOM_2) == -1);
    ExpansionTerrain_FillWorkingMoveCosts(TerrainMoveCost_Ballista, working);
    EXPECT(working[TERRAIN_CUSTOM_2] == (u8)-1);

    gPlaySt.chapterWeatherId = WEATHER_SNOWSTORM;
    EXPECT(ExpansionTerrain_GetMoveCost(TerrainTable_MovCost_DemonKing, TERRAIN_CUSTOM_2) == 5);
    EXPECT(ExpansionTerrain_GetMoveCost(TerrainMoveCost_Ballista, TERRAIN_CUSTOM_2) == -1);

    printf("CUSTOM_TERRAIN_PROD_HEAL_AND_WEATHER_PASS\n");
    return 0;
}
""",
                encoding="utf-8",
            )
            exe_h = td_path / "test_heal"
            cp_h = subprocess.run(
                common_flags + [
                    "-ffunction-sections", "-fdata-sections", "-Wl,--gc-sections",
                    str(heal_driver),
                    str(ROOT / "src/bmmap.c"),
                    str(ROOT / "src/bmtarget.c"),
                    str(ROOT / "src/bmusailment.c"),
                    str(ROOT / "src/uiselecttarget.c"),
                    str(ROOT / "src/expansion_custom_terrain.c"),
                    str(ROOT / "src/data_terrains.c"),
                    str(gen_dir / "data_movecost.c"),
                    str(gen_dir / "data_terrainstats.c"),
                    "-o", str(exe_h),
                ],
                cwd=ROOT,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(cp_h.returncode, 0, f"heal host compile failed:\n{cp_h.stderr}")
            r_h = subprocess.run([str(exe_h)], capture_output=True, text=True, check=False)
            self.assertEqual(r_h.returncode, 0, r_h.stdout + r_h.stderr)
            self.assertIn("CUSTOM_TERRAIN_PROD_HEAL_AND_WEATHER_PASS", r_h.stdout)

            # Exercise REAL src/player_interface.c DrawTerrainDisplayWindow HUD rendering under BOTH
            # Grado provider (Desk TERRAIN_CUSTOM_1 renders Def=1, Avo=10; Bookshelf & inactive slot draw 0 digits)
            # AND default empty provider negative control (TERRAIN_CUSTOM_1 draws 0 digits)!
            hud_driver = td_path / "hud_driver.c"
            hud_driver.write_text(
                r"""
#include "global.h"
#include <stdio.h>
#include <string.h>
#include "bm.h"
#include "bmmap.h"
#include "bmunit.h"
#include "chapterdata.h"
#include "constants/msg.h"
#include "fontgrp.h"
#include "hardware.h"
#include "player_interface.h"
#include "expansion_custom_terrain.h"

struct PlaySt gPlaySt;
struct BmSt gBmSt;
u16 gUiTmScratchA[0x400];
u16 gUiTmScratchB[0x400];
u16 gBG0TilemapBuffer[0x400];
u16 gBG1TilemapBuffer[0x400];
static u8 sTerrainRow[64];
static u8 * sTerrainRows[64];
u8 ** gBmMapTerrain = sTerrainRows;
char gNumberStr[9];
u16 Tsa_TerrainMapUi_Labels[4] = { 0 };
u16 Tsa_TerrainMapUi_ObstacleLabels[4] = { 0 };
u16 Tsa_TerrainMapUi_ObstacleFullHp[4] = { 0 };
u16 gTSA_MinimugBox[4] = { 0 };
u16 gTSA_TerrainBox[4] = { 0 };
u16 gTSA_TerrainBox_Ballistae[4] = { 0 };
u16 gTsa_UnitBurstMapUiMiddle[4] = { 0 };
u16 gTsa_UnitBurstMapUiTopLeftTail[4] = { 0 };
u16 gTsa_UnitBurstMapUiTopCenterTail[4] = { 0 };
u16 gTsa_UnitBurstMapUiTopRightTail[4] = { 0 };
u16 gTsa_UnitBurstMapUiTopFlat[4] = { 0 };
u16 gTsa_UnitBurstMapUiBottomLeftTail[4] = { 0 };
u16 gTsa_UnitBurstMapUiBottomCenterTail[4] = { 0 };
u16 gTsa_UnitBurstMapUiBottomRightTail[4] = { 0 };
u16 gTsa_UnitBurstMapUiBottomFlat[4] = { 0 };
u16 gPal_PlayerInterface_Blue[16] = { 0 };
u16 gPal_PlayerInterface_Red[16] = { 0 };
u16 gPal_PlayerInterface_Green[16] = { 0 };
u16 gPaletteBuffer[0x200] = { 0 };
u16 gObject_8x8[4] = { 0 };
u8 gGfx_StatusText[0x600];

static int sStoredNumbers[8];
static int sStoredCount;
static u16 * sPutDigitsTm[8];
static int sPutDigitsCount;
static int sLastTerrainNameId;

void InitText(struct Text * th, int tileWidth) { memset(th, 0, sizeof(*th)); th->tile_width = (u8)tileWidth; }
void ClearText(struct Text * th) { th->x = 0; }
void StartGreenText(ProcPtr parent) { (void)parent; }
int GetBattleMapKind(void) { return BATTLEMAP_KIND_STORY; }
const struct ROMChapterData * GetROMChapterStruct(unsigned chIndex) { (void)chIndex; return NULL; }
char * GetStringFromIndex(int index) { (void)index; return ""; }
char * GetTerrainName(int terrainId) { sLastTerrainNameId = terrainId; return "Desk"; }
int GetStringTextLen(const char * str) { (void)str; return 20; }
int GetStringTextCenteredPos(int x, const char * str) { return (x - GetStringTextLen(str)) / 2; }
void Text_SetParams(struct Text * th, int x, int colorId) { th->x = (u8)x; th->colorId = (u8)colorId; }
void Text_DrawString(struct Text * th, const char * str) { (void)th; (void)str; }
void Text_InsertDrawString(struct Text * th, int x, int colorId, const char * str) { (void)th; (void)x; (void)colorId; (void)str; }
void Text_InsertDrawNumberOrBlank(struct Text * th, int x, int colorId, int n) { (void)th; (void)x; (void)colorId; (void)n; }
void PutText(struct Text * th, u16 * tm) { (void)th; (void)tm; }
void CpuFastSet(const void * src, void * dst, u32 mode) { (void)src; (void)dst; (void)mode; }
void TileMap_FillRect(u16 * tm, int width, int height, int tileref) { (void)tm; (void)width; (void)height; (void)tileref; }
void CallARM_FillTileRect(u16 * tm, const void * tsa, int tileref) { (void)tm; (void)tsa; (void)tileref; }
int GetUnitMiniPortraitId(struct Unit * unit) { (void)unit; return 0; }
void PutFaceChibi(int fid, u16 * tm, int chr, int pal, s8 flipped) { (void)fid; (void)tm; (void)chr; (void)pal; (void)flipped; }
void BG_EnableSyncByMask(int bg) { (void)bg; }
int CountUnitsByFaction(int faction) { (void)faction; return 0; }
void StoreNumberStringToSmallBuffer(int number)
{
    if (sStoredCount < 8)
        sStoredNumbers[sStoredCount++] = number;
}
void PutDigits(u16 * tm, const char * str, int tileref, int maxDigits)
{
    (void)str; (void)tileref; (void)maxDigits;
    if (sPutDigitsCount < 8)
        sPutDigitsTm[sPutDigitsCount++] = tm;
}
void ApplyPaletteExt(const void * data, int startOffset, int size) { (void)data; (void)startOffset; (void)size; }
void CopyToPaletteBuffer(const void * src, int offset, int size) { (void)src; (void)offset; (void)size; }
int GetUnitCurrentHp(struct Unit * unit) { (void)unit; return 10; }
int GetUnitMaxHp(struct Unit * unit) { (void)unit; return 20; }
int Div(int a, int b) { return b != 0 ? (a / b) : 0; }
void Nop_Bmmap_0(void) {}
int GetObstacleHpAt(int x, int y) { (void)x; (void)y; return 0; }
void StoreNumberStringOrDashesToSmallBuffer(int number) { (void)number; }
void CallARM_PushToSecondaryOAM(int x, int y, const u16 * obj, int oam2) { (void)x; (void)y; (void)obj; (void)oam2; }

#define EXPECT(cond) do { \
    if (!(cond)) { fprintf(stderr, "HUD FAIL line %d: %s\n", __LINE__, #cond); return 1; } \
} while (0)

static void ResetHudCapture(void)
{
    sStoredCount = 0;
    sPutDigitsCount = 0;
    sLastTerrainNameId = -1;
}

int main(void)
{
    struct PlayerInterfaceProc proc;
    int i;
    for (i = 0; i < 64; ++i)
        sTerrainRows[i] = sTerrainRow;
    memset(&proc, 0, sizeof(proc));
    memset(&gBmSt, 0, sizeof(gBmSt));
    gBmSt.playerCursor.x = 2;
    gBmSt.playerCursor.y = 3;

#ifdef TEST_GRADO_PROVIDER
    /* Study Desk (TERRAIN_CUSTOM_1 = 0x42): passable -> draws Def=1 at (5,14) and Avo=10 at (5,15) */
    sTerrainRow[2] = TERRAIN_CUSTOM_1;
    ResetHudCapture();
    DrawTerrainDisplayWindow(&proc);
    EXPECT(sLastTerrainNameId == TERRAIN_CUSTOM_1);
    EXPECT(sStoredCount == 2);
    EXPECT(sStoredNumbers[0] == 1);
    EXPECT(sStoredNumbers[1] == 10);
    EXPECT(sPutDigitsCount == 2);
    EXPECT(sPutDigitsTm[0] == gUiTmScratchA + TILEMAP_INDEX(5, 14));
    EXPECT(sPutDigitsTm[1] == gUiTmScratchA + TILEMAP_INDEX(5, 15));

    /* Bookshelf (TERRAIN_CUSTOM_0 = 0x41): impassable -> draws NO Def/Avo digits */
    sTerrainRow[2] = TERRAIN_CUSTOM_0;
    ResetHudCapture();
    DrawTerrainDisplayWindow(&proc);
    EXPECT(sLastTerrainNameId == TERRAIN_CUSTOM_0);
    EXPECT(sStoredCount == 0);
    EXPECT(sPutDigitsCount == 0);

    /* Inactive slot (TERRAIN_CUSTOM_2 = 0x43): draws NO Def/Avo digits */
    sTerrainRow[2] = TERRAIN_CUSTOM_2;
    ResetHudCapture();
    DrawTerrainDisplayWindow(&proc);
    EXPECT(sStoredCount == 0);
    EXPECT(sPutDigitsCount == 0);
    printf("CUSTOM_TERRAIN_HUD_GRADO_PASS\n");
#else
    /* Default empty provider negative control: TERRAIN_CUSTOM_1 inactive -> draws NO Def/Avo digits */
    sTerrainRow[2] = TERRAIN_CUSTOM_1;
    ResetHudCapture();
    DrawTerrainDisplayWindow(&proc);
    EXPECT(sStoredCount == 0);
    EXPECT(sPutDigitsCount == 0);
    printf("CUSTOM_TERRAIN_HUD_DEFAULT_CONTROL_PASS\n");
#endif
    return 0;
}
""",
                encoding="utf-8",
            )
            for mode, extra_defs, data_tu, marker in (
                (
                    "grado_hud",
                    ["-DTEST_GRADO_PROVIDER=1"],
                    ROOT / "examples/restoration-of-grado/providers/expansion_custom_terrain_data.c",
                    "CUSTOM_TERRAIN_HUD_GRADO_PASS",
                ),
                (
                    "default_hud",
                    [],
                    ROOT / "src/data/expansion_custom_terrain_data.c",
                    "CUSTOM_TERRAIN_HUD_DEFAULT_CONTROL_PASS",
                ),
            ):
                exe_hud = td_path / f"test_{mode}"
                cp_hud = subprocess.run(
                    common_flags + extra_defs + [
                        "-ffunction-sections", "-fdata-sections", "-Wl,--gc-sections",
                        str(hud_driver),
                        str(ROOT / "src/player_interface.c"),
                        str(ROOT / "src/expansion_custom_terrain.c"),
                        str(data_tu),
                        str(gen_dir / "data_movecost.c"),
                        str(gen_dir / "data_terrainstats.c"),
                        "-o", str(exe_hud),
                    ],
                    cwd=ROOT,
                    capture_output=True,
                    text=True,
                    check=False,
                )
                self.assertEqual(cp_hud.returncode, 0, f"{mode} HUD compile failed:\n{cp_hud.stderr}")
                r_hud = subprocess.run([str(exe_hud)], capture_output=True, text=True, check=False)
                self.assertEqual(r_hud.returncode, 0, r_hud.stdout + r_hud.stderr)
                self.assertIn(marker, r_hud.stdout)

            # Verify verify_m10_slice._load_terrain_constants maps 0x41 -> TERRAIN_CUSTOM_0 (never TERRAIN_COUNT)
            import importlib.util
            m10_spec = importlib.util.spec_from_file_location(
                "verify_m10_slice", ROOT / "examples/restoration-of-grado/m10/verify_m10_slice.py"
            )
            assert m10_spec is not None and m10_spec.loader is not None
            m10_mod = importlib.util.module_from_spec(m10_spec)
            m10_spec.loader.exec_module(m10_mod)
            _, by_id = m10_mod._load_terrain_constants(ROOT)
            self.assertEqual(by_id[0x41], "TERRAIN_CUSTOM_0")
            self.assertEqual(by_id[0x42], "TERRAIN_CUSTOM_1")

            # Exercise REAL src/minimap.c GetMinimapTileAt + GetMinimapConnectKindAt under BOTH Grado and default providers!
            minimap_driver = td_path / "minimap_driver.c"
            minimap_driver.write_text(
                r"""
#include "global.h"
#include <stdio.h>
#include <string.h>
#include "bm.h"
#include "bmmap.h"
#include "bmunit.h"
#include "hardware.h"
#include "minimap.h"
#include "expansion_custom_terrain.h"

struct PlaySt gPlaySt;
struct BmSt gBmSt;
struct Vec2 gBmMapSize;
static u8 sGrid[8][8];
static u8 * sRows[8];
u8 ** gBmMapTerrain = sRows;
u8 ** gBmMapUnit = NULL;
u8 ** gBmMapFog = NULL;
u8 gGenericBuffer[0x2000];
u16 gPaletteBuffer[0x200];
struct LCDControlBuffer gLCDControlBuffer;
u16 gBG0TilemapBuffer[0x400];
u16 gBG1TilemapBuffer[0x400];
u16 gBG2TilemapBuffer[0x400];
u16 gBG3TilemapBuffer[0x400];
u8 gGfx_MinimapTiles[16] = { 0 };
u16 gPal_MinimapTiles[16] = { 0 };
struct KeyStatusBuffer * gKeyStatusPtr = NULL;

void Decompress(const void * src, void * dst) { (void)src; (void)dst; }
void CopyToPaletteBuffer(const void * src, int off, int sz) { (void)src; (void)off; (void)sz; }
void BG_Fill(void * dst, int val) { (void)dst; (void)val; }
void BG_EnableSyncByMask(int mask) { (void)mask; }
void BG_SetPosition(u16 bg, u16 x, u16 y) { (void)bg; (void)x; (void)y; }
void SetBlendConfig(u16 a, u8 b, u8 c, u8 d) { (void)a; (void)b; (void)c; (void)d; }
void SetBlendTargetA(int a, int b, int c, int d, int e) { (void)a; (void)b; (void)c; (void)d; (void)e; }
void SetBlendTargetB(int a, int b, int c, int d, int e) { (void)a; (void)b; (void)c; (void)d; (void)e; }
void SetBlendBackdropA(int a) { (void)a; }
void SetBlendBackdropB(int b) { (void)b; }
void LockGame(void) {}
void UnlockGame(void) {}
void Proc_Break(ProcPtr p) { (void)p; }
ProcPtr Proc_Start(const struct ProcCmd * scr, ProcPtr p) { (void)scr; (void)p; return NULL; }
void PlaySoundEffect(int s) { (void)s; }
void CpuFastSet(const void * s, void * d, u32 m) { (void)s; (void)d; (void)m; }
struct Unit * GetUnit(int id) { (void)id; return NULL; }
void PutSprite(int l, int x, int y, const u16 * o, int o2) { (void)l; (void)x; (void)y; (void)o; (void)o2; }
void SetBackgroundTileDataOffset(int bg, int off) { (void)bg; (void)off; }
void SetBackgroundMapDataOffset(int bg, int off) { (void)bg; (void)off; }
void BG_SetControlBit(int bg, int bit) { (void)bg; (void)bit; }
int GetUnitFogViewRange(struct Unit * u) { (void)u; return 0; }
int GetChapterVisionRange(void) { return 0; }

#define EXPECT(cond) do { \
    if (!(cond)) { fprintf(stderr, "MINIMAP FAIL line %d: %s\n", __LINE__, #cond); return 1; } \
} while (0)

int main(void)
{
    int i;
    memset(sGrid, TERRAIN_FLOOR_REGULAR, sizeof(sGrid));
    for (i = 0; i < 8; ++i)
        sRows[i] = sGrid[i];

    /* Place Bookshelf (TERRAIN_CUSTOM_0) adjacent to a vanilla Wall (TERRAIN_WALL_REGULAR) on the right
     * and another Bookshelf below; place Study Desk (TERRAIN_CUSTOM_1) and inactive TERRAIN_CUSTOM_2. */
    sGrid[2][2] = TERRAIN_CUSTOM_0;
    sGrid[2][3] = TERRAIN_WALL_REGULAR;
    sGrid[3][2] = TERRAIN_CUSTOM_0;
    sGrid[4][4] = TERRAIN_CUSTOM_1;
    sGrid[5][5] = TERRAIN_CUSTOM_2;

#ifdef TEST_GRADO_PROVIDER
    /* Bookshelf connects to Wall at (3,2) [+2] and Bookshelf at (2,3) [+8] -> mask 10 (0x0A), tile = 0x2A! */
    EXPECT(GetMinimapTileAt(2, 2) == 0x20 + 0x0A);
    /* Adjacent vanilla Wall at (3,2) connects left to Bookshelf at (2,2) [+1] -> tile = 0x21! */
    EXPECT(GetMinimapTileAt(3, 2) == 0x20 + 0x01);
    /* Study Desk renders as Floor (0x0C)! */
    EXPECT(GetMinimapTileAt(4, 4) == 0x0C);
    /* Inactive slot renders as TERRAIN_NONE (0)! */
    EXPECT(GetMinimapTileAt(5, 5) == 0);
    printf("CUSTOM_TERRAIN_MINIMAP_GRADO_PASS\n");
#else
    /* Default empty control: custom slots fall back to TERRAIN_NONE (tile 0) and do not connect to vanilla wall */
    EXPECT(GetMinimapTileAt(2, 2) == 0);
    EXPECT(GetMinimapTileAt(3, 2) == 0x20);
    EXPECT(GetMinimapTileAt(4, 4) == 0);
    printf("CUSTOM_TERRAIN_MINIMAP_DEFAULT_CONTROL_PASS\n");
#endif
    return 0;
}
""",
                encoding="utf-8",
            )
            for mode, extra_defs, data_tu, marker in (
                (
                    "grado_minimap",
                    ["-DTEST_GRADO_PROVIDER=1"],
                    ROOT / "examples/restoration-of-grado/providers/expansion_custom_terrain_data.c",
                    "CUSTOM_TERRAIN_MINIMAP_GRADO_PASS",
                ),
                (
                    "default_minimap",
                    [],
                    ROOT / "src/data/expansion_custom_terrain_data.c",
                    "CUSTOM_TERRAIN_MINIMAP_DEFAULT_CONTROL_PASS",
                ),
            ):
                exe_mm = td_path / f"test_{mode}"
                cp_mm = subprocess.run(
                    common_flags + extra_defs + [
                        "-ffunction-sections", "-fdata-sections", "-Wl,--gc-sections",
                        str(minimap_driver),
                        str(ROOT / "src/minimap.c"),
                        str(ROOT / "src/expansion_custom_terrain.c"),
                        str(data_tu),
                        str(gen_dir / "data_movecost.c"),
                        str(gen_dir / "data_terrainstats.c"),
                        "-o", str(exe_mm),
                    ],
                    cwd=ROOT,
                    capture_output=True,
                    text=True,
                    check=False,
                )
                self.assertEqual(cp_mm.returncode, 0, f"{mode} minimap compile failed:\n{cp_mm.stderr}")
                r_mm = subprocess.run([str(exe_mm)], capture_output=True, text=True, check=False)
                self.assertEqual(r_mm.returncode, 0, r_mm.stdout + r_mm.stderr)
                self.assertIn(marker, r_mm.stdout)


if __name__ == "__main__":
    unittest.main()
