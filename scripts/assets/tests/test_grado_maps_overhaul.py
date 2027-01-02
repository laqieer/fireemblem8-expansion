"""Regression tests for Restoration of Grado 22-chapter map, tileset, event, and enemy-name overhaul (TC-GRADO-MAPS-001, TC-GRADO-MAPS-002)."""

from collections import deque
import heapq
import json
from pathlib import Path
import re
import struct
import subprocess
import sys
import unittest
import xml.etree.ElementTree as ET

from PIL import Image


ROOT = Path(__file__).resolve().parents[3]
GRADO = ROOT / "examples/restoration-of-grado"
MAP_LAYOUT_DIR = ROOT / "graphics/map/layout/grado"
CHAPTERDATA_C = GRADO / "providers/chapterdata.c"
CHARACTERS_JSON = GRADO / "data/characters.json"
ROSTER_H = GRADO / "include/grado_roster.h"
CHAR_CONST_H = ROOT / "include/constants/characters.h"

TILE_CONFIG_ID_TO_NUM = {
    3: 1,
    16: 2,
    26: 3,
    48: 4,
    62: 5,
    68: 6,
    97: 8,
    123: 10,
}

# Expected authentic FE8 tileset tuples (obj1Id, obj2Id, paletteId, tileConfigId, objAnimId)
EXPECTED_TILESETS = {
    "CH00":    (121, 0, 122, 123,  0),
    "CH01":    (  1, 0,   2,   3,  5),
    "CH02":    (121, 0, 122, 123,  0),
    "CH03":    (  1, 0,  56,   3,  5),
    "CH04":    (  1, 0,  76,   3,  5),
    "CH05":    (121, 0, 122, 123,  0),
    "CH05X":   (121, 0, 230, 123,  0),
    "CH06":    ( 14, 0,  15,  16, 18),
    "CH07":    ( 46, 0,  47,  48,  0),
    "CH08":    ( 66, 0,  67,  68,  5),
    "CH09":    ( 14, 0,  15,  16, 18),
    "CH10":    (121, 0, 122, 123,  0),
    "CH11":    (  1, 0,  76,   3,  5),
    "CH12":    (121, 0, 230, 123,  0),
    "CH13":    (  1, 0,  56,   3,  5),
    "CH14":    ( 14, 0,  15,  16, 18),
    "CH15":    ( 14, 0, 114,  16, 18),
    "CH16":    (  1, 0,  91,   3,  5),
    "CH17":    (121, 0, 230, 123,  0),
    "CH18":    (121, 0, 122, 123,  0),
    "CH18X":   (121, 0, 230, 123,  0),
    "CHFINAL": ( 95, 0,  96,  97,  0),
}

CHAPTER_DIMS = {
    "CH00": (16, 12), "CH01": (17, 12), "CH02": (16, 12), "CH03": (17, 13),
    "CH04": (18, 13), "CH05": (17, 12), "CH05X": (15, 11), "CH06": (24, 16),
    "CH07": (22, 17), "CH08": (24, 18), "CH09": (22, 16), "CH10": (22, 16),
    "CH11": (26, 17), "CH12": (24, 17), "CH13": (24, 18), "CH14": (25, 18),
    "CH15": (24, 16), "CH16": (26, 18), "CH17": (26, 18), "CH18": (26, 18),
    "CH18X": (24, 17), "CHFINAL": (26, 20),
}

# Broken TC1 autotiles from the legacy maps: 3 (fence-bar grass), 20 & 21 (diagonal water cliffs)
BROKEN_TC1_METATILES = frozenset({3, 20, 21})

MONSTER_CLASSES = frozenset({
    "CLASS_REVENANT", "CLASS_ENTOUMBED", "CLASS_BONEWALKER", "CLASS_BONEWALKER_BOW",
    "CLASS_WIGHT", "CLASS_WIGHT_BOW", "CLASS_BAEL", "CLASS_ELDER_BAEL",
    "CLASS_CYCLOPS", "CLASS_MAUTHE_DOOG", "CLASS_GWYLLGI", "CLASS_TARVOS",
    "CLASS_MAELDUIN", "CLASS_MOGALL", "CLASS_ARCH_MOGALL", "CLASS_GORGON",
    "CLASS_GARGOYLE", "CLASS_DEATHGOYLE", "CLASS_DRACO_ZOMBIE", "CLASS_PHANTOM",
})

IMPASSABLE_FOOT_TERRAINS = frozenset({
    "TERRAIN_NONE", "TERRAIN_WALL_REGULAR", "TERRAIN_WALL_DAMAGED", "TERRAIN_ROOF",
    "TERRAIN_CLIFF", "TERRAIN_PEAK", "TERRAIN_SEA", "TERRAIN_LAKE", "TERRAIN_WATER",
    "TERRAIN_FENCE_REGULAR", "TERRAIN_FENCE_32", "TERRAIN_THICKET", "TERRAIN_DOOR",
    "TERRAIN_BRACE", "TERRAIN_TILE_2C", "TERRAIN_TILE_2E", "TERRAIN_BONE",
    "TERRAIN_CUSTOM_0",
})


def _tile_config_path(tc_num: int) -> Path:
    grado_p = ROOT / f"graphics/map/grado/TileConfiguration{tc_num}.S"
    return grado_p if grado_p.is_file() else (ROOT / f"graphics/map/TileConfiguration{tc_num}.S")


def _object_type_png_path(tc_num: int) -> Path:
    grado_p = ROOT / f"graphics/map/grado/ObjectType{tc_num}.png"
    return grado_p if grado_p.is_file() else (ROOT / f"graphics/map/ObjectType{tc_num}.png")


def load_tile_quads(tc_num: int) -> list[tuple[int, int, int, int]]:
    text = _tile_config_path(tc_num).read_text(encoding="utf-8")
    quads = [
        tuple((int(tok.strip(), 0) & 0x0FFF) for tok in m.group(1).split(","))
        for m in re.finditer(r"\bmetatile\s+([^\n]+)", text)
    ]
    assert len(quads) == 1024, f"TileConfiguration{tc_num}.S expected 1024 metatiles, got {len(quads)}"
    return quads


_PNG_4BPP_CACHE: dict[Path, bytes] = {}


def load_object_type_4bpp_from_png(png_path: Path) -> bytes:
    cached = _PNG_4BPP_CACHE.get(png_path)
    if cached is not None:
        return cached
    with Image.open(png_path) as im:
        if im.mode not in ("L", "P"):
            raise ValueError(f"{png_path} expected grayscale L or indexed P PNG, got {im.mode}")
        w, h = im.size
        mode = im.mode
        px = im.tobytes()
    out = bytearray()
    for ty in range(0, h, 8):
        for tx in range(0, w, 8):
            for row in range(8):
                base = (ty + row) * w + tx
                for col in range(0, 8, 2):
                    if mode == "P":
                        lo = px[base + col] & 0x0F
                        hi = px[base + col + 1] & 0x0F
                    else:
                        lo = 15 - (px[base + col] >> 4)
                        hi = 15 - (px[base + col + 1] >> 4)
                    out.append(lo | (hi << 4))
    data = bytes(out)
    _PNG_4BPP_CACHE[png_path] = data
    return data


def build_vanilla_fe8_directional_edges(
    tile_configs: dict[int, list[str]],
    quads_by_tc: dict[int, list[tuple[int, int, int, int]]],
) -> tuple[dict[int, set[tuple[tuple[int, int], tuple[int, int]]]], dict[int, set[tuple[tuple[int, int], tuple[int, int]]]]]:
    horiz_ok: dict[int, set[tuple[tuple[int, int], tuple[int, int]]]] = {n: set() for n in quads_by_tc}
    vert_ok: dict[int, set[tuple[tuple[int, int], tuple[int, int]]]] = {n: set() for n in quads_by_tc}

    for tc_num, qs in quads_by_tc.items():
        tcs = tile_configs[tc_num]
        for mt, (tl, tr, bl, br) in enumerate(qs):
            if tcs[mt] == "TERRAIN_NONE":
                continue
            horiz_ok[tc_num].add(((tl, bl), (tr, br)))
            vert_ok[tc_num].add(((tl, tr), (bl, br)))

    def _ingest_grid(tc_num: int, grid: list[list[int]]) -> None:
        qs = quads_by_tc[tc_num]
        h, w = len(grid), len(grid[0])
        for y in range(h):
            for x in range(w):
                tl1, tr1, bl1, br1 = qs[grid[y][x]]
                if x + 1 < w:
                    tl2, _tr2, bl2, _br2 = qs[grid[y][x + 1]]
                    horiz_ok[tc_num].add(((tr1, br1), (tl2, bl2)))
                if y + 1 < h:
                    tl2, tr2, _bl2, _br2 = qs[grid[y + 1][x]]
                    vert_ok[tc_num].add(((bl1, br1), (tl2, tr2)))

    c8b = (ROOT / "src/data/data_8B363C.c").read_text(encoding="utf-8")
    arr_m = re.search(r"gChapterDataAssetTable\[\]\s*=\s*\{(.*?)\n\};", c8b, re.DOTALL)
    assert arr_m is not None
    asset_syms = [
        re.sub(r"/\*.*?\*/", "", tok).strip()
        for tok in arr_m.group(1).split(",")
        if re.sub(r"/\*.*?\*/", "", tok).strip()
    ]
    ch_settings = json.loads((ROOT / "src/data/chapter_settings.json").read_text(encoding="utf-8"))["chapters"]

    mc_asm = (ROOT / "src/data/map/data_map_change.s").read_text(encoding="utf-8")
    mc_arrays: dict[str, list[int]] = {}
    cur_lbl: str | None = None
    for ln in mc_asm.splitlines():
        lm = re.match(r"^([A-Za-z0-9_]+):", ln)
        if lm:
            cur_lbl = lm.group(1)
            mc_arrays.setdefault(cur_lbl, [])
        elif cur_lbl and (".2byte" in ln or ".short" in ln):
            directive = ".2byte" if ".2byte" in ln else ".short"
            mc_arrays[cur_lbl].extend(
                int(t.strip(), 0)
                for t in ln.split(directive, 1)[1].split("@")[0].split(",")
                if t.strip()
            )

    for ch in ch_settings:
        mp = ch["map"]
        tc_id = mp["tileConfigId"]
        if tc_id not in TILE_CONFIG_ID_TO_NUM:
            continue
        tc_num = TILE_CONFIG_ID_TO_NUM[tc_id]
        main_sym = asset_syms[mp["mainLayerId"]]
        mar_p = ROOT / f"graphics/map/layout/{main_sym}.mar"
        json_p = ROOT / f"graphics/map/layout/{main_sym}.json"
        if not mar_p.exists() or not json_p.exists():
            continue
        meta = json.loads(json_p.read_text(encoding="utf-8"))
        w, h = int(meta["width"]), int(meta["height"])
        raw = mar_p.read_bytes()
        base = [[struct.unpack_from("<H", raw, 2 * (y * w + x))[0] >> 5 for x in range(w)] for y in range(h)]
        _ingest_grid(tc_num, base)
        chg_id = mp["changeLayerId"]
        if 0 < chg_id < len(asset_syms):
            chg_json = ROOT / f"src/data/map/change/{asset_syms[chg_id]}.json"
            if chg_json.exists():
                for mc in json.loads(chg_json.read_text(encoding="utf-8")).get("changes", []):
                    vals = mc_arrays.get(mc["tiles"], []) if isinstance(mc["tiles"], str) else mc["tiles"]
                    if not vals:
                        continue
                    g2 = [r[:] for r in base]
                    ox, oy, xs, ys = mc["x"], mc["y"], mc["w"], mc["h"]
                    for idx, val in enumerate(vals):
                        if val != 0 and 0 <= ox + idx % xs < w and 0 <= oy + idx // xs < h:
                            g2[oy + idx // xs][ox + idx % xs] = val >> 2
                    _ingest_grid(tc_num, g2)

    for extra_tc, extra_sym in (
        *[(8, f"LagdouRuins{i}Map") for i in range(1, 11)],
    ):
        mar_p = ROOT / f"graphics/map/layout/{extra_sym}.mar"
        json_p = ROOT / f"graphics/map/layout/{extra_sym}.json"
        if mar_p.exists() and json_p.exists():
            meta = json.loads(json_p.read_text(encoding="utf-8"))
            w, h = int(meta["width"]), int(meta["height"])
            raw = mar_p.read_bytes()
            _ingest_grid(
                extra_tc,
                [[struct.unpack_from("<H", raw, 2 * (y * w + x))[0] >> 5 for x in range(w)] for y in range(h)],
            )
    return horiz_ok, vert_ok


def load_tile_config(tc_num: int) -> list[str]:
    text = _tile_config_path(tc_num).read_text(encoding="utf-8")
    terrains = [
        tok.strip()
        for m in re.finditer(r"\.byte\s+([^\n]+)", text)
        for tok in m.group(1).split(",")
        if tok.strip()
    ]
    assert len(terrains) == 1024, f"TileConfiguration{tc_num}.S expected 1024 terrains, got {len(terrains)}"
    return terrains


def parse_chapter_tilesets() -> dict[str, tuple[int, int, int, int, int]]:
    text = CHAPTERDATA_C.read_text(encoding="utf-8")
    out: dict[str, tuple[int, int, int, int, int]] = {}
    for m in re.finditer(
        r"static\s+const\s+struct\s+ROMChapterData\s+sGradoCh([A-Za-z0-9]+)ChapterData\s*=\s*\{(.*?)\n\};",
        text,
        re.DOTALL,
    ):
        key = "CH" + m.group(1).upper()
        body = m.group(2)
        def _field(name: str, default: int = 0) -> int:
            fm = re.search(rf"\.{name}\s*=\s*(\d+)", body)
            return int(fm.group(1)) if fm else default
        out[key] = (
            _field("obj1Id"),
            _field("obj2Id"),
            _field("paletteId"),
            _field("tileConfigId"),
            _field("objAnimId"),
        )
    return out


def load_map_metatiles(ch_key: str) -> list[list[int]]:
    w, h = CHAPTER_DIMS[ch_key]
    if ch_key == "CH02":
        tree = ET.parse(GRADO / "assets/maps/CH02.tmx")
        root = tree.getroot()
        assert int(root.attrib["width"]) == w and int(root.attrib["height"]) == h
        data_el = root.find("./layer/data")
        assert data_el is not None and data_el.text is not None
        gids = [int(tok.strip()) for tok in data_el.text.replace("\n", ",").split(",") if tok.strip()]
        assert len(gids) == w * h
        # Tiled GID is 1-based over the 32x32 tileset grid; Grado TMX stores (metatile << 2) + 1
        return [[(gids[y * w + x] - 1) >> 2 for x in range(w)] for y in range(h)]
    raw = (MAP_LAYOUT_DIR / f"{ch_key}.mar").read_bytes()
    assert len(raw) == 2 * w * h, f"{ch_key}.mar byte length {len(raw)} != {2 * w * h}"
    return [[struct.unpack_from("<H", raw, 2 * (y * w + x))[0] >> 5 for x in range(w)] for y in range(h)]


def expand_map_change_cells(
    ox: int,
    oy: int,
    xs: int,
    ys: int,
    vals: list[int],
) -> list[tuple[int, int, int]]:
    assert xs > 0 and ys > 0 and len(vals) == xs * ys, (
        f"MapChange at ({ox},{oy}) size {xs}x{ys} has {len(vals)} tiles"
    )
    return [
        (ox + (idx % xs), oy + (idx // xs), raw_tile)
        for idx, raw_tile in enumerate(vals)
        if raw_tile != 0
    ]


def parse_map_change_tiles() -> dict[str, list[tuple[int, int, int, int, str, list[int]]]]:
    text = CHAPTERDATA_C.read_text(encoding="utf-8")
    macros: dict[str, int] = {}
    for m in re.finditer(r"#define\s+(GRADO_TC[A-Za-z0-9_]+)\s+(0x[0-9A-Fa-f]+|\d+)", text):
        macros[m.group(1)] = int(m.group(2), 0)

    tile_arrays: dict[str, list[int]] = {}
    for m in re.finditer(
        r"static\s+const\s+u16\s+(sGrado[A-Za-z0-9_]+)\[\]\s*=\s*\{([^}]+)\};",
        text,
    ):
        vals = []
        for raw_tok in m.group(2).split(","):
            tok = re.sub(r"/\*.*?\*/", "", raw_tok).strip()
            if not tok:
                continue
            vals.append(macros[tok] if tok in macros else int(tok, 0))
        tile_arrays[m.group(1)] = vals

    changes_by_ch: dict[str, list[tuple[int, int, int, int, str, list[int]]]] = {}
    for m in re.finditer(
        r"static\s+const\s+struct\s+MapChange\s+sGradoCh([A-Za-z0-9]+)MapChanges\[\]\s*=\s*\{(.*?)\n\};",
        text,
        re.DOTALL,
    ):
        key = "CH" + m.group(1).upper()
        entries = []
        for em in re.finditer(
            r"\.id\s*=\s*(-?\d+).*?\.xOrigin\s*=\s*(\d+).*?\.yOrigin\s*=\s*(\d+)"
            r".*?\.xSize\s*=\s*(\d+).*?\.ySize\s*=\s*(\d+).*?\.data\s*=\s*([A-Za-z0-9_]+)",
            m.group(2),
            re.DOTALL,
        ):
            cid = int(em.group(1))
            if cid < 0:
                continue
            arr_name = em.group(6)
            entries.append((
                int(em.group(2)),
                int(em.group(3)),
                int(em.group(4)),
                int(em.group(5)),
                arr_name,
                tile_arrays[arr_name],
            ))
        changes_by_ch[key] = entries
    return changes_by_ch


def parse_unit_arrays(ev_text: str) -> list[tuple[str, list[dict[str, object]]]]:
    clean = re.sub(r"/\*.*?\*/", "", ev_text, flags=re.DOTALL)
    clean = re.sub(r"//[^\n]*", "", clean)
    arrays: list[tuple[str, list[dict[str, object]]]] = []
    for m in re.finditer(
        r"static\s+const\s+struct\s+UnitDefinition\s+([A-Za-z0-9_]+)\[\]\s*=\s*\{(.*?)\n\};",
        clean,
        re.DOTALL,
    ):
        arr_name = m.group(1)
        body = m.group(2)
        blocks: list[str] = []
        depth = 0
        start = -1
        for idx, ch in enumerate(body):
            if ch == "{":
                if depth == 0:
                    start = idx
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0 and start >= 0:
                    blocks.append(body[start : idx + 1])
                    start = -1
        units: list[dict[str, object]] = []
        for blk in blocks:
            fm = re.search(r"\.allegiance\s*=\s*(FACTION_ID_[A-Z]+)", blk)
            clm = re.search(r"\.classIndex\s*=\s*(CLASS_[A-Z0-9_]+)", blk)
            xm = re.search(r"\.xPosition\s*=\s*(\d+)", blk)
            ym = re.search(r"\.yPosition\s*=\s*(\d+)", blk)
            if not (fm and clm and xm and ym):
                # Sentinel terminator `{ 0 }`
                continue
            cm = re.search(r"\.charIndex\s*=\s*([A-Za-z0-9_]+)", blk)
            lm = re.search(r"\.level\s*=\s*(\d+)", blk)
            alm = re.search(r"\.autolevel\s*=\s*TRUE", blk)
            aim = re.search(r"\.ai\s*=\s*\{([^}]*)\}", blk)
            itm = re.search(r"\.items\s*=\s*\{([^}]*)\}", blk)
            ai_toks = [t.strip() for t in aim.group(1).split(",") if t.strip()] if aim else []
            item_toks = [t.strip() for t in itm.group(1).split(",") if t.strip()] if itm else []
            units.append({
                "char": cm.group(1) if cm else "0",
                "class": clm.group(1),
                "faction": fm.group(1),
                "level": int(lm.group(1)) if lm else 1,
                "autolevel": bool(alm),
                "x": int(xm.group(1)),
                "y": int(ym.group(1)),
                "ai": ai_toks,
                "items": item_toks,
            })
        arrays.append((arr_name, units))
    return arrays


def parse_location_events(ch_key: str) -> dict[tuple[int, int], set[str]]:
    ev_path = GRADO / "src" / f"{ch_key.lower()}_events.c"
    text = ev_path.read_text(encoding="utf-8")
    coords: dict[tuple[int, int], set[str]] = {}
    for hm in re.finditer(r"\b(House|Village)\s*\([^,]+,[^,]+,\s*(\d+)\s*,\s*(\d+)\s*\)", text):
        kind = hm.group(1).upper()
        coords.setdefault((int(hm.group(2)), int(hm.group(3))), set()).add(kind)
    for cm in re.finditer(r"\bChest\s*\([^,]+,\s*(\d+)\s*,\s*(\d+)\s*\)", text):
        coords.setdefault((int(cm.group(1)), int(cm.group(2))), set()).add("CHEST")
    for lm in re.finditer(
        r"\bLOCA\s*\([^,]+,[^,]+,\s*(\d+)\s*,\s*(\d+)\s*,\s*(TILE_COMMAND_[A-Z0-9_]+)\s*\)",
        text,
    ):
        cmd = lm.group(3)
        kind = "CHEST" if "CHEST" in cmd else ("VILLAGE" if "VISIT" in cmd else cmd)
        coords.setdefault((int(lm.group(1)), int(lm.group(2))), set()).add(kind)
    return coords


def resolve_char_ids() -> dict[str, int]:
    ids: dict[str, int] = {}
    cur = 0
    for line in CHAR_CONST_H.read_text(encoding="utf-8").splitlines():
        m = re.match(r"\s*(CHARACTER_[A-Z0-9_]+)\s*=\s*(0x[0-9A-Fa-f]+|\d+)", line)
        if m:
            cur = int(m.group(2), 0)
            ids[m.group(1)] = cur
            cur += 1
    for line in ROSTER_H.read_text(encoding="utf-8").splitlines():
        m = re.match(r"\s*(GRADO_CHAR_[A-Z0-9_]+)\s*=\s*(0x[0-9A-Fa-f]+|\d+|CHARACTER_[A-Z0-9_]+)", line)
        if m:
            rhs = m.group(2)
            ids[m.group(1)] = ids[rhs] if rhs in ids else int(rhs, 0)
    return ids


class GradoMapsOverhaulTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.tilesets = parse_chapter_tilesets()
        cls.tile_configs = {tc_num: load_tile_config(tc_num) for tc_num in set(TILE_CONFIG_ID_TO_NUM.values())}
        cls.tile_quads = {tc_num: load_tile_quads(tc_num) for tc_num in cls.tile_configs}
        cls.horiz_edges_ok, cls.vert_edges_ok = build_vanilla_fe8_directional_edges(
            cls.tile_configs, cls.tile_quads
        )

    def test_all_22_chapters_use_authentic_setting_matched_tilesets(self) -> None:
        self.assertEqual(set(self.tilesets.keys()), set(EXPECTED_TILESETS.keys()))
        for ch_key, expected in EXPECTED_TILESETS.items():
            with self.subTest(chapter=ch_key):
                self.assertEqual(self.tilesets[ch_key], expected)
        # Verify all 9 Grado Capital/Keep/Sanctum/Crypt indoor chapters use canonical Grado Keep TC10 (#722)
        for indoor_ch in ("CH00", "CH02", "CH05", "CH05X", "CH10", "CH12", "CH17", "CH18", "CH18X"):
            self.assertEqual(self.tilesets[indoor_ch][0], 121, f"{indoor_ch} must use Grado Keep ObjectType10 (121)")
            self.assertEqual(self.tilesets[indoor_ch][3], 123, f"{indoor_ch} must use Grado Keep TileConfiguration10 (123)")
            self.assertIn(self.tilesets[indoor_ch][2], (122, 230), f"{indoor_ch} must use MapPalette18 (122) or AnotherShrinePalette (230)")

    def test_tc_grado_map_lore_001_nation_palace_tilesets_and_canonical_grado_keep_alignment(self) -> None:
        """TC-GRADO-MAP-LORE-001 (#722): enforce nation-consistent Grado Keep / Dark Shrine tilesets
        across all 9 Grado indoor chapters, recurring Assembly Hall consistency (CH02 == CH18),
        rejection of foreign kingdom palace tilesets, and vanilla TC10 negative control."""
        grado_keep_halls = ("CH00", "CH02", "CH05", "CH10", "CH18")
        grado_dark_shrines = ("CH05X", "CH12", "CH17", "CH18X")
        forbidden_foreign_palaces = {
            (60, 61, 62): "Jehanna Hall",
            (24, 72, 26): "Castle Renais",
            (24, 87, 26): "Rausten Court",
            (24, 25, 26): "Renvall",
            (24, 185, 26): "Lagdou Ruins F8",
        }

        def _audit_map_lore_001(
            tilesets: dict[str, tuple[int, int, int, int]],
            tc10_terrains: list[str],
            ch02_grid: list[list[int]],
        ) -> list[str]:
            errs: list[str] = []
            for ch_key in grado_keep_halls:
                tup = tilesets[ch_key]
                triple = (tup[0], tup[2], tup[3])
                if triple in forbidden_foreign_palaces:
                    errs.append(f"{ch_key} uses foreign palace tileset {forbidden_foreign_palaces[triple]} {triple}")
                if triple != (121, 122, 123):
                    errs.append(f"{ch_key} must use Grado Keep (121, 122, 123), got {triple}")
            for ch_key in grado_dark_shrines:
                tup = tilesets[ch_key]
                triple = (tup[0], tup[2], tup[3])
                if triple in forbidden_foreign_palaces:
                    errs.append(f"{ch_key} uses foreign palace tileset {forbidden_foreign_palaces[triple]} {triple}")
                if triple != (121, 230, 123):
                    errs.append(f"{ch_key} must use Grado Dark Shrine (121, 230, 123), got {triple}")
            if tilesets["CH02"] != tilesets["CH18"]:
                errs.append(f"CH02 {tilesets['CH02']} != CH18 {tilesets['CH18']} (Grado Imperial Assembly Hall mismatch)")
            if tc10_terrains[1020] != "TERRAIN_ARMORY":
                errs.append(f"TC10 metatile 1020 must be TERRAIN_ARMORY, got {tc10_terrains[1020]}")
            if ch02_grid[10][1] != 1020:
                errs.append(f"CH02 (1,10) expected metatile 1020, got {ch02_grid[10][1]}")
            return errs

        ch02 = load_map_metatiles("CH02")
        self.assertEqual(_audit_map_lore_001(self.tilesets, self.tile_configs[10], ch02), [])

        # Project-scoped Armory extension at metatile 1020 lives strictly in graphics/map/grado/TileConfiguration10.S;
        # vanilla graphics/map/TileConfiguration10.S keeps metatile 1020 as TERRAIN_NONE (negative control).
        vanilla_tc10 = [
            tok.strip()
            for m in re.finditer(r"\.byte\s+([^\n]+)", (ROOT / "graphics/map/TileConfiguration10.S").read_text(encoding="utf-8"))
            for tok in m.group(1).split(",")
            if tok.strip()
        ]
        self.assertEqual(vanilla_tc10[1020], "TERRAIN_NONE")
        self.assertTrue(
            any("TERRAIN_ARMORY" in e for e in _audit_map_lore_001(self.tilesets, vanilla_tc10, ch02)),
            "Vanilla TileConfiguration10.S (metatile 1020 == TERRAIN_NONE) must fail closed",
        )

        # Negative controls: pre-#722 foreign-nation indoor assignments and CH02/CH18 divergence must fail closed
        for bad_ch, bad_tup, label in (
            ("CH00", (60, 0, 61, 62), "Jehanna Hall"),
            ("CH02", (60, 0, 61, 62), "Jehanna Hall"),
            ("CH05", (24, 0, 25, 26), "Renvall"),
            ("CH05X", (24, 0, 87, 26), "Rausten Court"),
            ("CH12", (24, 0, 72, 26), "Castle Renais"),
            ("CH17", (24, 0, 185, 26), "Lagdou Ruins F8"),
        ):
            bad_ts = dict(self.tilesets)
            bad_ts[bad_ch] = bad_tup
            errs = _audit_map_lore_001(bad_ts, self.tile_configs[10], ch02)
            self.assertTrue(
                any(bad_ch in e and label in e for e in errs),
                f"Expected foreign-palace rejection for {bad_ch} -> {label}, got {errs}",
            )

        bad_div = dict(self.tilesets)
        bad_div["CH18"] = (121, 0, 230, 123)
        self.assertTrue(any("CH02" in e and "CH18" in e for e in _audit_map_lore_001(bad_div, self.tile_configs[10], ch02)))

    def test_all_22_maps_and_map_changes_resolve_valid_terrains_without_broken_tc1_tiles(self) -> None:
        map_changes = parse_map_change_tiles()
        for ch_key, tup in EXPECTED_TILESETS.items():
            tc_num = TILE_CONFIG_ID_TO_NUM[tup[3]]
            terrains = self.tile_configs[tc_num]
            grid = load_map_metatiles(ch_key)
            with self.subTest(chapter=ch_key, tc=tc_num):
                for y, row in enumerate(grid):
                    for x, mt in enumerate(row):
                        self.assertGreaterEqual(mt, 0)
                        self.assertLess(mt, 1024, f"{ch_key} ({x},{y}) metatile {mt} out of range")
                        self.assertNotEqual(
                            terrains[mt],
                            "TERRAIN_NONE",
                            f"{ch_key} ({x},{y}) metatile {mt} resolves to TERRAIN_NONE in TC{tc_num}",
                        )
                        if tc_num == 1:
                            self.assertNotIn(
                                mt,
                                BROKEN_TC1_METATILES,
                                f"{ch_key} ({x},{y}) still uses legacy broken TC1 metatile {mt}",
                            )

                w, h = CHAPTER_DIMS[ch_key]
                for ox, oy, xs, ys, arr_name, vals in map_changes.get(ch_key, []):
                    cells = expand_map_change_cells(ox, oy, xs, ys, vals)
                    self.assertTrue(cells, f"{ch_key} MapChange {arr_name} at ({ox},{oy}) must replace at least one tile")
                    for mx, my, raw_tile in cells:
                        self.assertTrue(0 <= mx < w and 0 <= my < h, f"{ch_key} {arr_name} cell ({mx},{my}) out of bounds")
                        self.assertEqual(raw_tile & 3, 0, f"{ch_key} {arr_name} raw tile 0x{raw_tile:04X} not 4-aligned")
                        mt = raw_tile >> 2
                        self.assertLess(mt, 1024)
                        self.assertNotEqual(
                            terrains[mt],
                            "TERRAIN_NONE",
                            f"{ch_key} MapChange {arr_name} at ({mx},{my}) metatile {mt} is TERRAIN_NONE in TC{tc_num}",
                        )
        # Verify 2D vertical MapChange indexing (e.g. CH05 1x2 indoor closure at (3,1) targets (3,2), not (4,1))
        self.assertEqual(expand_map_change_cells(3, 1, 1, 2, [0x0000, 0x0CD0]), [(3, 2, 0x0CD0)])

    def test_every_placed_house_village_and_chest_has_matching_location_event(self) -> None:
        for ch_key, tup in EXPECTED_TILESETS.items():
            tc_num = TILE_CONFIG_ID_TO_NUM[tup[3]]
            terrains = self.tile_configs[tc_num]
            grid = load_map_metatiles(ch_key)
            loc_events = parse_location_events(ch_key)
            with self.subTest(chapter=ch_key):
                for y, row in enumerate(grid):
                    for x, mt in enumerate(row):
                        terr = terrains[mt]
                        if terr == "TERRAIN_HOUSE":
                            kinds = loc_events.get((x, y), set())
                            self.assertTrue(
                                bool(kinds & {"HOUSE", "VILLAGE"}),
                                f"{ch_key} placed TERRAIN_HOUSE at ({x},{y}) has no Visit/House event (found {kinds})",
                            )
                        elif terr == "TERRAIN_VILLAGE_REGULAR":
                            kinds = loc_events.get((x, y), set())
                            self.assertTrue(
                                bool(kinds & {"VILLAGE", "HOUSE"}),
                                f"{ch_key} placed TERRAIN_VILLAGE_REGULAR at ({x},{y}) has no Village event (found {kinds})",
                            )
                        elif terr == "TERRAIN_CHEST_FULL":
                            kinds = loc_events.get((x, y), set())
                            self.assertIn(
                                "CHEST",
                                kinds,
                                f"{ch_key} placed TERRAIN_CHEST_FULL at ({x},{y}) has no Chest event (found {kinds})",
                            )

    def test_reported_chapter_map_and_event_overhauls(self) -> None:
        # CH-00: zero dead-end cracked walls on Grado Keep TC10
        tc10 = self.tile_configs[10]
        ch00 = load_map_metatiles("CH00")
        damaged_ch00 = [
            (x, y)
            for y, row in enumerate(ch00)
            for x, mt in enumerate(row)
            if tc10[mt] == "TERRAIN_WALL_DAMAGED"
        ]
        self.assertEqual(damaged_ch00, [], f"CH-00 must have zero dead-end cracked walls, found {damaged_ch00}")

        # CH-01: central House at (8,5) is TERRAIN_HOUSE
        tc1 = self.tile_configs[1]
        ch01 = load_map_metatiles("CH01")
        self.assertEqual(tc1[ch01[5][8]], "TERRAIN_HOUSE")

        # CH-02: (14,5) is a real full chest with clean floor beside it and registered MapChange at (14,5)
        ch02 = load_map_metatiles("CH02")
        self.assertEqual(tc10[ch02[5][14]], "TERRAIN_CHEST_FULL")
        self.assertEqual(tc10[ch02[5][15]], "TERRAIN_FLOOR_REGULAR")
        ch02_changes = parse_map_change_tiles().get("CH02", [])
        self.assertTrue(
            any(ox == 14 and oy == 5 and xs == 1 and ys == 1 for ox, oy, xs, ys, _, _ in ch02_changes),
            f"CH-02 must register a 1x1 MapChange at (14,5), found {ch02_changes}",
        )

        # CH-04: West-escape highway at (0,3..5) is paved TERRAIN_ROAD + trilingual guidance
        ch04 = load_map_metatiles("CH04")
        for wy in (3, 4, 5):
            self.assertEqual(tc1[ch04[wy][0]], "TERRAIN_ROAD", f"CH-04 West escape tile (0,{wy}) must be paved road")
        for locale in ("en", "ja", "zh-Hans"):
            cat = json.loads((GRADO / f"text/catalog.{locale}.json").read_text(encoding="utf-8"))
            msgs = cat["strings"]
            self.assertIn("SCN-CH00-OPEN-01.OBJECTIVE_NOTICE", msgs)
            self.assertIn("SCN-CH04-OPEN-01.NARRATION", msgs)
            self.assertTrue(
                any(kw in msgs["SCN-CH04-OPEN-01.NARRATION"] for kw in ("west", "West", "西")),
                f"CH-04 {locale} opening notice must guide players to the West escape edge",
            )

        # CH-05 Lyon's Library: Grado Keep TC10 with indoor throne, steward stairwell, and 3 reachable vaults
        ch05 = load_map_metatiles("CH05")
        self.assertEqual(tc10[ch05[5][15]], "TERRAIN_THRONE")
        self.assertEqual(tc10[ch05[2][3]], "TERRAIN_STAIRS")
        for cx, cy in ((8, 2), (13, 1), (13, 10)):
            self.assertEqual(tc10[ch05[cy][cx]], "TERRAIN_CHEST_FULL")
        # BFS reachability from deploy (2,6) to all 3 vaults, steward (3,2), and throne (15,5)
        w, h = CHAPTER_DIMS["CH05"]
        seen = {(2, 6)}
        q = deque([(2, 6)])
        while q:
            x, y = q.popleft()
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                nx, ny = x + dx, y + dy
                if 0 <= nx < w and 0 <= ny < h and (nx, ny) not in seen:
                    if tc10[ch05[ny][nx]] not in IMPASSABLE_FOOT_TERRAINS:
                        seen.add((nx, ny))
                        q.append((nx, ny))
        for target in ((8, 2), (13, 1), (13, 10), (3, 2), (15, 5)):
            self.assertIn(target, seen, f"CH-05 target {target} unreachable from (2,6)")

    def test_runtime_event_rewards_via_native_m1_m2_harnesses(self) -> None:
        # Execute real compiled EventScr bytecode via M1 & M2 native C harnesses:
        # - CH-00 EventScr_GradoCh00_Ending for 0/1/2/3 Cortege survivors + full-inventory convoy overflow
        # - CH-01 (8,5) House Visit idempotent ITEM_LANCE_JAVELIN + full-inventory convoy overflow
        # - CH-02 (14,5) Chest ITEM_BOOSTER_HP + idempotency + convoy overflow + Chest Key + MapChange
        # - CH-04 EventScr_GradoCh04_Ending for 0/1/2/3/4 evacuated civilians + full-inventory convoy overflow
        m1_cp = subprocess.run(
            [sys.executable, str(GRADO / "m1/verify_m1_slice.py"), "check-native"],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=False,
            timeout=120,
        )
        self.assertEqual(m1_cp.returncode, 0, f"M1 native harness failed:\n{m1_cp.stdout}\n{m1_cp.stderr}")
        m1_data = json.loads(m1_cp.stdout)
        m1_native = m1_data.get("native", m1_data)
        self.assertTrue(m1_native["ch00_cortege_reward_tiers_verified"])
        self.assertTrue(m1_native["ch02_chest_reward_verified"])

        m2_cp = subprocess.run(
            [sys.executable, str(GRADO / "m2/verify_m2_slice.py"), "check-native"],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=False,
            timeout=120,
        )
        self.assertEqual(m2_cp.returncode, 0, f"M2 native harness failed:\n{m2_cp.stdout}\n{m2_cp.stderr}")
        m2_data = json.loads(m2_cp.stdout)
        m2_native = m2_data.get("native", m2_data)
        self.assertTrue(m2_native["ch01_house_javelin_verified"])
        self.assertTrue(m2_native["ch04_evac_reward_tiers_verified"])

    def test_enemy_faction_names_match_monster_brigand_and_human_classes(self) -> None:
        char_ids = resolve_char_ids()
        data = json.loads(CHARACTERS_JSON.read_text(encoding="utf-8"))
        by_num: dict[int, dict] = {}
        for c in data["characters"]:
            if "characterId" in c:
                by_num[int(c["characterId"])] = c
            elif c.get("character") in char_ids:
                by_num[char_ids[c["character"]]] = c

        # Stock FE8 localized nameTextIds:
        # 0x0255 = Monster/魔物, 0x02DE = Brigand/山贼, 0x02C5 = Thief/盗贼,
        # 0x02C6 = Mercenary/佣兵, 0x024D = Soldier/古拉德兵, 0x024E = Remnant/古拉德残部, 0x0267 = Link-Arena Enemy
        MONSTER_NAME_ID = 0x0255
        BRIGAND_NAME_ID = 0x02DE
        SOLDIER_OR_GENERIC_BAD_IDS = {0x024D, 0x024E, 0x0251, 0x0267}

        # Verify zero generic enemy slots (0x85..0xAA) still carry Link-Arena Enemy (0x0267)
        for num in range(0x85, 0xAB):
            if num in by_num:
                self.assertNotEqual(
                    int(by_num[num]["nameTextId"]),
                    0x0267,
                    f"Enemy slot 0x{num:02X} must not use Link-Arena Enemy text 0x0267",
                )

        # Audit every FACTION_ID_RED UnitDefinition across all 22 chapters (supports nested .items/.ai braces)
        checked_units = 0
        unit_block_re = re.compile(
            r"\{(?:[^{}]|\{[^{}]*\})*FACTION_ID_RED(?:[^{}]|\{[^{}]*\})*\}",
            re.DOTALL,
        )
        for ch_key in EXPECTED_TILESETS:
            ev_path = GRADO / "src" / f"{ch_key.lower()}_events.c"
            text = ev_path.read_text(encoding="utf-8")
            for block in unit_block_re.finditer(text):
                b = block.group(0)
                cm = re.search(r"\.charIndex\s*=\s*([A-Za-z0-9_]+)", b)
                clm = re.search(r"\.classIndex\s*=\s*(CLASS_[A-Z0-9_]+)", b)
                if not cm or not clm:
                    continue
                cname, cls_name = cm.group(1), clm.group(1)
                cid = char_ids[cname] if cname in char_ids else int(cname, 0)
                if cid not in by_num:
                    continue
                checked_units += 1
                name_id = int(by_num[cid]["nameTextId"])
                if cls_name in MONSTER_CLASSES:
                    # Named bosses (e.g. BOSS-DREAM / BOSS-NEWLYON) keep unique names; generic slots 0x80+ must say Monster
                    if cid >= 0x80:
                        self.assertEqual(
                            name_id,
                            MONSTER_NAME_ID,
                            f"{ch_key}: monster {cname} (0x{cid:02X}, {cls_name}) has nameTextId=0x{name_id:04X}, expected 0x0255 (Monster)",
                        )
                        self.assertNotIn(name_id, SOLDIER_OR_GENERIC_BAD_IDS)
                elif cls_name == "CLASS_BRIGAND":
                    if cid >= 0x80:
                        self.assertEqual(
                            name_id,
                            BRIGAND_NAME_ID,
                            f"{ch_key}: brigand {cname} (0x{cid:02X}, {cls_name}) has nameTextId=0x{name_id:04X}, expected 0x02DE (Brigand)",
                        )
                        self.assertNotIn(name_id, SOLDIER_OR_GENERIC_BAD_IDS)
                else:
                    # Human non-monster enemy slots must not be labeled Monster (0x0255)
                    # (dark-magic phantom/dream echo slots CH05X_PHANTOM & CHFINAL_ECHO_FOE are explicitly phantoms)
                    if cid >= 0x80 and cname not in ("GRADO_CHAR_CH05X_PHANTOM", "GRADO_CHAR_CHFINAL_ECHO_FOE"):
                        self.assertNotEqual(
                            name_id,
                            MONSTER_NAME_ID,
                            f"{ch_key}: human {cname} (0x{cid:02X}, {cls_name}) must not use Monster nameTextId 0x0255",
                        )

        self.assertGreaterEqual(checked_units, 120, "Expected to audit >=120 red UnitDefinitions across 22 chapters")

    def test_tc_grado_maps_002_coherent_multitile_landmarks_shops_and_tile_diversity(self) -> None:
        map_changes = parse_map_change_tiles()
        expected_village_templates: dict[int, tuple[tuple[int, ...], ...]] = {
            # Vanilla FE8 TC1 Plains 3x3 gated village (rows top-to-bottom, gate at bottom-center)
            1: ((807, 808, 809), (839, 840, 841), (871, 872, 873)),
            # Vanilla FE8 TC2 Town 3x2 gated village (Ch9Eirika / Ch13Eirika town-house block)
            2: ((808, 806, 807), (840, 838, 839)),
            # Vanilla FE8 TC6 Desert 3x3 gated village (Ch15 Jehanna oasis village)
            6: ((949, 950, 951), (981, 982, 983), (1013, 1014, 1015)),
        }

        expected_oasis_2x2 = ((660, 597), (692, 629))
        structural_terrains = frozenset({
            "TERRAIN_RIVER", "TERRAIN_WATER", "TERRAIN_SEA", "TERRAIN_LAKE", "TERRAIN_BRIDGE_REGULAR",
            "TERRAIN_WALL_REGULAR", "TERRAIN_WALL_DAMAGED", "TERRAIN_BRACE", "TERRAIN_ROOF",
            "TERRAIN_FENCE_REGULAR", "TERRAIN_FENCE_32", "TERRAIN_MOUNTAIN", "TERRAIN_PEAK", "TERRAIN_CLIFF",
        })
        stamp_landmarks = frozenset({
            "TERRAIN_HOUSE", "TERRAIN_CHEST_FULL", "TERRAIN_FORT", "TERRAIN_THRONE", "TERRAIN_PILLAR",
            "TERRAIN_GATE_CASTLE", "TERRAIN_TILE_2E", "TERRAIN_VILLAGE_REGULAR", "TERRAIN_VENDOR",
            "TERRAIN_ARMORY", "TERRAIN_ARENA_REGULAR", "TERRAIN_CUSTOM_0", "TERRAIN_CUSTOM_1",
        })

        def _audit_landmark_grid(
            ch_key: str,
            tc_num: int,
            grid: list[list[int]],
            ch_mcs: list[tuple[int, int, int, int, str, list[int]]],
        ) -> list[str]:
            errs: list[str] = []
            terrains = self.tile_configs[tc_num]
            quads = self.tile_quads[tc_num]
            horiz_ok = self.horiz_edges_ok[tc_num]
            vert_ok = self.vert_edges_ok[tc_num]
            h = len(grid)
            w = len(grid[0])
            distinct_mts = {mt for row in grid for mt in row}
            if len(distinct_mts) < 15:
                errs.append(f"{ch_key} has only {len(distinct_mts)} distinct metatiles (< 15)")
            if tc_num == 10:
                for y, row in enumerate(grid):
                    for x, mt in enumerate(row):
                        if terrains[mt] == "TERRAIN_NONE":
                            errs.append(f"{ch_key} ({x},{y}) uses invalid TERRAIN_NONE metatile {mt} in indoor TC10")

            landmark_cells: set[tuple[int, int]] = set()
            oasis_covered: set[tuple[int, int]] = set()
            for y, row in enumerate(grid):
                for x, mt in enumerate(row):
                    terr = terrains[mt]
                    if terr in stamp_landmarks:
                        landmark_cells.add((x, y))
                    if terr == "TERRAIN_THRONE" and tc_num in (2, 3):
                        for dy in range(-2, 1):
                            for dx in range(-1, 2):
                                landmark_cells.add((x + dx, y + dy))
                    if terr == "TERRAIN_ARENA_REGULAR" and tc_num == 2:
                        for dy in range(-2, 1):
                            for dx in range(-1, 2):
                                landmark_cells.add((x + dx, y + dy))
                    if terr == "TERRAIN_GATE_CASTLE" and tc_num in (2, 6):
                        for dy in range(-2, 1):
                            for dx in range(-1, 2):
                                landmark_cells.add((x + dx, y + dy))
                    if terr == "TERRAIN_LAKE" and tc_num == 6 and (x, y) not in oasis_covered:
                        if x + 1 >= w or y + 1 >= h:
                            errs.append(f"{ch_key} incomplete desert oasis at ({x},{y})")
                        else:
                            actual_oasis = ((grid[y][x], grid[y][x + 1]), (grid[y + 1][x], grid[y + 1][x + 1]))
                            if actual_oasis != expected_oasis_2x2:
                                errs.append(f"{ch_key} oasis at ({x},{y}) {actual_oasis} != {expected_oasis_2x2}")
                            for ody in (0, 1):
                                for odx in (0, 1):
                                    oasis_covered.add((x + odx, y + ody))
                                    landmark_cells.add((x + odx, y + ody))
                    if terr == "TERRAIN_VILLAGE_REGULAR" and tc_num != 3:
                        if tc_num not in expected_village_templates:
                            errs.append(f"{ch_key} unexpected outdoor village tileset TC{tc_num}")
                            continue
                        tmpl = expected_village_templates[tc_num]
                        th = len(tmpl)
                        if not (1 <= x <= w - 2 and (th - 1) <= y <= h - 1):
                            errs.append(f"{ch_key} village gate ({x},{y}) lacks room for 3x{th} village block")
                            continue
                        actual_rows = tuple(
                            tuple(grid[vy][vx] for vx in range(x - 1, x + 2))
                            for vy in range(y - (th - 1), y + 1)
                        )
                        if actual_rows != tmpl:
                            errs.append(
                                f"{ch_key} village at ({x},{y}) rows {actual_rows} != expected 3x{th} template {tmpl}"
                            )
                        for dy_off, r_mts in enumerate(actual_rows):
                            for dx_off, vmt in enumerate(r_mts):
                                vy_cell = y - (th - 1) + dy_off
                                vx_cell = x - 1 + dx_off
                                want_t = "TERRAIN_VILLAGE_REGULAR" if (vx_cell, vy_cell) == (x, y) else "TERRAIN_TILE_2E"
                                if terrains[vmt] != want_t:
                                    errs.append(
                                        f"{ch_key} village cell ({vx_cell},{vy_cell}) terrain {terrains[vmt]} != {want_t}"
                                    )
                        want_origin = (x - 1, y - (th - 1), 3, th)
                        matching_ruins = [
                            vals
                            for ox, oy, xs, ys, _, vals in ch_mcs
                            if (ox, oy, xs, ys) == want_origin
                            and all(v != 0 and terrains[v >> 2] == "TERRAIN_RUINS_REGULAR" for v in vals)
                        ]
                        if not matching_ruins:
                            errs.append(
                                f"{ch_key} village ({x},{y}) missing full 3x{th} TERRAIN_RUINS_REGULAR MapChange at {want_origin[:2]}"
                            )

            # Directional metatile 8x8 border-edge adjacency check across all non-landmark structural transitions
            for y in range(h):
                for x in range(w):
                    m1 = grid[y][x]
                    t1 = terrains[m1]
                    tl1, tr1, bl1, br1 = quads[m1]
                    if x + 1 < w and (x, y) not in landmark_cells and (x + 1, y) not in landmark_cells:
                        m2 = grid[y][x + 1]
                        t2 = terrains[m2]
                        tl2, _tr2, bl2, _br2 = quads[m2]
                        if ({t1, t2} & structural_terrains) and ((tr1, br1), (tl2, bl2)) not in horiz_ok:
                            errs.append(
                                f"{ch_key} broken horizontal transition at ({x},{y})->({x+1},{y}): {m1} ({t1}) -> {m2} ({t2})"
                            )
                    if y + 1 < h and (x, y) not in landmark_cells and (x, y + 1) not in landmark_cells:
                        m2 = grid[y + 1][x]
                        t2 = terrains[m2]
                        tl2, tr2, _bl2, _br2 = quads[m2]
                        if ({t1, t2} & structural_terrains) and ((bl1, br1), (tl2, tr2)) not in vert_ok:
                            errs.append(
                                f"{ch_key} broken vertical transition at ({x},{y})->({x},{y+1}): {m1} ({t1}) -> {m2} ({t2})"
                            )
            return errs

        for ch_key, tup in EXPECTED_TILESETS.items():
            tc_num = TILE_CONFIG_ID_TO_NUM[tup[3]]
            terrains = self.tile_configs[tc_num]
            grid = load_map_metatiles(ch_key)
            ch_mcs = map_changes.get(ch_key, [])
            with self.subTest(chapter=ch_key):
                self.assertEqual(_audit_landmark_grid(ch_key, tc_num, grid, ch_mcs), [])

                # Verify every Vendor(...) and Armory(...) event resolves to matching shop terrain (base or 2D MapChange)
                ev_text = (GRADO / "src" / f"{ch_key.lower()}_events.c").read_text(encoding="utf-8")
                for sm in re.finditer(r"\b(Vendor|Armory)\s*\([^,]+,\s*(\d+)\s*,\s*(\d+)\s*\)", ev_text):
                    skind = sm.group(1).upper()
                    sx, sy = int(sm.group(2)), int(sm.group(3))
                    want_terr = f"TERRAIN_{skind}"
                    base_terr = terrains[grid[sy][sx]]
                    if base_terr != want_terr:
                        mc_terrs = {
                            terrains[raw_tile >> 2]
                            for ox, oy, xs, ys, _, vals in ch_mcs
                            for mx, my, raw_tile in expand_map_change_cells(ox, oy, xs, ys, vals)
                            if (mx, my) == (sx, sy)
                        }
                        self.assertIn(
                            want_terr,
                            mc_terrs,
                            f"{ch_key} {skind} at ({sx},{sy}) has {base_terr} and no {want_terr} MapChange",
                        )

        # Negative controls:
        # 1. Swapping two roof tiles inside CH01's 3x3 village preserves all 9 distinct metatiles yet breaks arrangement
        bad_ch01_swap = [r[:] for r in load_map_metatiles("CH01")]
        bad_ch01_swap[2][4], bad_ch01_swap[2][6] = bad_ch01_swap[2][6], bad_ch01_swap[2][4]
        self.assertEqual(
            len({bad_ch01_swap[vy][vx] for vy in range(2, 5) for vx in range(4, 7)}),
            9,
        )
        self.assertTrue(_audit_landmark_grid("CH01", 1, bad_ch01_swap, map_changes["CH01"]))

        # 2. Swapping two roof tiles inside CH06's 3x2 town village preserves all 6 distinct metatiles yet breaks arrangement
        bad_ch06_swap = [r[:] for r in load_map_metatiles("CH06")]
        bad_ch06_swap[1][4], bad_ch06_swap[1][6] = bad_ch06_swap[1][6], bad_ch06_swap[1][4]
        self.assertTrue(_audit_landmark_grid("CH06", 2, bad_ch06_swap, map_changes["CH06"]))

        # 3. Regressing a 3x3 village pillage MapChange back to a partial 1x2 entry must fail closed
        truncated_ch01_mcs = [
            (5, 3, 1, 2, "sTruncated1x2", [0x0000, 0x0F20]) if (ox, oy) == (4, 2) else (ox, oy, xs, ys, nm, vs)
            for ox, oy, xs, ys, nm, vs in map_changes["CH01"]
        ]
        self.assertTrue(_audit_landmark_grid("CH01", 1, load_map_metatiles("CH01"), truncated_ch01_mcs))

        # 4. Indoor TC10 invalid TERRAIN_NONE metatile 0 on CH17 (valid TC10 baseline) must fail closed
        valid_ch17 = load_map_metatiles("CH17")
        self.assertEqual(_audit_landmark_grid("CH17", 10, valid_ch17, map_changes.get("CH17", [])), [])
        bad_ch17 = [r[:] for r in valid_ch17]
        bad_ch17[3][10] = 0
        self.assertTrue(
            any("TERRAIN_NONE" in e for e in _audit_landmark_grid("CH17", 10, bad_ch17, map_changes.get("CH17", [])))
        )

        # 5. Terrain-preserving broken directional transitions (same terrain, walkability, and >=15 diversity):
        # 5a. Swapping left riverbank (12,6) with right riverbank (13,6) on CH11 (both TERRAIN_RIVER)
        bad_ch11_river = [r[:] for r in load_map_metatiles("CH11")]
        self.assertEqual(self.tile_configs[1][bad_ch11_river[6][12]], "TERRAIN_RIVER")
        self.assertEqual(self.tile_configs[1][bad_ch11_river[6][13]], "TERRAIN_RIVER")
        bad_ch11_river[6][12], bad_ch11_river[6][13] = bad_ch11_river[6][13], bad_ch11_river[6][12]
        self.assertTrue(
            any("broken" in e for e in _audit_landmark_grid("CH11", 1, bad_ch11_river, map_changes.get("CH11", [])))
        )

        # 5b. Swapping incompatible mountain slope metatiles on CH01 (both TERRAIN_MOUNTAIN)
        bad_ch01_mtn = [r[:] for r in load_map_metatiles("CH01")]
        mtn_cells = [
            (x, y)
            for y in range(12)
            for x in range(17)
            if self.tile_configs[1][bad_ch01_mtn[y][x]] == "TERRAIN_MOUNTAIN"
        ]
        (mx1, my1), (mx2, my2) = mtn_cells[0], mtn_cells[-1]
        bad_ch01_mtn[my1][mx1], bad_ch01_mtn[my2][mx2] = bad_ch01_mtn[my2][mx2], bad_ch01_mtn[my1][mx1]
        self.assertTrue(
            any("broken" in e for e in _audit_landmark_grid("CH01", 1, bad_ch01_mtn, map_changes["CH01"]))
        )

        # 5c. Swapping incompatible indoor TC10 wall variants on CH05 (both structural wall/brace)
        bad_ch05_wall = [r[:] for r in load_map_metatiles("CH05")]
        tc10 = self.tile_configs[10]
        bad_ch05_wall[0][2], bad_ch05_wall[11][2] = 180, 256
        self.assertEqual(tc10[bad_ch05_wall[0][2]], "TERRAIN_WALL_REGULAR")
        self.assertEqual(tc10[bad_ch05_wall[11][2]], "TERRAIN_WALL_REGULAR")
        self.assertTrue(
            any("broken" in e for e in _audit_landmark_grid("CH05", 10, bad_ch05_wall, map_changes["CH05"]))
        )

    def test_tc_grado_maps_002_ground_infantry_reachability_and_zero_trapped_spawns(self) -> None:
        movecost_doc = json.loads((ROOT / "src/data/movecost.json").read_text(encoding="utf-8"))
        mov_tables_by_sym: dict[str, dict[str, int]] = {
            p["normal"]["symbol"]: p["normal"]["values"] for p in movecost_doc["profiles"]
        }
        foot_costs: dict[str, int] = mov_tables_by_sym["TerrainTable_MovCost_CommonT2Normal"]

        classes_doc = json.loads((ROOT / "src/data/classes.json").read_text(encoding="utf-8"))
        cls_mov_table: dict[str, dict[str, int]] = {}
        cls_base_mov: dict[str, int] = {}
        flyer_classes: set[str] = set()
        for row in classes_doc["classes"]:
            cid = row["class"]
            mct0 = (row.get("movCostTable") or [None])[0]
            if mct0 is not None:
                cls_mov_table[cid] = mov_tables_by_sym[mct0]
            cls_base_mov[cid] = int(row["base"]["mov"])
            if any(a in row.get("attributes", []) for a in ("CA_PEGASUS", "CA_WYVERN")) or cid in (
                "CLASS_GARGOYLE",
                "CLASS_DEATHGOYLE",
                "CLASS_DRACO_ZOMBIE",
            ):
                flyer_classes.add(cid)

        chdata_text = CHAPTERDATA_C.read_text(encoding="utf-8")

        def _is_initial_blue_deployment_array(arr_name: str) -> bool:
            return arr_name.endswith("DeploySlots") or arr_name == "sGradoCh00PlayerUnits"

        def _dijkstra_min_steps(
            base_terrs: list[list[str]],
            costs: dict[str, int],
            sx: int,
            sy: int,
            tx: int,
            ty: int,
        ) -> int:
            h = len(base_terrs)
            w = len(base_terrs[0])
            best = {(sx, sy): 0}
            pq = [(0, sx, sy)]
            while pq:
                d, x, y = heapq.heappoppq(pq) if hasattr(heapq, "heappoppq") else heapq.heappop(pq)
                if (x, y) == (tx, ty):
                    return d
                if d > best.get((x, y), 10**9):
                    continue
                for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                    nx, ny = x + dx, y + dy
                    if 0 <= nx < w and 0 <= ny < h:
                        step = costs.get(base_terrs[ny][nx], -1)
                        if step > 0:
                            nd = d + step
                            if nd < best.get((nx, ny), 10**9):
                                best[(nx, ny)] = nd
                                heapq.heappush(pq, (nd, nx, ny))
            return 10**9

        def _audit_chapter_walkability(
            ch_key: str,
            base_terrs: list[list[str]],
            unit_arrays: list[tuple[str, list[dict[str, object]]]],
            loc_events: dict[tuple[int, int], set[str]],
            shop_coords: list[tuple[int, int]],
            seize_xy: tuple[int, int] | None,
        ) -> list[str]:
            errs: list[str] = []
            h = len(base_terrs)
            w = len(base_terrs[0])
            blue_starts: list[tuple[int, int]] = []
            init_blue_units: list[tuple[int, int, str]] = []
            villages = [xy for xy, kinds in loc_events.items() if "VILLAGE" in kinds]

            for arr_name, units in unit_arrays:
                is_init_blue = _is_initial_blue_deployment_array(arr_name)
                for slot_idx, u in enumerate(units):
                    cls_id = str(u["class"])
                    fac = str(u["faction"])
                    ux, uy = int(u["x"]), int(u["y"])
                    if not (0 <= ux < w and 0 <= uy < h):
                        errs.append(f"{ch_key} {arr_name}[{slot_idx}] ({ux},{uy}) out of bounds")
                        continue
                    unit_costs = cls_mov_table[cls_id]
                    if unit_costs.get(base_terrs[uy][ux], -1) <= 0:
                        errs.append(
                            f"{ch_key} {arr_name}[{slot_idx}] ({cls_id}, {fac}) at ({ux},{uy}) stands on impassable {base_terrs[uy][ux]}"
                        )
                    if is_init_blue and fac == "FACTION_ID_BLUE":
                        init_blue_units.append((ux, uy, cls_id))
                        if cls_id not in flyer_classes and foot_costs.get(base_terrs[uy][ux], -1) > 0:
                            blue_starts.append((ux, uy))

            # Turn-1 Enemy Phase pillage counterplay guard: if an AI_B_04 / AI_B_05 brigand can reach a village
            # in <= MOV on Turn 1 Enemy Phase, at least one starting player slot must also be able to visit that
            # village on Turn 1 Player Phase beforehand.
            for arr_name, units in unit_arrays:
                for slot_idx, u in enumerate(units):
                    cls_id = str(u["class"])
                    fac = str(u["faction"])
                    ux, uy = int(u["x"]), int(u["y"])
                    ai = list(u["ai"])
                    if not (0 <= ux < w and 0 <= uy < h):
                        continue
                    if fac == "FACTION_ID_RED" and len(ai) >= 2 and ai[1] in ("AI_B_04", "AI_B_05"):
                        mov = cls_base_mov[cls_id]
                        unit_costs = cls_mov_table[cls_id]
                        for vx, vy in villages:
                            dist = _dijkstra_min_steps(base_terrs, unit_costs, ux, uy, vx, vy)
                            if dist <= mov:
                                turn1_player_can_visit = any(
                                    _dijkstra_min_steps(base_terrs, cls_mov_table[bcls], bx, by, vx, vy) <= cls_base_mov[bcls]
                                    for bx, by, bcls in init_blue_units
                                )
                                if not turn1_player_can_visit:
                                    errs.append(
                                        f"{ch_key} {arr_name}[{slot_idx}] pillager {cls_id} at ({ux},{uy}) reaches village ({vx},{vy}) in {dist} <= MOV {mov} on Turn 1 with zero player Turn-1 reach"
                                    )

            if not blue_starts:
                errs.append(f"{ch_key} defines zero initial ground deployment seeds")
                return errs

            seen = set(blue_starts)
            q = deque(blue_starts)
            while q:
                x, y = q.popleft()
                for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                    nx, ny = x + dx, y + dy
                    if 0 <= nx < w and 0 <= ny < h and (nx, ny) not in seen:
                        if foot_costs.get(base_terrs[ny][nx], -1) > 0:
                            seen.add((nx, ny))
                            q.append((nx, ny))

            for lx, ly in loc_events:
                if (lx, ly) not in seen:
                    errs.append(f"{ch_key} location event ({lx},{ly}) unreachable by ground infantry from initial deployment")
            for sx, sy in shop_coords:
                if (sx, sy) not in seen:
                    errs.append(f"{ch_key} shop ({sx},{sy}) unreachable by ground infantry from initial deployment")
            if seize_xy is not None and seize_xy not in seen:
                errs.append(f"{ch_key} Seize tile {seize_xy} unreachable by ground infantry from initial deployment")
            return errs

        for ch_key, tup in EXPECTED_TILESETS.items():
            tc_num = TILE_CONFIG_ID_TO_NUM[tup[3]]
            terrains = self.tile_configs[tc_num]
            grid = load_map_metatiles(ch_key)
            w, h = CHAPTER_DIMS[ch_key]
            base_terrs = [[terrains[grid[y][x]] for x in range(w)] for y in range(h)]

            ev_text = (GRADO / "src" / f"{ch_key.lower()}_events.c").read_text(encoding="utf-8")
            unit_arrays = parse_unit_arrays(ev_text)
            loc_events = parse_location_events(ch_key)
            shop_coords = [
                (int(sm.group(2)), int(sm.group(3)))
                for sm in re.finditer(r"\b(Vendor|Armory)\s*\([^,]+,\s*(\d+)\s*,\s*(\d+)\s*\)", ev_text)
            ]
            ch_suf = ch_key[2:].capitalize() if ch_key != "CHFINAL" else "Final"
            cdm = re.search(
                rf"sGradoCh{ch_suf}ChapterData\s*=\s*\{{(.*?)\n\}};",
                chdata_text,
                re.DOTALL | re.IGNORECASE,
            )
            seize_xy: tuple[int, int] | None = None
            if cdm and "GOAL_TYPE_SEIZE" in cdm.group(1):
                dx = re.search(r"\.destPosX\s*=\s*(\d+)", cdm.group(1))
                dy = re.search(r"\.destPosY\s*=\s*(\d+)", cdm.group(1))
                if dx and dy:
                    seize_xy = (int(dx.group(1)), int(dy.group(1)))

            with self.subTest(chapter=ch_key):
                if ch_key == "CH17":
                    deploy_dict = dict(unit_arrays)
                    self.assertEqual(len(deploy_dict["sGradoCh17DeploySlots"]), 11)
                self.assertEqual(
                    _audit_chapter_walkability(ch_key, base_terrs, unit_arrays, loc_events, shop_coords, seize_xy),
                    [],
                )

        # Negative controls exercising the exact _audit_chapter_walkability function:
        # 1. Mutating a non-first flat struct slot (slot 1 Duessel in sGradoCh17DeploySlots) onto impassable wall (0,0) must fail
        g17 = load_map_metatiles("CH17")
        b17 = [[self.tile_configs[3][g17[y][x]] for x in range(26)] for y in range(18)]
        u17 = [
            (
                nm,
                [
                    {**u, "x": 0, "y": 0} if (nm == "sGradoCh17DeploySlots" and idx == 1) else dict(u)
                    for idx, u in enumerate(us)
                ],
            )
            for nm, us in parse_unit_arrays((GRADO / "src/ch17_events.c").read_text(encoding="utf-8"))
        ]
        errs_slot2 = _audit_chapter_walkability("CH17", b17, u17, parse_location_events("CH17"), [], None)
        self.assertTrue(any("sGradoCh17DeploySlots[1]" in e for e in errs_slot2), errs_slot2)

        # 2. Walling off CH01 village (11,7) must fail even when sGradoCh01RevaJoin sits at (11,7) in ch01_events.c
        g01 = load_map_metatiles("CH01")
        b01_walled = [[self.tile_configs[1][g01[y][x]] for x in range(17)] for y in range(12)]
        for wx, wy in ((10, 7), (12, 7), (11, 6), (11, 8)):
            b01_walled[wy][wx] = "TERRAIN_WALL_REGULAR"
        u01_real = parse_unit_arrays((GRADO / "src/ch01_events.c").read_text(encoding="utf-8"))
        errs_walled = _audit_chapter_walkability("CH01", b01_walled, u01_real, parse_location_events("CH01"), [], None)
        self.assertTrue(any("(11,7) unreachable" in e for e in errs_walled), errs_walled)

        # 3. Placing CH01's AI_B_04 Brigand at (11,8) (1 step <= MOV 5 from village (11,7)) must fail Turn-1 counterplay guard
        b01_clean = [[self.tile_configs[1][g01[y][x]] for x in range(17)] for y in range(12)]
        u01_bad_brigand = [
            (
                nm,
                [
                    {**u, "x": 11, "y": 8, "ai": ["AI_A_00", "AI_B_04", "0", "0"]}
                    if (nm == "sGradoCh01EnemiesNormal" and idx == 1)
                    else dict(u)
                    for idx, u in enumerate(us)
                ],
            )
            for nm, us in u01_real
        ]
        errs_pillage = _audit_chapter_walkability("CH01", b01_clean, u01_bad_brigand, parse_location_events("CH01"), [], None)
        self.assertTrue(any("reaches village (11,7)" in e for e in errs_pillage), errs_pillage)

    def test_tc_grado_maps_003_indoor_outdoor_polish_desert_treasures_and_arena(self) -> None:
        clean_tc1_plains = frozenset({
            6, 38, 42, 43, 44, 45, 46, 47,
            64, 65, 66, 67, 70, 71, 72, 73, 74, 75, 76, 77, 78, 79, 80, 81, 82,
            96, 98, 99, 100, 102, 103, 104, 105, 106, 107, 108, 109, 110, 111, 112, 113, 114,
            128, 129, 130, 131, 132, 133, 134, 135, 136, 137, 138, 139, 140, 141, 142, 143,
            161, 162, 163, 164, 165, 166, 167, 168, 169, 170, 171, 172, 173, 174, 175,
            593, 624, 742, 743, 745, 774, 777,
        })
        expected_colosseum_3x3 = ((911, 877, 912), (678, 615, 680), (710, 647, 712))
        raw_tc4 = (ROOT / "graphics/map/TileConfiguration4.S").read_text(encoding="utf-8")
        tc4_mts = [
            tuple(int(t.strip(), 0) for t in m.split(","))
            for m in re.findall(r"\bmetatile\s+([^\n]+)", raw_tc4)
        ]
        tc10_shadow_casters = frozenset({
            "TERRAIN_WALL_REGULAR", "TERRAIN_WALL_DAMAGED", "TERRAIN_BRACE", "TERRAIN_DOOR",
            "TERRAIN_ROOF", "TERRAIN_THRONE", "TERRAIN_PILLAR", "TERRAIN_GATE_CASTLE",
            "TERRAIN_TILE_2C", "TERRAIN_TILE_2E", "TERRAIN_FENCE_REGULAR", "TERRAIN_FENCE_32",
            "TERRAIN_DARK", "TERRAIN_STAIRS", "TERRAIN_CHEST_FULL", "TERRAIN_CHEST_EMPTY",
            "TERRAIN_CUSTOM_0",
        })

        def _audit_maps_003(grids: dict[str, list[list[int]]]) -> list[str]:
            errs: list[str] = []
            # 0. All 22 maps: zero TERRAIN_WALL_DAMAGED (prevents 0-HP orphaned TRAP_OBSTACLEs without MapChange)
            for ch_all, tup in EXPECTED_TILESETS.items():
                tc_cur = self.tile_configs[TILE_CONFIG_ID_TO_NUM[tup[3]]]
                for y, row in enumerate(grids[ch_all]):
                    for x, mt in enumerate(row):
                        if tc_cur[mt] == "TERRAIN_WALL_DAMAGED":
                            errs.append(f"{ch_all} ({x},{y}) uses TERRAIN_WALL_DAMAGED {mt} without obstacle HP/MapChange")

            # 1. All 9 TC10 indoor maps: no unbacked directional shadow floor tiles (416=left shadow, 418=top shadow)
            #    on either the base map OR any post-MapChange grid.
            tc10 = self.tile_configs[10]
            map_changes = parse_map_change_tiles()

            def _check_tc10_shadows(label: str, g10: list[list[int]]) -> None:
                for y, row in enumerate(g10):
                    for x, mt in enumerate(row):
                        if mt == 416 and not (x > 0 and tc10[g10[y][x - 1]] in tc10_shadow_casters):
                            errs.append(f"{label} ({x},{y}) unbacked left-shadow floor tile 416")
                        if mt == 418 and not (y > 0 and tc10[g10[y - 1][x]] in tc10_shadow_casters):
                            errs.append(f"{label} ({x},{y}) unbacked top-shadow floor tile 418")

            for ch_tc10 in ("CH00", "CH02", "CH05", "CH05X", "CH10", "CH12", "CH17", "CH18", "CH18X"):
                g10 = grids[ch_tc10]
                _check_tc10_shadows(ch_tc10, g10)
                for ox, oy, xs, ys, mc_name, mc_vals in map_changes.get(ch_tc10, []):
                    g_post = [r[:] for r in g10]
                    for dy in range(ys):
                        for dx in range(xs):
                            val = mc_vals[dy * xs + dx]
                            if val != 0:
                                g_post[oy + dy][ox + dx] = val >> 2
                    _check_tc10_shadows(f"{ch_tc10}[post-{mc_name}]", g_post)

            # 2. TC1 outdoor maps + CH07 (TC4): zero crater/dirt blemish metatiles & subpalette-2 green continuity on CH07
            tc1 = self.tile_configs[1]
            for ch_tc1 in ("CH01", "CH03", "CH04", "CH11", "CH13", "CH16"):
                for y, row in enumerate(grids[ch_tc1]):
                    for x, mt in enumerate(row):
                        if tc1[mt] == "TERRAIN_PLAINS" and mt not in clean_tc1_plains:
                            errs.append(f"{ch_tc1} ({x},{y}) uses crater/dirt blemish metatile {mt}")
            tc4 = self.tile_configs[4]
            for y, row in enumerate(grids["CH07"]):
                for x, mt in enumerate(row):
                    if tc4[mt] == "TERRAIN_PLAINS" and not all(((c >> 12) & 0xF) == 2 for c in tc4_mts[mt]):
                        errs.append(f"CH07 ({x},{y}) uses non-meadow subpalette plains metatile {mt}")

            # 3. TC10 Grado Keep / Dark Shrine indoor maps: zero TERRAIN_HOUSE / TERRAIN_NONE, indoor STAIRS/PILLAR/THRONE
            #    visit & seize landmarks intact (#722)
            tc10 = self.tile_configs[10]
            for ch_tc10 in ("CH00", "CH02", "CH05", "CH05X", "CH10", "CH12", "CH17", "CH18", "CH18X"):
                g = grids[ch_tc10]
                for y, row in enumerate(g):
                    for x, mt in enumerate(row):
                        if tc10[mt] == "TERRAIN_HOUSE":
                            errs.append(f"{ch_tc10} ({x},{y}) uses outdoor TERRAIN_HOUSE {mt} in indoor TC10")
                        if tc10[mt] == "TERRAIN_NONE":
                            errs.append(f"{ch_tc10} ({x},{y}) uses invalid TERRAIN_NONE {mt} in indoor TC10")

            for ch_st, sx, sy in (("CH05", 3, 2), ("CH05X", 7, 8), ("CH18", 22, 14)):
                if tc10[grids[ch_st][sy][sx]] != "TERRAIN_STAIRS":
                    errs.append(f"{ch_st} ({sx},{sy}) expected TERRAIN_STAIRS, got {tc10[grids[ch_st][sy][sx]]}")
            if tc10[grids["CH17"][2][13]] != "TERRAIN_PILLAR":
                errs.append(f"CH17 (13,2) Prayer Stele expected TERRAIN_PILLAR, got {tc10[grids['CH17'][2][13]]}")
            if tc10[grids["CH10"][13][10]] != "TERRAIN_PILLAR":
                errs.append(f"CH10 (10,13) expected TERRAIN_PILLAR instead of floating half-throne, got {tc10[grids['CH10'][13][10]]}")
            for ch_th, tx, ty in (("CH00", 4, 3), ("CH02", 14, 1), ("CH05", 15, 5), ("CH05X", 11, 2), ("CH10", 10, 2), ("CH12", 12, 2), ("CH18", 13, 2), ("CH18X", 12, 2)):
                if tc10[grids[ch_th][ty][tx]] != "TERRAIN_THRONE":
                    errs.append(f"{ch_th} ({tx},{ty}) expected TERRAIN_THRONE, got {tc10[grids[ch_th][ty][tx]]}")

            # 4. TC2 town maps: enclosed indoor throne/pillar/chest halls (CH06, CH14, CH15) with zero indoor-floor-to-outdoor leaks + 3x3 Colosseum (CH09)
            tc2 = self.tile_configs[2]
            for ch_tc2_all in ("CH06", "CH09", "CH14", "CH15"):
                g2 = grids[ch_tc2_all]
                h2, w2 = len(g2), len(g2[0])
                for y in range(h2):
                    for x in range(w2):
                        if tc2[g2[y][x]] == "TERRAIN_FLOOR_REGULAR":
                            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                                nx, ny = x + dx, y + dy
                                if 0 <= nx < w2 and 0 <= ny < h2 and tc2[g2[ny][nx]] in {"TERRAIN_PLAINS", "TERRAIN_ROAD"}:
                                    errs.append(f"{ch_tc2_all} ({x},{y}) indoor floor {g2[y][x]} leaks into outdoor {tc2[g2[ny][nx]]} at ({nx},{ny})")
            for ch_tc2, tx, ty, want_t in (
                ("CH06", 22, 8, "TERRAIN_THRONE"),
                ("CH14", 22, 2, "TERRAIN_PILLAR"),
                ("CH15", 21, 7, "TERRAIN_THRONE"),
            ):
                g = grids[ch_tc2]
                if tc2[g[ty][tx]] != want_t:
                    errs.append(f"{ch_tc2} ({tx},{ty}) expected indoor {want_t}, got {tc2[g[ty][tx]]}")
                if want_t == "TERRAIN_THRONE" and tc2[g[ty - 1][tx]] != "TERRAIN_WALL_REGULAR":
                    errs.append(f"{ch_tc2} ({tx},{ty}) throne lacks north wall backing")
                adj_terrs = {tc2[g[ty + dy][tx + dx]] for dx, dy in ((1, 0), (-1, 0), (0, 1)) if 0 <= tx + dx < len(g[0]) and 0 <= ty + dy < len(g)}
                if adj_terrs & {"TERRAIN_PLAINS", "TERRAIN_ROAD"}:
                    errs.append(f"{ch_tc2} ({tx},{ty}) Seize landmark still touches outdoor terrain {adj_terrs}")
            for ch_tc2, cx, cy in (("CH14", 21, 2), ("CH15", 20, 2)):
                g = grids[ch_tc2]
                adj_terrs = {tc2[g[cy + dy][cx + dx]] for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1))}
                if adj_terrs & {"TERRAIN_PLAINS", "TERRAIN_ROAD"}:
                    errs.append(f"{ch_tc2} ({cx},{cy}) chest still touches outdoor terrain {adj_terrs}")

            g09 = grids["CH09"]
            actual_arena = tuple(tuple(g09[12 + dy][18 + dx] for dx in range(3)) for dy in range(3))
            if actual_arena != expected_colosseum_3x3:
                errs.append(f"CH09 (18..20,12..14) Colosseum {actual_arena} != {expected_colosseum_3x3}")
            if tc2[g09[14][19]] != "TERRAIN_ARENA_REGULAR":
                errs.append(f"CH09 (19,14) expected TERRAIN_ARENA_REGULAR, got {tc2[g09[14][19]]}")

            return errs

        real_grids = {ch: load_map_metatiles(ch) for ch in EXPECTED_TILESETS}
        self.assertEqual(_audit_maps_003(real_grids), [])

        # Execute M3 native C harness to prove all 5 CH08 Desert Hidden Treasures + indoor TC3 VisitCommandUsability
        m3_cp = subprocess.run(
            [sys.executable, str(GRADO / "m3/verify_m3_slice.py"), "check-native"],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=False,
            timeout=120,
        )
        self.assertEqual(m3_cp.returncode, 0, f"M3 native harness failed:\n{m3_cp.stdout}\n{m3_cp.stderr}")

        # Negative controls:
        # 1. Reintroducing a TC1 crater blemish (196) on CH04 or unbacked TC10 shadow on CH02 must fail
        bad_crater = {k: [r[:] for r in g] for k, g in real_grids.items()}
        bad_crater["CH04"][8][5] = 196
        self.assertTrue(any("CH04 (5,8)" in e for e in _audit_maps_003(bad_crater)))
        bad_tc10_shadow = {k: [r[:] for r in g] for k, g in real_grids.items()}
        bad_tc10_shadow["CH02"][5][7] = 416
        self.assertTrue(any("unbacked left-shadow" in e for e in _audit_maps_003(bad_tc10_shadow)))
        # Post-MapChange negative control: a 1x1 CH17 stele change that leaves (14,2)==416 unbacked must fail closed
        bad_stele_post = {k: [r[:] for r in g] for k, g in real_grids.items()}
        bad_stele_post["CH17"][2][13] = 75  # TERRAIN_FLOOR_MAGIC without clearing (14,2) west-shadow 416
        self.assertTrue(
            any("CH17 (14,2) unbacked left-shadow" in e for e in _audit_maps_003(bad_stele_post))
        )

        # 2. Reintroducing invalid TERRAIN_NONE (0) on CH05 (3,2) or breaking CH18 Throne must fail
        bad_none = {k: [r[:] for r in g] for k, g in real_grids.items()}
        bad_none["CH05"][2][3] = 0
        self.assertTrue(any("TERRAIN_NONE" in e for e in _audit_maps_003(bad_none)))

        # 3. Replacing CH05's Throne (15,5) or CH18's Throne (13,2) with floor must fail
        bad_throne = {k: [r[:] for r in g] for k, g in real_grids.items()}
        bad_throne["CH05"][5][15] = 515
        self.assertTrue(any("CH05 (15,5) expected TERRAIN_THRONE" in e for e in _audit_maps_003(bad_throne)))
        bad_ch18_th = {k: [r[:] for r in g] for k, g in real_grids.items()}
        bad_ch18_th["CH18"][2][13] = 515
        self.assertTrue(any("CH18 (13,2) expected TERRAIN_THRONE" in e for e in _audit_maps_003(bad_ch18_th)))

        # 4. Clipping CH09's 3x3 Colosseum must fail
        bad_arena = {k: [r[:] for r in g] for k, g in real_grids.items()}
        bad_arena["CH09"][14][19] = 516
        self.assertTrue(any("Colosseum" in e for e in _audit_maps_003(bad_arena)))

        # 5. Reintroducing TERRAIN_WALL_DAMAGED (754), outdoor floor leak, or CH07 tan dirt must fail
        bad_wall_dmg = {k: [r[:] for r in g] for k, g in real_grids.items()}
        bad_wall_dmg["CH14"][3][14] = 754
        self.assertTrue(any("TERRAIN_WALL_DAMAGED" in e for e in _audit_maps_003(bad_wall_dmg)))

        bad_floor_leak = {k: [r[:] for r in g] for k, g in real_grids.items()}
        bad_floor_leak["CH15"][6][18] = 589
        self.assertTrue(any("leaks into outdoor" in e for e in _audit_maps_003(bad_floor_leak)))

        bad_ch07_dirt = {k: [r[:] for r in g] for k, g in real_grids.items()}
        bad_ch07_dirt["CH07"][5][8] = 355
        self.assertTrue(any("CH07 (8,5)" in e for e in _audit_maps_003(bad_ch07_dirt)))

    def test_tc_grado_maps_004_edge_transitions_grass_halos_and_directional_shadows(self) -> None:
        # Build observed 16-bit full-subtile vanilla directional edges for TC1/TC4 plains & road
        full_quads_1: list[tuple[int, int, int, int]] = [
            tuple((int(tok.strip(), 0) & 0xFFFF) for tok in m.group(1).split(","))
            for m in re.finditer(
                r"\bmetatile\s+([^\n]+)",
                (ROOT / "graphics/map/TileConfiguration1.S").read_text(encoding="utf-8"),
            )
        ]
        van_qh_1: set[tuple[tuple[int, int], tuple[int, int]]] = set()
        van_qv_1: set[tuple[tuple[int, int], tuple[int, int]]] = set()
        c8b = (ROOT / "src/data/data_8B363C.c").read_text(encoding="utf-8")
        arr_m = re.search(r"gChapterDataAssetTable\[\]\s*=\s*\{(.*?)\n\};", c8b, re.DOTALL)
        assert arr_m is not None
        asset_syms = [
            re.sub(r"/\*.*?\*/", "", tok).strip()
            for tok in arr_m.group(1).split(",")
            if re.sub(r"/\*.*?\*/", "", tok).strip()
        ]
        ch_settings = json.loads((ROOT / "src/data/chapter_settings.json").read_text(encoding="utf-8"))["chapters"]
        for ch in ch_settings:
            mp = ch["map"]
            if mp["tileConfigId"] != 3:
                continue
            main_sym = asset_syms[mp["mainLayerId"]]
            mar_p = ROOT / f"graphics/map/layout/{main_sym}.mar"
            json_p = ROOT / f"graphics/map/layout/{main_sym}.json"
            if not mar_p.exists() or not json_p.exists():
                continue
            meta = json.loads(json_p.read_text(encoding="utf-8"))
            vw, vh = int(meta["width"]), int(meta["height"])
            vraw = mar_p.read_bytes()
            vg = [[struct.unpack_from("<H", vraw, 2 * (y * vw + x))[0] >> 5 for x in range(vw)] for y in range(vh)]
            for y in range(vh):
                for x in range(vw):
                    tl1, tr1, bl1, br1 = full_quads_1[vg[y][x]]
                    if x + 1 < vw:
                        tl2, _, bl2, _ = full_quads_1[vg[y][x + 1]]
                        van_qh_1.add(((tr1, br1), (tl2, bl2)))
                    if y + 1 < vh:
                        tl2, tr2, _, _ = full_quads_1[vg[y + 1][x]]
                        van_qv_1.add(((bl1, br1), (tl2, tr2)))

        tc2_grass_lawn_mts = frozenset({
            128, 160, 161, 192, 193, 224, 225, 256, 257, 288, 289, 320, 321,
            419, 578, 579,
        })
        tc2_fringe_dirs: dict[int, frozenset[str]] = {
            457: frozenset({"N"}),
            555: frozenset({"N"}),
            489: frozenset({"S"}),
            520: frozenset({"S"}),
            521: frozenset({"W"}),
            522: frozenset({"E"}),
            553: frozenset({"N", "W"}),
            554: frozenset({"N", "E"}),
            585: frozenset({"S", "W"}),
            586: frozenset({"S", "E"}),
            488: frozenset({"N", "S"}),
            519: frozenset({"W", "E"}),
            458: frozenset({"N", "W", "E"}),
            490: frozenset({"S", "W", "E"}),
            426: frozenset({"N", "S", "W"}),
            427: frozenset({"N", "S", "E"}),
        }
        tc2_left_shadow_roads = frozenset({422, 454, 461, 486})
        tc2_top_shadow_roads = frozenset({548, 549, 520})
        tc14_allowed_plains = frozenset({
            66, 67, 70, 71, 79, 98, 99, 100, 102, 103, 111,
            130, 131, 132, 133, 162, 163, 164, 165,
            742, 743, 745, 774, 777,
        })

        # Build 4bpp-canonicalized observed directional 8x8 subtile compatibility across
        # all vanilla FE8 maps, all 260 MapChanges, and all TileConfiguration*.S quads
        # by decoding committed ObjectType*.png sources directly in memory (clean-checkout safe).
        open_ground_mts: dict[int, list[tuple[str, list[int]]]] = {
            1: [("MEADOW", [66, 67, 98, 99, 130, 131, 132, 162, 163, 164, 165])],
            2: [("ROAD2", [516, 518]), ("LAWN2", [128, 192, 224]), ("FLOOR2", [528, 559, 589, 590])],
            3: [("FLOOR3", [721, 722, 783, 784, 785, 821, 822])],
            4: [("MEADOW", [66, 67, 98, 99, 130, 131, 132, 162, 163, 164, 165])],
            5: [("FLOOR5", [721, 722, 821, 822])],
            6: [
                ("SAND6", [305, 433, 434]),
                ("DESERT6", [813, 845, 877, 878, 909, 910, 941, 942, 973, 974]),
                ("MEADOW", [66, 98, 130, 164]),
            ],
            8: [("FLOOR8", [946, 948, 979, 1013])],
        }
        ot_by_tc = {
            n: load_object_type_4bpp_from_png(_object_type_png_path(n))
            for n in self.tile_configs
        }
        canon_by_4bpp: dict[tuple[bytes, int], str] = {}
        for tc_n, groups in open_ground_mts.items():
            ot_b = ot_by_tc[tc_n]
            qs = self.tile_quads[tc_n]
            for tag, mts in groups:
                for mt_idx in mts:
                    for q in qs[mt_idx]:
                        tid, fl = q & 0x3FF, q & 0xC00
                        canon_by_4bpp[(ot_b[tid * 32 : (tid + 1) * 32].ljust(32, b"\x00"), fl)] = tag
        # Solid-green TC6 8x8 meadow subtiles (tiles 0, 2, 3, 33, 34, 35 in any flip)
        for tid6 in (0, 2, 3, 33, 34, 35):
            sl6 = ot_by_tc[6][tid6 * 32 : (tid6 + 1) * 32].ljust(32, b"\x00")
            for fl6 in (0x000, 0x400, 0x800, 0xC00):
                canon_by_4bpp[(sl6, fl6)] = "MEADOW"

        def _q_key(ot_b: bytes, q: int) -> str | tuple[bytes, int]:
            tid, fl = q & 0x3FF, q & 0xC00
            sl = ot_b[tid * 32 : (tid + 1) * 32].ljust(32, b"\x00")
            return canon_by_4bpp.get((sl, fl), (sl, fl))

        univ_h: set[tuple[object, object]] = set()
        univ_v: set[tuple[object, object]] = set()

        def _ingest_4bpp_grid(vg: list[list[int]], ot_b: bytes, qs: list[tuple[int, int, int, int]]) -> None:
            gh, gw = len(vg), len(vg[0])
            for gy in range(gh):
                for gx in range(gw):
                    tl, tr, bl, br = [_q_key(ot_b, q) for q in qs[vg[gy][gx]]]
                    univ_h.add((tl, tr))
                    univ_h.add((bl, br))
                    univ_v.add((tl, bl))
                    univ_v.add((tr, br))
                    if gx + 1 < gw:
                        tl2, _, bl2, _ = [_q_key(ot_b, q) for q in qs[vg[gy][gx + 1]]]
                        univ_h.add((tr, tl2))
                        univ_h.add((br, bl2))
                    if gy + 1 < gh:
                        tl2, tr2, _, _ = [_q_key(ot_b, q) for q in qs[vg[gy + 1][gx]]]
                        univ_v.add((bl, tl2))
                        univ_v.add((br, tr2))

        mc_asm = (ROOT / "src/data/map/data_map_change.s").read_text(encoding="utf-8")
        mc_arrays: dict[str, list[int]] = {}
        cur_lbl: str | None = None
        for ln in mc_asm.splitlines():
            lm = re.match(r"^([A-Za-z0-9_]+):", ln)
            if lm:
                cur_lbl = lm.group(1)
                mc_arrays.setdefault(cur_lbl, [])
            elif cur_lbl and (".2byte" in ln or ".short" in ln):
                sep = ".2byte" if ".2byte" in ln else ".short"
                mc_arrays[cur_lbl].extend(
                    int(tok.strip(), 0)
                    for tok in ln.split(sep, 1)[1].split("@")[0].split(",")
                    if tok.strip()
                )

        seen_vanilla: set[tuple[str, str]] = set()
        ingested_vanilla_maps = 0
        for ch in ch_settings:
            mp = ch["map"]
            ot_sym = asset_syms[mp["obj1Id"]]
            tc_sym = asset_syms[mp["tileConfigId"]]
            main_sym = asset_syms[mp["mainLayerId"]]
            chg_id = mp.get("changeLayerId", 0)
            chg_sym = asset_syms[chg_id] if 0 < chg_id < len(asset_syms) else ""
            if (main_sym, chg_sym) in seen_vanilla:
                continue
            seen_vanilla.add((main_sym, chg_sym))
            ot_candidates = sorted((ROOT / "graphics/map").rglob(f"{ot_sym}.png"))
            tc_candidates = sorted((ROOT / "graphics/map").rglob(f"{tc_sym}.S"))
            if not ot_candidates or not tc_candidates:
                continue
            ot_b = load_object_type_4bpp_from_png(ot_candidates[0])
            tc_txt = tc_candidates[0].read_text(encoding="utf-8")
            qs = [
                tuple((int(tok.strip(), 0) & 0x0FFF) for tok in m.group(1).split(","))
                for m in re.finditer(r"\bmetatile\s+([^\n]+)", tc_txt)
            ]
            trs = [
                tok.strip()
                for m in re.finditer(r"\.byte\s+([^\n]+)", tc_txt)
                for tok in m.group(1).split(",")
                if tok.strip()
            ]
            for mt_idx, (tl, tr, bl, br) in enumerate(qs):
                if trs[mt_idx] != "TERRAIN_NONE":
                    ktl, ktr, kbl, kbr = [_q_key(ot_b, q) for q in (tl, tr, bl, br)]
                    univ_h.add((ktl, ktr))
                    univ_h.add((kbl, kbr))
                    univ_v.add((ktl, kbl))
                    univ_v.add((ktr, kbr))
            mar_p = ROOT / f"graphics/map/layout/{main_sym}.mar"
            json_p = ROOT / f"graphics/map/layout/{main_sym}.json"
            if not mar_p.exists() or not json_p.exists():
                continue
            ingested_vanilla_maps += 1
            meta = json.loads(json_p.read_text(encoding="utf-8"))
            vw, vh = int(meta["width"]), int(meta["height"])
            vraw = mar_p.read_bytes()
            vbase = [[struct.unpack_from("<H", vraw, 2 * (y * vw + x))[0] >> 5 for x in range(vw)] for y in range(vh)]
            _ingest_4bpp_grid(vbase, ot_b, qs)
            if chg_sym:
                chg_json = ROOT / f"src/data/map/change/{chg_sym}.json"
                if chg_json.exists():
                    for mc in json.loads(chg_json.read_text(encoding="utf-8")).get("changes", []):
                        vals = mc_arrays.get(mc["tiles"], []) if isinstance(mc["tiles"], str) else mc["tiles"]
                        if not vals:
                            continue
                        vg2 = [r[:] for r in vbase]
                        ox, oy, xs, ys = mc["x"], mc["y"], mc["w"], mc["h"]
                        for idx, val in enumerate(vals):
                            if val != 0 and 0 <= ox + idx % xs < vw and 0 <= oy + idx // xs < vh:
                                vg2[oy + idx // xs][ox + idx % xs] = val >> 2
                        _ingest_4bpp_grid(vg2, ot_b, qs)
        self.assertGreaterEqual(ingested_vanilla_maps, 60)

        stamp_landmarks = frozenset({
            "TERRAIN_HOUSE", "TERRAIN_CHEST_FULL", "TERRAIN_CHEST_EMPTY", "TERRAIN_FORT",
            "TERRAIN_THRONE", "TERRAIN_PILLAR", "TERRAIN_GATE_CASTLE", "TERRAIN_TILE_2C",
            "TERRAIN_TILE_2E", "TERRAIN_VILLAGE_REGULAR", "TERRAIN_VENDOR", "TERRAIN_ARMORY",
            "TERRAIN_ARENA_REGULAR", "TERRAIN_STAIRS", "TERRAIN_BRACE",
            "TERRAIN_CUSTOM_0", "TERRAIN_CUSTOM_1",
        })

        def _tc2_emits_grass(mt: int, side: str) -> bool:
            if mt in tc2_grass_lawn_mts:
                return True
            if mt == 908:
                return side == "S"
            if mt in (672, 704, 675, 707, 808, 840):
                return side in ("W", "N" if mt in (672, 675, 808) else "S")
            if mt in (609, 612, 806):
                return side == "N"
            if mt in (674, 706, 677, 709, 807, 839):
                return side in ("E", "N" if mt in (674, 677, 807) else "S")
            if mt in (678, 710):
                return side in ("W", "S" if mt == 710 else "")
            if mt in (680, 712):
                return side in ("E", "S" if mt == 712 else "")
            return False

        tc5_grass_road_mts = frozenset({
            665, 695, 696, 697,
            727, 728, 729, 730, 731, 732, 734,
            761, 762, 763, 764, 765,
            793, 794,
        })
        clearing_mts = frozenset({70, 71, 79, 102, 103, 111})

        # Precompute TC6 16-pixel border green-share table from committed PNG/PAL sources
        pal8_lines = [
            ln.strip()
            for ln in (ROOT / "graphics/map/MapPalette8.pal").read_text(encoding="utf-8").splitlines()
            if ln.strip()
        ]
        pal8_count = int(pal8_lines[2])
        pal8_rgb = [
            tuple(int(v) for v in ln.split())
            for ln in pal8_lines[3 : 3 + min(pal8_count, 160)]
        ]
        while len(pal8_rgb) < 160:
            pal8_rgb.append((0, 0, 0))
        with Image.open(ROOT / "graphics/map/ObjectType6.png") as im6:
            im6_l = im6.convert("L")
            w6, h6 = im6_l.size
            px6 = im6_l.tobytes()
        tc6_tiles: list[list[list[int]]] = []
        for ty in range(0, h6, 8):
            for tx in range(0, w6, 8):
                tc6_tiles.append(
                    [[(255 - px6[(ty + r) * w6 + tx + c]) // 17 for c in range(8)] for r in range(8)]
                )
        while len(tc6_tiles) < 1024:
            tc6_tiles.append([[0] * 8 for _ in range(8)])
        with Image.open(ROOT / "graphics/map/TileAnimations1_frame_0.png") as anim6:
            anim6_l = anim6.convert("L")
            aw6, ah6 = anim6_l.size
            apx6 = anim6_l.tobytes()
        anim_tid = 0x100
        for ty in range(0, ah6, 8):
            for tx in range(0, aw6, 8):
                if anim_tid < 1024:
                    tc6_tiles[anim_tid] = [
                        [(255 - apx6[(ty + r) * aw6 + tx + c]) // 17 for c in range(8)] for r in range(8)
                    ]
                anim_tid += 1
        tc6_full_mts = [
            tuple(int(tok.strip(), 0) for tok in m.group(1).split(","))
            for m in re.finditer(r"\bmetatile\s+([^\n]+)", (ROOT / "graphics/map/TileConfiguration6.S").read_text(encoding="utf-8"))
        ]
        tc6_mt_half_green: dict[
            int,
            tuple[tuple[float, float], tuple[float, float], tuple[float, float], tuple[float, float]],
        ] = {}

        def _tc6_half_edges_green_share(
            mt_id: int,
        ) -> tuple[tuple[float, float], tuple[float, float], tuple[float, float], tuple[float, float]]:
            cached = tc6_mt_half_green.get(mt_id)
            if cached is not None:
                return cached
            pix = [[(0, 0, 0)] * 16 for _ in range(16)]
            for ci, entry in enumerate(tc6_full_mts[mt_id]):
                tid = entry & 0x3FF
                hf = (entry >> 10) & 1
                vf = (entry >> 11) & 1
                pidx = (entry >> 12) & 0xF
                if pidx >= 10:
                    pidx = 0
                ox = 8 if (ci & 1) else 0
                oy = 8 if (ci & 2) else 0
                sub = tc6_tiles[tid]
                for r in range(8):
                    sr = 7 - r if vf else r
                    for c in range(8):
                        sc = 7 - c if hf else c
                        pix[oy + r][ox + c] = pal8_rgb[pidx * 16 + sub[sr][sc]]
            n_l = sum(1 for c in range(8) if pix[0][c][1] - pix[0][c][0] > 15) / 8.0
            n_r = sum(1 for c in range(8, 16) if pix[0][c][1] - pix[0][c][0] > 15) / 8.0
            s_l = sum(1 for c in range(8) if pix[15][c][1] - pix[15][c][0] > 15) / 8.0
            s_r = sum(1 for c in range(8, 16) if pix[15][c][1] - pix[15][c][0] > 15) / 8.0
            w_t = sum(1 for r in range(8) if pix[r][0][1] - pix[r][0][0] > 15) / 8.0
            w_b = sum(1 for r in range(8, 16) if pix[r][0][1] - pix[r][0][0] > 15) / 8.0
            e_t = sum(1 for r in range(8) if pix[r][15][1] - pix[r][15][0] > 15) / 8.0
            e_b = sum(1 for r in range(8, 16) if pix[r][15][1] - pix[r][15][0] > 15) / 8.0
            res = ((n_l, n_r), (s_l, s_r), (w_t, w_b), (e_t, e_b))
            tc6_mt_half_green[mt_id] = res
            return res

        def _tc6_half_cut(a: float, b: float) -> bool:
            return (a >= 0.5 and b <= 0.125) or (b >= 0.5 and a <= 0.125)

        def _audit_maps_004(grids: dict[str, list[list[int]]]) -> list[str]:
            errs: list[str] = []
            tc2 = self.tile_configs[2]
            for ch_tc2 in ("CH06", "CH09", "CH14", "CH15"):
                g = grids[ch_tc2]
                h, w = len(g), len(g[0])
                for y in range(h):
                    for x in range(w):
                        mt = g[y][x]
                        terr = tc2[mt]
                        if terr == "TERRAIN_PLAINS" and mt not in tc2_grass_lawn_mts:
                            errs.append(f"{ch_tc2} ({x},{y}) non-lawn dirt/cliff-scrap plains {mt}")
                        if terr == "TERRAIN_ROAD":
                            # Bidirectional grass-fringe check across ALL road cells
                            n_mt = g[y - 1][x] if y > 0 else -1
                            s_mt = g[y + 1][x] if y + 1 < h else -1
                            w_mt = g[y][x - 1] if x > 0 else -1
                            e_mt = g[y][x + 1] if x + 1 < w else -1
                            want_dirs: set[str] = set()
                            if n_mt >= 0 and _tc2_emits_grass(n_mt, "S"):
                                want_dirs.add("N")
                            if s_mt >= 0 and _tc2_emits_grass(s_mt, "N"):
                                want_dirs.add("S")
                            if w_mt >= 0 and _tc2_emits_grass(w_mt, "E"):
                                want_dirs.add("W")
                            if e_mt >= 0 and _tc2_emits_grass(e_mt, "W"):
                                want_dirs.add("E")
                            # TC2 metatile 484 is the unique west-of-977 castle curb (no combined S-grass+E-curb tile exists)
                            if mt == 484 and e_mt == 977:
                                want_dirs.discard("S")
                            got_dirs = set(tc2_fringe_dirs.get(mt, frozenset()))
                            if want_dirs != got_dirs:
                                errs.append(
                                    f"{ch_tc2} ({x},{y}) road {mt} grass-fringe dirs {sorted(got_dirs)} != required {sorted(want_dirs)}"
                                )
                            # Directional wall/fence shadow backing check
                            if mt in tc2_left_shadow_roads:
                                if not (x > 0 and tc2[w_mt] in {"TERRAIN_WALL_REGULAR", "TERRAIN_FENCE_REGULAR"}):
                                    errs.append(f"{ch_tc2} ({x},{y}) unbacked left-shadow road {mt}")
                            if mt in tc2_top_shadow_roads:
                                if not (
                                    y > 0
                                    and (
                                        tc2[n_mt] in {"TERRAIN_WALL_REGULAR", "TERRAIN_FENCE_REGULAR", "TERRAIN_DOOR", "TERRAIN_STAIRS"}
                                        or n_mt in (641, 644, 647)
                                    )
                                ):
                                    errs.append(f"{ch_tc2} ({x},{y}) unbacked top-shadow road {mt}")
                            if mt == 580:
                                if not (y + 1 < h and tc2[s_mt] in {"TERRAIN_FENCE_REGULAR", "TERRAIN_TILE_2E", "TERRAIN_STAIRS"}):
                                    errs.append(f"{ch_tc2} ({x},{y}) unbacked bottom-shadow road 580")

            # Observed directional 8x8 subtile compatibility across ALL 22 maps and ALL continuous terrains
            # (with zero `< 192` cutoff), plus strict 16-bit (tile|flip|palette) meadow continuity on TC1/TC4.
            for ch_all, tup in EXPECTED_TILESETS.items():
                tc_num = TILE_CONFIG_ID_TO_NUM[tup[3]]
                tcs = self.tile_configs[tc_num]
                qs = self.tile_quads[tc_num]
                ot_b = ot_by_tc[tc_num]
                g = grids[ch_all]
                h, w = len(g), len(g[0])

                lm_cells: set[tuple[int, int]] = set()
                for y in range(h):
                    for x in range(w):
                        tr = tcs[g[y][x]]
                        if tr in stamp_landmarks:
                            lm_cells.add((x, y))
                        if tr == "TERRAIN_THRONE" and tc_num in (2, 3):
                            for dy in range(-2, 1):
                                for dx in range(-1, 2):
                                    lm_cells.add((x + dx, y + dy))
                        if (
                            tr == "TERRAIN_LAKE"
                            and tc_num == 6
                            and x + 1 < w
                            and y + 1 < h
                            and ((g[y][x], g[y][x + 1]), (g[y + 1][x], g[y + 1][x + 1])) == ((660, 597), (692, 629))
                        ):
                            for dy in (0, 1):
                                for dx in (0, 1):
                                    lm_cells.add((x + dx, y + dy))

                for y in range(h):
                    for x in range(w):
                        m1 = g[y][x]
                        tl1, tr1, bl1, br1 = [_q_key(ot_b, q) for q in qs[m1]]
                        if x + 1 < w and (
                            ((x, y) not in lm_cells and (x + 1, y) not in lm_cells)
                            or (tc_num == 3 and m1 == 985 and g[y][x + 1] == 985)
                        ):
                            m2 = g[y][x + 1]
                            tl2, _, bl2, _ = [_q_key(ot_b, q) for q in qs[m2]]
                            if (tr1, tl2) not in univ_h or (br1, bl2) not in univ_h:
                                tc2_lawn_tree_h = tc_num == 2 and m1 == 578 and "W" in tc2_fringe_dirs.get(m2, frozenset())
                                tc2_wall_curb_h = tc_num == 2 and m1 == 489 and m2 == 484 and x + 2 < w and g[y][x + 2] == 977
                                tc6_palm_or_shore_h = tc_num == 6 and (
                                    (m1 == 192 and tcs[m2] in {"TERRAIN_PLAINS", "TERRAIN_SAND", "TERRAIN_DESERT"})
                                    or (m1 == 264 and tcs[m2] in {"TERRAIN_SAND", "TERRAIN_DESERT"})
                                    or (m1 == 273 and tcs[m2] in {"TERRAIN_SAND", "TERRAIN_DESERT"})
                                    or (m1 == 304 and m2 == 235)
                                    or (m1 == 198 and m2 == 273)
                                )
                                if not (tc2_lawn_tree_h or tc2_wall_curb_h or tc6_palm_or_shore_h):
                                    errs.append(
                                        f"{ch_all} ({x},{y})->({x+1},{y}) subtile seam {m1} ({tcs[m1]}) -> {m2} ({tcs[m2]})"
                                    )
                        if y + 1 < h and (x, y) not in lm_cells and (x, y + 1) not in lm_cells:
                            m2 = g[y + 1][x]
                            tl2, tr2, _, _ = [_q_key(ot_b, q) for q in qs[m2]]
                            if (bl1, tl2) not in univ_v or (br1, tr2) not in univ_v:
                                tc2_lawn_tree_v = tc_num == 2 and m1 == 578 and "N" in tc2_fringe_dirs.get(m2, frozenset())
                                tc2_shadow_curb_v = tc_num == 2 and m1 in (422, 484) and m2 in (521, 522)
                                tc6_palm_or_shore_v = tc_num == 6 and (
                                    (192 in (m1, m2) and {tcs[m1], tcs[m2]} <= {"TERRAIN_FOREST", "TERRAIN_PLAINS", "TERRAIN_SAND", "TERRAIN_DESERT"})
                                    or (m1 in (230, 236) and m2 == 198)
                                    or (m1 == 303 and m2 == 235)
                                    or (m1 == 273 and tcs[m2] in {"TERRAIN_SAND", "TERRAIN_DESERT"})
                                )
                                if not (tc2_lawn_tree_v or tc2_shadow_curb_v or tc6_palm_or_shore_v):
                                    errs.append(
                                        f"{ch_all} ({x},{y})->({x},{y+1}) subtile seam {m1} ({tcs[m1]}) -> {m2} ({tcs[m2]})"
                                    )

                if tc_num in (1, 4):
                    closed_clearing_cells: set[tuple[int, int]] = set()
                    for y in range(h - 1):
                        for x in range(w - 1):
                            if ((g[y][x], g[y][x + 1]), (g[y + 1][x], g[y + 1][x + 1])) == ((70, 71), (102, 103)):
                                closed_clearing_cells.update({(x, y), (x + 1, y), (x, y + 1), (x + 1, y + 1)})
                        for x in range(w - 2):
                            if ((g[y][x], g[y][x + 1], g[y][x + 2]), (g[y + 1][x], g[y + 1][x + 1], g[y + 1][x + 2])) == (
                                (70, 79, 71),
                                (102, 111, 103),
                            ):
                                closed_clearing_cells.update({(x + dx, y + dy) for dx in range(3) for dy in range(2)})
                    for y in range(h):
                        for x in range(w):
                            mt = g[y][x]
                            if tcs[mt] == "TERRAIN_PLAINS" and mt not in tc14_allowed_plains:
                                errs.append(f"{ch_all} ({x},{y}) disallowed canopy-shadow/arc plains metatile {mt}")
                            if mt in clearing_mts and (x, y) not in closed_clearing_cells:
                                errs.append(f"{ch_all} ({x},{y}) unclosed light-grass clearing metatile {mt}")
                            if tcs[mt] == "TERRAIN_PLAINS" and mt < 192:
                                ftl1, ftr1, fbl1, fbr1 = full_quads_1[mt]
                                if x + 1 < w and tcs[g[y][x + 1]] == "TERRAIN_PLAINS" and g[y][x + 1] < 192:
                                    ftl2, _, fbl2, _ = full_quads_1[g[y][x + 1]]
                                    if ((ftr1, fbr1), (ftl2, fbl2)) not in van_qh_1:
                                        errs.append(f"{ch_all} ({x},{y})->({x+1},{y}) plains seam {mt}->{g[y][x+1]}")
                                if y + 1 < h and tcs[g[y + 1][x]] == "TERRAIN_PLAINS" and g[y + 1][x] < 192:
                                    ftl2, ftr2, _, _ = full_quads_1[g[y + 1][x]]
                                    if ((fbl1, fbr1), (ftl2, ftr2)) not in van_qv_1:
                                        errs.append(f"{ch_all} ({x},{y})->({x},{y+1}) plains seam {mt}->{g[y+1][x]}")

            # CH04 west-escape road curbs (760, 790, 792)
            if tuple(grids["CH04"][ry][0] for ry in (3, 4, 5)) != (760, 790, 792):
                errs.append(f"CH04 (0,3..5) expected road curb (760,790,792), got {[grids['CH04'][ry][0] for ry in (3,4,5)]}")

            # CH02 (TC10 Grado Keep): bottom approach row 10..15,11 must be clean TC10 stone floor (no TERRAIN_NONE or TC5 grass-road)
            tcs10 = self.tile_configs[10]
            for x in range(10, 16):
                mt = grids["CH02"][11][x]
                if tcs10[mt] != "TERRAIN_FLOOR_REGULAR":
                    errs.append(f"CH02 ({x},11) expected TC10 TERRAIN_FLOOR_REGULAR, got {mt} ({tcs10[mt]})")

            # CH08 (TC6) per-8px subtile half-edge green-to-sand & oasis-shoreline continuity
            tc6_natural = frozenset({
                "TERRAIN_PLAINS", "TERRAIN_SAND", "TERRAIN_DESERT", "TERRAIN_FOREST", "TERRAIN_LAKE",
            })
            tc6_ruins_south = frozenset({781, 782, 783})
            g08 = grids["CH08"]
            tcs6 = self.tile_configs[6]
            h08, w08 = len(g08), len(g08[0])
            for y in range(h08):
                for x in range(w08):
                    m1 = g08[y][x]
                    if m1 in (692, 629) and y + 1 < h08 and tcs6[g08[y + 1][x]] != "TERRAIN_PLAINS":
                        errs.append(
                            f"CH08 ({x},{y})->({x},{y+1}) oasis bottom {m1} lacks TERRAIN_PLAINS shoreline ({tcs6[g08[y+1][x]]})"
                        )
                    if x + 1 < w08 and tcs6[m1] in tc6_natural and tcs6[g08[y][x + 1]] in tc6_natural:
                        m2 = g08[y][x + 1]
                        e1 = _tc6_half_edges_green_share(m1)[3]
                        w2 = _tc6_half_edges_green_share(m2)[2]
                        if _tc6_half_cut(e1[0], w2[0]) or _tc6_half_cut(e1[1], w2[1]):
                            errs.append(f"CH08 ({x},{y})->({x+1},{y}) green-to-sand cut {m1}->{m2}")
                    if y + 1 < h08:
                        m2 = g08[y + 1][x]
                        if (tcs6[m1] in tc6_natural and tcs6[m2] in tc6_natural) or (
                            m1 in tc6_ruins_south and tcs6[m2] in tc6_natural
                        ):
                            s1 = _tc6_half_edges_green_share(m1)[1]
                            n2 = _tc6_half_edges_green_share(m2)[0]
                            if _tc6_half_cut(s1[0], n2[0]) or _tc6_half_cut(s1[1], n2[1]):
                                errs.append(f"CH08 ({x},{y})->({x},{y+1}) green-to-sand cut {m1}->{m2}")

            if tcs10[grids["CH17"][3][13]] != "TERRAIN_FLOOR_REGULAR":
                errs.append(f"CH17 (13,3) expected TC10 floor south of Prayer Stele, got {grids['CH17'][3][13]}")

            return errs

        real_grids = {ch: load_map_metatiles(ch) for ch in EXPECTED_TILESETS}
        self.assertEqual(_audit_maps_004(real_grids), [])

        # Pre-fix negative controls (every reported video defect class fails closed):
        # 1. Chopping CH06 (14, 0) or under-fence CH09 (0, 4) grass-to-stone fringe back to bare 516
        bad_chop = {k: [r[:] for r in g] for k, g in real_grids.items()}
        bad_chop["CH06"][0][14] = 516
        bad_chop["CH09"][4][0] = 516
        chop_errs = _audit_maps_004(bad_chop)
        self.assertTrue(any("CH06 (14,0)" in e for e in chop_errs))
        self.assertTrue(any("CH09 (0,4)" in e for e in chop_errs))

        # 2. Reintroducing unbacked left-shadow 422 at CH15 (12, 0) or CH14 (13, 4)
        bad_sh = {k: [r[:] for r in g] for k, g in real_grids.items()}
        bad_sh["CH15"][0][12] = 422
        bad_sh["CH14"][4][13] = 422
        sh_errs = _audit_maps_004(bad_sh)
        self.assertTrue(any("CH15 (12,0) unbacked left-shadow" in e for e in sh_errs))
        self.assertTrue(any("CH14 (13,4) unbacked left-shadow" in e for e in sh_errs))

        # 3. Reintroducing orphan grass fringe without grass body (CH06 (17, 10) = 522, CH09 (1, 0) = 521, or CH09 (13, 4) = 521)
        bad_orphan = {k: [r[:] for r in g] for k, g in real_grids.items()}
        bad_orphan["CH06"][10][17] = 522
        bad_orphan["CH09"][0][1] = 521
        bad_orphan["CH09"][4][13] = 521
        orphan_errs = _audit_maps_004(bad_orphan)
        self.assertTrue(any("CH06 (17,10)" in e for e in orphan_errs))
        self.assertTrue(any("CH09 (1,0)" in e for e in orphan_errs))
        self.assertTrue(any("CH09 (13,4)" in e for e in orphan_errs))

        # 4. Reintroducing unbacked canopy corner shadow 170 on CH07 (2, 3) or 171 on CH07 (11, 7)
        bad_ch07 = {k: [r[:] for r in g] for k, g in real_grids.items()}
        bad_ch07["CH07"][3][2] = 170
        bad_ch07["CH07"][7][11] = 171
        ch07_errs = _audit_maps_004(bad_ch07)
        self.assertTrue(any("CH07 (2,3)" in e for e in ch07_errs))
        self.assertTrue(any("CH07 (11,7)" in e for e in ch07_errs))

        # 5. Reintroducing mismatched grass-arc 82 on CH11 (3, 2), forest-shadow 161 on CH11 (7, 0), or unclosed clearing 70 on CH11 (8, 0)
        bad_ch11 = {k: [r[:] for r in g] for k, g in real_grids.items()}
        bad_ch11["CH11"][2][3] = 82
        bad_ch11["CH11"][0][7] = 161
        bad_ch11["CH11"][0][8] = 70
        ch11_errs = _audit_maps_004(bad_ch11)
        self.assertTrue(any("CH11 (3,2)" in e for e in ch11_errs))
        self.assertTrue(any("CH11 (7,0)" in e for e in ch11_errs))
        self.assertTrue(any("CH11 (8,0) unclosed light-grass clearing" in e for e in ch11_errs))

        # 6. Injecting non-floor metatile on CH02 south approach (12, 11) must fail
        bad_ch02 = {k: [r[:] for r in g] for k, g in real_grids.items()}
        bad_ch02["CH02"][11][12] = 256
        ch02_errs = _audit_maps_004(bad_ch02)
        self.assertTrue(any("CH02 (12,11)" in e for e in ch02_errs))

        # 7. High-ID TC1 plains seams (>= 192): foothill seam 742->745 on CH11/CH16 and disallowed 593/624
        bad_hi_plains = {k: [r[:] for r in g] for k, g in real_grids.items()}
        bad_hi_plains["CH11"][10][0] = 742
        bad_hi_plains["CH11"][10][1] = 745
        bad_hi_plains["CH16"][10][18] = 742
        bad_hi_plains["CH16"][10][19] = 745
        bad_hi_plains["CH11"][0][0] = 593
        bad_hi_plains["CH11"][0][1] = 624
        hi_errs = _audit_maps_004(bad_hi_plains)
        self.assertTrue(any("CH11 (0,10)->(1,10) subtile seam 742" in e for e in hi_errs))
        self.assertTrue(any("CH16 (18,10)->(19,10) subtile seam 742" in e for e in hi_errs))
        self.assertTrue(any("CH11 (0,0) disallowed" in e for e in hi_errs))
        self.assertTrue(any("CH11 (1,0) disallowed" in e for e in hi_errs))

        # 8. Non-plains seams across outdoor and indoor tilesets (TC1 forest, TC10 Grado Keep wall/floor, TC8 floor)
        bad_non_plains = {k: [r[:] for r in g] for k, g in real_grids.items()}
        bad_non_plains["CH03"][5][14] = 816   # chopped right half of 2x2 forest canopy next to meadow
        bad_non_plains["CH00"][6][12] = 449   # mismatched dark-stone corner tile next to open light floor on TC10
        bad_non_plains["CH05X"][1][9] = 417   # floor tile injected into TC10 wall row
        bad_non_plains["CH02"][4][15] = 256
        bad_non_plains["CH02"][5][15] = 417   # raw TC10 wall top 256 directly above dark floor 417
        bad_non_plains["CHFINAL"][10][1] = 884
        bad_non_plains["CHFINAL"][11][1] = 946  # truncated 2-tile floor stain on TC8
        np_errs = _audit_maps_004(bad_non_plains)
        self.assertTrue(any("CH03 (14,5)->(15,5) subtile seam 816" in e for e in np_errs))
        self.assertTrue(any("CH00 " in e and "subtile seam" in e for e in np_errs))
        self.assertTrue(any("CH05X " in e and "subtile seam" in e for e in np_errs))
        self.assertTrue(any("CH02 (15,4)->(15,5) subtile seam 256" in e for e in np_errs))
        self.assertTrue(any("CHFINAL (1,10)->(1,11) subtile seam 884" in e for e in np_errs))

        # 9. CH08 (TC6) desert grass-to-sand cuts, anti-phase half-cuts, ruins cuts, & oasis shoreline
        bad_ch08 = {k: [r[:] for r in g] for k, g in real_grids.items()}
        bad_ch08["CH08"][3][16] = 231
        bad_ch08["CH08"][3][17] = 433
        bad_ch08["CH08"][4][17] = 198   # missing NE grass corner at (17,3)
        bad_ch08["CH08"][10][17] = 813
        bad_ch08["CH08"][10][18] = 270  # sliced East Oasis bottom shoreline (including 1/16-fringe sand 270)
        bad_ch08["CH08"][9][2] = 66     # unbordered grass below desert palm (2,8)=192
        bad_ch08["CH08"][7][14] = 66    # unbordered grass beneath stone ruins (14,6)=781
        ch08_errs = _audit_maps_004(bad_ch08)
        self.assertTrue(any("CH08 (16,3)->(17,3)" in e for e in ch08_errs))
        self.assertTrue(any("CH08 (17,3)->(17,4)" in e for e in ch08_errs))
        self.assertTrue(any("CH08 (17,9)->(17,10) green-to-sand cut 692->813" in e for e in ch08_errs))
        self.assertTrue(any("CH08 (18,9)->(18,10) green-to-sand cut 629->270" in e for e in ch08_errs))
        self.assertTrue(any("CH08 (2,8)->(2,9) green-to-sand cut 192->66" in e for e in ch08_errs))
        self.assertTrue(any("CH08 (14,6)->(14,7) green-to-sand cut 781->66" in e for e in ch08_errs))

        bad_ch08_antiphase = {k: [r[:] for r in g] for k, g in real_grids.items()}
        bad_ch08_antiphase["CH08"][4][17] = 303  # anti-phase W-sand/E-grass beneath (17,3)=232 W-grass/E-sand
        bad_ch08_antiphase["CH08"][4][18] = 270
        bad_ch08_antiphase["CH08"][5][17] = 199
        ap_errs = _audit_maps_004(bad_ch08_antiphase)
        self.assertTrue(any("CH08 (17,3)->(17,4) green-to-sand cut 232->303" in e for e in ap_errs))

    def test_tc_grado_chapter_feasibility_001_all_22_chapters_missions_and_npc_survival(self) -> None:
        """TC-GRADO-CHAPTER-FEASIBILITY-001 (#647): verify zero impossible village races,
        zero Turn-1 uncounterable lethal Green NPC traps, persuadable-squad safety, and
        timed/escort turn-budget feasibility across all 22 Restoration of Grado chapters."""
        movecost_doc = json.loads((ROOT / "src/data/movecost.json").read_text(encoding="utf-8"))
        mov_by_sym: dict[str, dict[str, int]] = {
            p["normal"]["symbol"]: p["normal"]["values"] for p in movecost_doc["profiles"]
        }
        classes_doc = json.loads((ROOT / "src/data/classes.json").read_text(encoding="utf-8"))
        class_by_id: dict[str, dict] = {c["class"]: c for c in classes_doc["classes"]}
        items_doc = json.loads((ROOT / "src/data/items.json").read_text(encoding="utf-8"))
        item_by_id: dict[str, dict] = {it["item"]: it for it in items_doc["items"]}
        item_bonus_by_sym: dict[str, dict[str, int]] = {}
        for bm in re.finditer(
            r"struct\s+ItemStatBonuses\s+([A-Za-z0-9_]+)\s*=\s*\{([^}]+)\}",
            (ROOT / "src/data_itembonus.c").read_text(encoding="utf-8"),
            re.DOTALL,
        ):
            item_bonus_by_sym[bm.group(1)] = {
                fm.group(1): int(fm.group(2), 0)
                for fm in re.finditer(
                    r"\.(hpBonus|powBonus|sklBonus|spdBonus|defBonus|resBonus)\s*=\s*(-?\d+)",
                    bm.group(2),
                )
            }
        item_eff_by_sym: dict[str, set[str]] = {}
        for em in re.finditer(
            r"CONST_DATA\s+u8\s+(ItemEffectiveness_[A-Za-z0-9_]+)\s*\[\s*\]\s*=\s*\{([^}]+)\}",
            (ROOT / "src/data_itemuse.c").read_text(encoding="utf-8"),
            re.DOTALL,
        ):
            item_eff_by_sym[em.group(1)] = {
                tok
                for tok in re.findall(r"\bCLASS_[A-Z0-9_]+\b", em.group(2))
                if tok != "CLASS_NONE"
            }
        sacred_twin_2x_items = {
            "ITEM_SWORD_AUDHULMA",
            "ITEM_LANCE_VIDOFNIR",
            "ITEM_AXE_GARM",
            "ITEM_BOW_NIDHOGG",
            "ITEM_ANIMA_EXCALIBUR",
            "ITEM_LIGHT_IVALDI",
            "ITEM_SWORD_SIEGLINDE",
            "ITEM_LANCE_SIEGMUND",
        }
        char_ids = resolve_char_ids()
        chars_doc = json.loads(CHARACTERS_JSON.read_text(encoding="utf-8"))
        char_by_num: dict[int, dict] = {}
        for c in chars_doc["characters"]:
            if "characterId" in c:
                char_by_num[int(c["characterId"])] = c
            elif c.get("character") in char_ids:
                char_by_num[char_ids[c["character"]]] = c

        chdata_text = CHAPTERDATA_C.read_text(encoding="utf-8")
        hard_bonus_by_ch: dict[str, int] = {}
        end_turn_by_ch: dict[str, int] = {}
        for m in re.finditer(
            r"static\s+const\s+struct\s+ROMChapterData\s+sGradoCh([A-Za-z0-9]+)ChapterData\s*=\s*\{(.*?)\n\};",
            chdata_text,
            re.DOTALL,
        ):
            key = "CH" + m.group(1).upper()
            body = m.group(2)
            bm = re.search(r"\.difficultModeLevelBonus\s*=\s*(\d+)", body)
            tm = re.search(r"\.goalWindowEndTurnNumber\s*=\s*(\d+)", body)
            hard_bonus_by_ch[key] = int(bm.group(1)) if bm else 0
            end_turn_by_ch[key] = int(tm.group(1)) if tm else 0

        def _reachable_one_turn(
            base_terrs: list[list[str]], cls_id: str, sx: int, sy: int
        ) -> set[tuple[int, int]]:
            cl = class_by_id[cls_id]
            mov = int(cl["base"]["mov"])
            costs = mov_by_sym[cl["movCostTable"][0]]
            h, w = len(base_terrs), len(base_terrs[0])
            best = {(sx, sy): 0}
            pq = [(0, sx, sy)]
            while pq:
                d, x, y = heapq.heappop(pq)
                if d > best[(x, y)]:
                    continue
                for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                    nx, ny = x + dx, y + dy
                    if 0 <= nx < w and 0 <= ny < h:
                        c = costs.get(base_terrs[ny][nx], -1)
                        if c > 0:
                            nd = d + c
                            if nd <= mov and nd < best.get((nx, ny), 10**9):
                                best[(nx, ny)] = nd
                                heapq.heappush(pq, (nd, nx, ny))
            return set(best.keys())

        def _min_turns(
            base_terrs: list[list[str]], cls_id: str, sx: int, sy: int, tx: int, ty: int
        ) -> int | None:
            if (sx, sy) == (tx, ty):
                return 0
            visited = {(sx, sy)}
            frontier = {(sx, sy)}
            for turn in range(1, 20):
                next_frontier: set[tuple[int, int]] = set()
                for fx, fy in frontier:
                    for nx, ny in _reachable_one_turn(base_terrs, cls_id, fx, fy):
                        if (nx, ny) == (tx, ty):
                            return turn
                        if (nx, ny) not in visited:
                            visited.add((nx, ny))
                            next_frontier.add((nx, ny))
                if not next_frontier:
                    break
                frontier = next_frontier
            return None

        def _stage_autolevel_gain(growth: int, level_count: int, bound: str) -> int:
            # Exact bounds of src/bmbattle.c:GetAutoleveledStatIncrease(growth, levelCount):
            #   total = growth * levelCount
            #   eff   = total + NextRN_N(total / 4) - total / 8
            #   GetStatIncrease(eff) adds 1 per full 100 (> 100) then +1 if Roll1RN(rem)
            if growth <= 0 or level_count <= 0:
                return 0
            total = growth * level_count
            if bound == "max":
                var_max = max(0, (total // 4) - 1) - (total // 8)
                eff_max = total + var_max
                return (eff_max + 99) // 100 if eff_max > 0 else 0
            eff_min = total - (total // 8)
            return max(0, eff_min) // 100

        def _unit_stats(
            u: dict[str, object],
            diff: str = "Normal",
            bonus_lv: int = 0,
            bound: str = "max",
        ) -> dict[str, int]:
            cl = class_by_id[str(u["class"])]
            cid = char_ids.get(str(u["char"]), 0)
            ch = char_by_num.get(cid, {})
            cb = ch.get("base", {})
            base = cl["base"]
            growth = cl["growth"]
            caps = cl.get("max", {})
            attrs = set(cl.get("attributes") or []) | set(ch.get("attributes") or [])
            lv = max(1, int(u["level"]))
            autolv = bool(u.get("autolevel", False))
            # Match src/bmunit.c:UnitAutolevel + UnitCheckStatCaps +
            # ch00_events.c:Grado_ApplyChapterDifficultyBonus stage by stage:
            #   1) Promoted autolevel bonus (+9 Easy/Normal, +19 Hard)
            #   2) Base autolevel steps (level - 1) -> UnitCheckStatCaps
            #   3) Hard chapter difficulty bonus (all red units with charId >= 0x3C) -> UnitCheckStatCaps
            stats: dict[str, int] = {
                k: int(base.get(k, 0)) + int(cb.get(k, 0))
                for k in ("hp", "pow", "skl", "spd", "def", "res", "con", "lck")
            }
            if autolv:
                promo_lv = (19 if diff == "Hard" else 9) if "CA_PROMOTED" in attrs else 0
                base_lv = lv - 1
                for k in ("hp", "pow", "skl", "spd", "def", "res", "lck"):
                    g = int(growth.get(k, 0))
                    stats[k] += _stage_autolevel_gain(g, promo_lv, bound)
                    stats[k] += _stage_autolevel_gain(g, base_lv, bound)
                    cap = int(caps[k]) if k in caps else (30 if k == "lck" else 999)
                    stats[k] = min(stats[k], cap)
            if diff == "Hard" and bonus_lv > 0 and u.get("faction") == "FACTION_ID_RED" and cid >= 0x3C:
                for k in ("hp", "pow", "skl", "spd", "def", "res", "lck"):
                    g = int(growth.get(k, 0))
                    stats[k] += _stage_autolevel_gain(g, bonus_lv, bound)
                    cap = int(caps[k]) if k in caps else (30 if k == "lck" else 999)
                    stats[k] = min(stats[k], cap)
            if "con" in caps:
                stats["con"] = min(stats["con"], int(caps["con"]))
            return stats

        def _npc_min_hp(ch_key: str, u: dict[str, object], diff: str = "Normal") -> int:
            # Respect worst-case campaign-state HP overrides in CH-11/13/16
            cname = str(u["char"])
            if ch_key == "CH11" and cname == "GRADO_CHAR_CH11_GRAIN_WAGON":
                return 15
            if ch_key == "CH13" and cname == "GRADO_CHAR_CH13_REFUGEE":
                return 16
            if ch_key == "CH16" and cname == "GRADO_CHAR_CH16_EVACUEE":
                return 16
            return _unit_stats(u, diff, 0, bound="min")["hp"]

        def _attack_weapons(u: dict[str, object]) -> list[dict]:
            out: list[dict] = []
            for it_name in u.get("items", []):
                it = item_by_id.get(str(it_name))
                if it and "IA_WEAPON" in it.get("attributes", []):
                    out.append(it)
            return out

        def _can_unlock_chest(u: dict[str, object]) -> bool:
            # Exact src/cp_utility.c:AiGetChestUnlockItemSlot rule:
            # inventory must have a free slot (< 5 items), and carry ITEM_CHESTKEY
            # or ITEM_LOCKPICK on a CA_STEAL unit.
            items = [str(x) for x in u.get("items", []) if str(x) and str(x) != "0"]
            if len(items) >= 5:
                return False
            if "ITEM_CHESTKEY" in items:
                return True
            if "ITEM_LOCKPICK" in items:
                cl = class_by_id[str(u["class"])]
                cid = char_ids.get(str(u["char"]), 0)
                ch = char_by_num.get(cid, {})
                attrs = set(cl.get("attributes") or []) | set(ch.get("attributes") or [])
                if "CA_STEAL" in attrs:
                    return True
            return False

        def _unit_attrs(u: dict[str, object]) -> set[str]:
            cl = class_by_id[str(u["class"])]
            cid = char_ids.get(str(u["char"]), 0)
            ch = char_by_num.get(cid, {})
            return set(cl.get("attributes") or []) | set(ch.get("attributes") or [])

        def _wta_dmg_bonus(atk_w: dict, def_w: dict | None) -> int:
            if not def_w:
                return 0
            at = str(atk_w.get("weaponType") or "")
            dt = str(def_w.get("weaponType") or "")
            wins = {
                ("ITYPE_SWORD", "ITYPE_AXE"),
                ("ITYPE_AXE", "ITYPE_LANCE"),
                ("ITYPE_LANCE", "ITYPE_SWORD"),
                ("ITYPE_ANIMA", "ITYPE_LIGHT"),
                ("ITYPE_LIGHT", "ITYPE_DARK"),
                ("ITYPE_DARK", "ITYPE_ANIMA"),
            }
            if (at, dt) in wins:
                base = 1
            elif (dt, at) in wins:
                base = -1
            else:
                return 0
            a_rev = "IA_REVERTTRIANGLE" in set(atk_w.get("attributes") or [])
            d_rev = "IA_REVERTTRIANGLE" in set(def_w.get("attributes") or [])
            if a_rev != d_rev:
                return -2 * base
            return base

        def _max_one_round_dmg(
            ch_key: str,
            attacker: dict[str, object],
            defender: dict[str, object],
            diff: str,
            bonus_lv: int,
            defender_hp: int,
        ) -> tuple[int, str]:
            # Complete FE8 src/bmbattle.c upper-bound combat model:
            # per-stage autolevel bounds + caps, WTA/Reaver, weapon/Slayer effectiveness,
            # Pierce/Silencer, IA_NEGATE_DEFENSE, IA_BRAVE, 3x critical hits & IA_NEGATE_CRIT,
            # Eclipse (WPN_EFFECT_HPHALVE), and Stone (0 dmg / 0 crit).
            ast = _unit_stats(attacker, diff, bonus_lv, bound="max")
            dst = _unit_stats(defender, diff, 0, bound="min")
            a_attrs = _unit_attrs(attacker)
            d_attrs = _unit_attrs(defender)
            d_cls = str(defender["class"])
            d_items = [str(it) for it in defender.get("items", []) if str(it)]
            d_weapons = _attack_weapons(defender)
            d_w0 = d_weapons[0] if d_weapons else None
            d_w0_wt = int(d_w0.get("weight") or 0) if d_w0 else 0
            d_w0_bonus = item_bonus_by_sym.get(str(d_w0.get("statBonuses") or ""), {}) if d_w0 else {}
            d_as = max(0, (dst["spd"] + d_w0_bonus.get("spdBonus", 0)) - max(0, d_w0_wt - dst["con"]))
            negate_crit = any(
                "IA_NEGATE_CRIT" in (item_by_id.get(it, {}).get("attributes") or [])
                for it in d_items
            )
            negate_flying = any(
                "IA_NEGATE_FLYING" in (item_by_id.get(it, {}).get("attributes") or [])
                for it in d_items
            )
            best_dmg = 0
            best_w = ""
            for w in _attack_weapons(attacker):
                w_id = str(w["item"])
                if w_id == "ITEM_MONSTER_STONE":
                    continue
                attrs = set(w.get("attributes") or [])
                weff = str(w.get("weaponEffect") or "")
                if weff == "WPN_EFFECT_HPHALVE":
                    # Exact src/bmbattle.c:726-736: rounded up, minimum 1, def=0, crit=0.
                    tot = max(1, (defender_hp + 1) // 2)
                    if tot > best_dmg:
                        best_dmg = tot
                        best_w = w_id
                    continue
                is_mag = bool(attrs & {"IA_MAGIC", "IA_MAGICDAMAGE"})
                neg_def = ("IA_NEGATE_DEFENSE" in attrs) or (
                    str(attacker["class"]) in ("CLASS_WYVERN_KNIGHT", "CLASS_WYVERN_KNIGHT_F")
                )
                mt = int(w.get("might") or 0) + _wta_dmg_bonus(w, d_w0)
                eff_sym = str(w.get("effectiveness") or "")
                if str(attacker["class"]) in ("CLASS_BISHOP", "CLASS_BISHOP_F") and "CA_MONSTER" in d_attrs:
                    mt *= 3
                if eff_sym and d_cls in item_eff_by_sym.get(eff_sym, set()):
                    if not (negate_flying and "Flier" in eff_sym):
                        mt *= 2 if w_id in sacred_twin_2x_items else 3
                wt = int(w.get("weight") or 0)
                icrit = int(w.get("crit") or 0)
                bonus_tbl = item_bonus_by_sym.get(str(w.get("statBonuses") or ""), {})
                pow_eff = ast["pow"] + bonus_tbl.get("powBonus", 0)
                spd_eff = ast["spd"] + bonus_tbl.get("spdBonus", 0)
                skl_eff = ast["skl"] + bonus_tbl.get("sklBonus", 0)
                def_val = 0 if neg_def else (dst["res"] if is_mag else dst["def"])
                per_hit = max(0, pow_eff + mt - def_val)
                a_as = max(0, spd_eff - max(0, wt - ast["con"]))
                hits = 2 if (a_as - d_as) >= 4 else 1
                if "IA_BRAVE" in attrs:
                    hits *= 2
                eff_crit = icrit + (skl_eff // 2) + (15 if "CA_CRITBONUS" in a_attrs else 0) - dst["lck"]
                if negate_crit or eff_crit < 0:
                    eff_crit = 0
                if eff_crit > 0:
                    if "CA_ASSASSIN" in a_attrs and "CA_BOSS" not in d_attrs:
                        per_hit_max = 127
                    else:
                        per_hit_max = min(127, per_hit * 3)
                else:
                    per_hit_max = min(127, per_hit)
                tot = per_hit_max * hits
                if tot > best_dmg:
                    best_dmg = tot
                    best_w = w_id
            return best_dmg, best_w

        def _can_reach_attack_turn1(
            base_terrs: list[list[str]], attacker: dict[str, object], tx: int, ty: int
        ) -> bool:
            ai = list(attacker["ai"])
            if len(ai) >= 1 and ai[0] == "AI_A_06":
                return False
            weapons = _attack_weapons(attacker)
            if not weapons:
                return False
            ranges = [
                (int(w.get("range", {}).get("min", 1)), int(w.get("range", {}).get("max", 1)))
                for w in weapons
            ]
            ai0 = ai[0] if len(ai) >= 1 else ""
            ai3 = int(ai[3], 0) if len(ai) >= 4 else 0
            # Match src/cp_data.c / src/cp_script.c / src/cp_battle.c / include/cp_common.h:
            # only AI_A_03..05 (AiScriptCmd_07_DoStandardActionNoMove) or AI_UNIT_CONFIG_FLAG_STAY
            # (0x20 in ai[3]) restrict AI1 attack movement to the starting tile. AI_B_03 alone
            # never suppresses AI1 movement when AI_A_00 finds a target in Mov + weapon range.
            if ai0 in ("AI_A_03", "AI_A_04", "AI_A_05") or (ai3 & 0x20) != 0:
                move_tiles = {(int(attacker["x"]), int(attacker["y"]))}
            else:
                move_tiles = _reachable_one_turn(
                    base_terrs, str(attacker["class"]), int(attacker["x"]), int(attacker["y"])
                )
            for mx, my in move_tiles:
                dist = abs(mx - tx) + abs(my - ty)
                if any(rmin <= dist <= rmax for rmin, rmax in ranges):
                    return True
            return False

        def _chapter_opening_variants(
            ch_key: str, unit_arrays: list[tuple[str, list[dict[str, object]]]]
        ) -> list[tuple[str, list[tuple[str, list[dict[str, object]]]]]]:
            # Apply supported opening-event faction/AI/withdrawal transitions that run before Turn 1.
            # Verified repo-wide: CH-02 is the sole chapter with an opening-event FACTION_GREEN conversion
            # (GradoCh02_ApplyLegitimacyChoice + GradoCh02_WithdrawRoderichAndGuards in ch02_events.c).
            if ch_key != "CH02":
                return [("default", unit_arrays)]
            variants: list[tuple[str, list[tuple[str, list[dict[str, object]]]]]] = []
            for label, wav_faction, wav_ai in (
                ("CENTRAL", "FACTION_ID_GREEN", ["AI_A_03", "AI_B_03", "0", "0"]),
                ("COUNCIL", "FACTION_ID_RED", ["AI_A_03", "AI_B_03", "0", "0"]),
                ("LOCAL", "FACTION_ID_RED", ["AI_A_00", "AI_B_00", "0", "0"]),
            ):
                vuas = []
                for nm, us in unit_arrays:
                    if nm == "sGradoCh02RoderichGroup":
                        continue  # withdraws before Turn 1
                    if nm == "sGradoCh02WaveringUnits":
                        vuas.append((nm, [{**u, "faction": wav_faction, "ai": list(wav_ai)} for u in us]))
                    else:
                        vuas.append((nm, [dict(u) for u in us]))
                variants.append((label, vuas))
            return variants

        def _audit_chapter_feasibility(
            ch_key: str,
            base_terrs: list[list[str]],
            unit_arrays: list[tuple[str, list[dict[str, object]]]],
            loc_events: dict[tuple[int, int], set[str]],
            ev_text: str,
        ) -> list[str]:
            errs: list[str] = []
            villages = [xy for xy, kinds in loc_events.items() if "VILLAGE" in kinds]
            chests = [xy for xy, kinds in loc_events.items() if "CHEST" in kinds]
            hard_bonus = hard_bonus_by_ch.get(ch_key, 0)
            char_targets = set(
                re.findall(r"\bCHAR\s*\([^,]+,[^,]+,[^,]+,\s*(GRADO_CHAR_[A-Z0-9_]+)\s*\)", ev_text)
            )

            for variant_label, v_unit_arrays in _chapter_opening_variants(ch_key, unit_arrays):
                vtag = "" if variant_label == "default" else f"/{variant_label}"
                # Actual initial player squad (CH-01 starts with Amelia/Duessel/Natasha only, not unrecruited deploy slots)
                if ch_key == "CH01":
                    player_arrs = [us for nm, us in v_unit_arrays if nm == "sGradoCh01InitialPlayerUnits"]
                else:
                    player_arrs = [
                        us
                        for nm, us in v_unit_arrays
                        if nm.endswith("DeploySlots") or nm == "sGradoCh00PlayerUnits"
                    ]
                init_players = [
                    u for us in player_arrs for u in us if u["faction"] == "FACTION_ID_BLUE"
                ]
                green_npcs = [
                    (nm, u)
                    for nm, us in v_unit_arrays
                    for u in us
                    if u["faction"] == "FACTION_ID_GREEN"
                ]
                turn1_reds = [
                    (nm, u)
                    for nm, us in v_unit_arrays
                    for u in us
                    if u["faction"] == "FACTION_ID_RED"
                    and not any(k in nm for k in ("R1", "R2", "Reinforce", "Summon", "Surge"))
                ]

                # 1. Multi-turn village & eligible chest pillage counterplay (AI_B_04 / AI_B_05 / AI_B_11)
                for arr_name, u in turn1_reds:
                    ai = list(u["ai"])
                    if len(ai) < 2 or ai[1] not in ("AI_B_04", "AI_B_05", "AI_B_11"):
                        continue
                    delay = 1 if ai[1] == "AI_B_11" else 0
                    targets: list[tuple[str, tuple[int, int]]] = [("village", xy) for xy in villages]
                    if _can_unlock_chest(u):
                        targets.extend(("chest", xy) for xy in chests)
                    for kind_label, (vx, vy) in targets:
                        et = _min_turns(base_terrs, str(u["class"]), int(u["x"]), int(u["y"]), vx, vy)
                        if et is None:
                            continue
                        enemy_turn = et + delay
                        if enemy_turn < 2:
                            errs.append(
                                f"{ch_key}{vtag} {arr_name} pillager {u['char']}@({u['x']},{u['y']}) "
                                f"loots {kind_label} ({vx},{vy}) on Turn 1 Enemy Phase"
                            )
                        # Unlike destroyed villages, an AI_B_05 chest thief carries the pilfered item
                        # with US_DROP_ITEM until reaching a registered red escape point; counterplay
                        # holds when a player can reach the escape point before the thief exits.
                        if kind_label == "chest" and ai[1] == "AI_B_05":
                            cp_data_src = (GRADO / "providers/cp_data.c").read_text(encoding="utf-8")
                            esc_pts: list[tuple[int, int]] = []
                            m_tbl = re.search(
                                rf"\[CHAPTER_L_{ch_key[2:].lstrip('0') or '0'}\]\s*=\s*(sGrado\w+)",
                                cp_data_src,
                            )
                            if m_tbl:
                                m_arr = re.search(
                                    rf"{m_tbl.group(1)}\[\]\s*=\s*\{{(.*?)\}};",
                                    cp_data_src,
                                    re.DOTALL,
                                )
                                if m_arr:
                                    for xm, ym in re.findall(r"\{\s*(\d+)\s*,\s*(\d+)\s*,", m_arr.group(1)):
                                        if int(xm) != 0xFF:
                                            esc_pts.append((int(xm), int(ym)))
                            if not esc_pts:
                                errs.append(
                                    f"{ch_key}{vtag} {arr_name} AI_B_05 chest thief {u['char']}@({u['x']},{u['y']}) "
                                    f"lacks a registered gRedAiEscapePoints exit in providers/cp_data.c"
                                )
                            else:
                                best_esc: tuple[int, tuple[int, int]] | None = None
                                for ex, ey in esc_pts:
                                    esc_t = _min_turns(base_terrs, str(u["class"]), vx, vy, ex, ey)
                                    if esc_t is not None and (best_esc is None or esc_t < best_esc[0]):
                                        best_esc = (esc_t, (ex, ey))
                                if best_esc is None:
                                    errs.append(
                                        f"{ch_key}{vtag} {arr_name} chest thief {u['char']}@({u['x']},{u['y']}) "
                                        f"has no reachable escape route from chest ({vx},{vy}) to registered exits {esc_pts}"
                                    )
                                else:
                                    escape_turn = enemy_turn + best_esc[0]
                                    ex, ey = best_esc[1]
                                    p_esc_turns = [
                                        _min_turns(base_terrs, str(p["class"]), int(p["x"]), int(p["y"]), ex, ey)
                                        for p in init_players
                                    ]
                                    valid_pe = [t for t in p_esc_turns if t is not None]
                                    if not valid_pe or min(valid_pe) > escape_turn:
                                        errs.append(
                                            f"{ch_key}{vtag} {arr_name} chest thief {u['char']}@({u['x']},{u['y']}) "
                                            f"escapes at ({ex},{ey}) on Turn {escape_turn} before any player "
                                            f"(min={min(valid_pe) if valid_pe else None})"
                                        )
                                # Also require at least one starting player to be able to reach the chest itself.
                                p_chest_turns = [
                                    _min_turns(base_terrs, str(p["class"]), int(p["x"]), int(p["y"]), vx, vy)
                                    for p in init_players
                                ]
                                if not any(t is not None for t in p_chest_turns):
                                    errs.append(
                                        f"{ch_key}{vtag} {arr_name} chest ({vx},{vy}) is unreachable by every starting player"
                                    )
                        else:
                            player_turns = [
                                _min_turns(base_terrs, str(p["class"]), int(p["x"]), int(p["y"]), vx, vy)
                                for p in init_players
                            ]
                            valid_pt = [t for t in player_turns if t is not None]
                            if not valid_pt or min(valid_pt) > enemy_turn:
                                errs.append(
                                    f"{ch_key}{vtag} {arr_name} pillager {u['char']}@({u['x']},{u['y']}) "
                                    f"loots {kind_label} ({vx},{vy}) on Turn {enemy_turn} before any player "
                                    f"(min={min(valid_pt) if valid_pt else None})"
                                )
                        # CH-01 Village 2 (11,7) requires Amelia specifically to recruit Reva & close the village
                        if ch_key == "CH01" and kind_label == "village" and (vx, vy) == (11, 7):
                            amelia_u = next(p for p in init_players if p["char"] == "GRADO_CHAR_AMELIA")
                            am_t = _min_turns(
                                base_terrs, str(amelia_u["class"]), int(amelia_u["x"]), int(amelia_u["y"]), vx, vy
                            )
                            if am_t is None or am_t > enemy_turn:
                                errs.append(
                                    f"{ch_key}{vtag} {arr_name} pillager {u['char']}@({u['x']},{u['y']}) "
                                    f"destroys Reva village (11,7) on Turn {enemy_turn} before Amelia ({am_t}T)"
                                )

                # 2. Zero Turn-1 lethal attacks against ANY Green NPC (Easy/Normal/Hard) + combined check for unreachable NPCs
                for _gnm, g in green_npcs:
                    gx, gy = int(g["x"]), int(g["y"])
                    any_p_adj_t1 = any(
                        any(
                            abs(px - gx) + abs(py - gy) == 1
                            for px, py in _reachable_one_turn(
                                base_terrs, str(p["class"]), int(p["x"]), int(p["y"])
                            )
                        )
                        for p in init_players
                    )
                    # Build exact Easy / Normal / Hard Turn-1 enemy cohorts:
                    # shared arrays (lacking Easy/Normal/Hard tags) belong to ALL three difficulties;
                    # chapters with a dedicated *Easy formation swap *Normal out for *Easy while
                    # keeping shared arrays; *Hard* extra spawns belong exclusively to Hard.
                    has_easy_formation = any("Easy" in nm for nm, _ in turn1_reds)
                    easy_cohort = [
                        (nm, r)
                        for nm, r in turn1_reds
                        if "Hard" not in nm and (not has_easy_formation or "Normal" not in nm)
                    ]
                    normal_cohort = [
                        (nm, r)
                        for nm, r in turn1_reds
                        if "Easy" not in nm and "Hard" not in nm
                    ]
                    hard_cohort = [
                        (nm, r)
                        for nm, r in turn1_reds
                        if "Easy" not in nm
                    ]
                    for cohort_name, cohort, bonus in (
                        ("Easy", easy_cohort, 0),
                        ("Normal", normal_cohort, 0),
                        ("Hard", hard_cohort, hard_bonus),
                    ):
                        if not cohort:
                            continue
                        g_hp = _npc_min_hp(ch_key, g, cohort_name)
                        combined = 0
                        for rnm, r in cohort:
                            if _can_reach_attack_turn1(base_terrs, r, gx, gy):
                                dmg, wname = _max_one_round_dmg(ch_key, r, g, cohort_name, bonus, g_hp)
                                combined += dmg
                                if dmg >= g_hp:
                                    errs.append(
                                        f"{ch_key}{vtag} [{cohort_name}] {rnm} {r['char']}({r['class']}@{r['x']},{r['y']}) "
                                        f"one-shots Green {g['char']}@({gx},{gy}) on Turn 1 ({dmg} >= {g_hp} HP w/ {wname})"
                                    )
                        if not any_p_adj_t1 and combined >= g_hp:
                            errs.append(
                                f"{ch_key}{vtag} [{cohort_name}] Turn-1 unreachable Green {g['char']}@({gx},{gy}) "
                                f"faces combined lethal Turn-1 damage ({combined} >= {g_hp} HP)"
                            )

                # 3. Red CHAR talk targets on maps with Green NPCs must not attack Green NPCs on Turn 1
                for rnm, r in turn1_reds:
                    if str(r["char"]) in char_targets and green_npcs:
                        for _gnm, g in green_npcs:
                            if _can_reach_attack_turn1(base_terrs, r, int(g["x"]), int(g["y"])):
                                errs.append(
                                    f"{ch_key}{vtag} persuadable {rnm} {r['char']}@({r['x']},{r['y']}) "
                                    f"attacks Green {g['char']}@({g['x']},{g['y']}) on Turn 1"
                                )

            return errs

        all_ch_data: dict[str, tuple[list[list[str]], list[tuple[str, list[dict[str, object]]]], dict[tuple[int, int], set[str]], str]] = {}
        for ch_key, tup in EXPECTED_TILESETS.items():
            tc_num = TILE_CONFIG_ID_TO_NUM[tup[3]]
            terrains = self.tile_configs[tc_num]
            grid = load_map_metatiles(ch_key)
            w, h = CHAPTER_DIMS[ch_key]
            base_terrs = [[terrains[grid[y][x]] for x in range(w)] for y in range(h)]
            ev_text = (GRADO / "src" / f"{ch_key.lower()}_events.c").read_text(encoding="utf-8")
            unit_arrays = parse_unit_arrays(ev_text)
            loc_events = parse_location_events(ch_key)
            all_ch_data[ch_key] = (base_terrs, unit_arrays, loc_events, ev_text)
            with self.subTest(chapter=ch_key):
                self.assertEqual(
                    _audit_chapter_feasibility(ch_key, base_terrs, unit_arrays, loc_events, ev_text),
                    [],
                )

        # 4. Timed objective turn budgets & Rescue Aid >= Con checks
        def _unit_con_aid(cname: str, cls_id: str) -> tuple[int, int]:
            cl = class_by_id[cls_id]
            ch = char_by_num.get(char_ids[cname], {})
            con = int(cl["base"]["con"]) + int(ch.get("base", {}).get("con", 0))
            attrs = set(cl.get("attributes", [])) | set(ch.get("attributes", []))
            if "CA_MOUNTEDAID" in attrs:
                aid = (20 if "CA_FEMALE" in attrs else 25) - con
            else:
                aid = con - 1
            return con, aid

        def _find_unit(ch_key: str, char_name: str, faction: str | None = None) -> dict[str, object]:
            matches = [
                u
                for nm, us in all_ch_data[ch_key][1]
                for u in us
                if u["char"] == char_name
                and (faction is None or u["faction"] == faction)
                and (faction != "FACTION_ID_BLUE" or nm.endswith("DeploySlots") or nm == "sGradoCh00PlayerUnits")
            ]
            self.assertTrue(matches, f"{ch_key} missing unit {char_name} ({faction})")
            return matches[0]

        def _check_timed_route(
            ch_key: str,
            cls_id: str,
            src_xy: tuple[int, int],
            dst_xy: tuple[int, int],
            end_turn: int,
        ) -> list[str]:
            # TURN(..., Ending, N, 0, FACTION_BLUE) runs at the start of Turn N Blue Phase
            # before player actions (src/bm.c:94-118), so playable player turns = N - 1.
            playable_turns = end_turn - 1
            t_req = _min_turns(all_ch_data[ch_key][0], cls_id, src_xy[0], src_xy[1], dst_xy[0], dst_xy[1])
            if t_req is None:
                return [f"{ch_key} timed objective {src_xy}->{dst_xy} unreachable"]
            if t_req > playable_turns:
                return [
                    f"{ch_key} timed objective {src_xy}->{dst_xy} takes {t_req}T > "
                    f"{playable_turns} playable turns (ends start of Turn {end_turn} Blue Phase)"
                ]
            return []

        def _check_escort_pickup_and_delivery(
            ch_key: str,
            carrier_cls: str,
            carrier_xy: tuple[int, int],
            envoy_xy: tuple[int, int],
            zone_tiles: list[tuple[int, int]],
            end_turn: int,
        ) -> tuple[list[str], int | None, int | None]:
            # Model two-leg escort conservatively (without Canto):
            # Leg 1: move adjacent to the stationary envoy and perform Rescue (consumes at least 1 turn).
            # Leg 2: move from that adjacent tile into any passable delivery-zone tile.
            bt = all_ch_data[ch_key][0]
            h, w = len(bt), len(bt[0])
            playable_turns = end_turn - 1
            ex, ey = envoy_xy
            best_total: int | None = None
            best_deliver_only: int | None = None
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                ax, ay = ex + dx, ey + dy
                if not (0 <= ax < w and 0 <= ay < h):
                    continue
                t_reach_adj = _min_turns(bt, carrier_cls, carrier_xy[0], carrier_xy[1], ax, ay)
                if t_reach_adj is None:
                    continue
                # Rescue consumes the carrier's action on the arrival turn (min 1 turn if already adjacent).
                t_pickup = max(1, t_reach_adj)
                for zx, zy in zone_tiles:
                    t_deliv = _min_turns(bt, carrier_cls, ax, ay, zx, zy)
                    if t_deliv is None:
                        continue
                    if best_deliver_only is None or t_deliv < best_deliver_only:
                        best_deliver_only = t_deliv
                    tot = t_pickup + t_deliv
                    if best_total is None or tot < best_total:
                        best_total = tot
            if best_total is None:
                return (
                    [f"{ch_key} escort route {carrier_xy}->pickup@{envoy_xy}->zone unreachable"],
                    None,
                    best_deliver_only,
                )
            if best_total > playable_turns:
                return (
                    [
                        f"{ch_key} escort route {carrier_xy}->pickup@{envoy_xy}->zone takes "
                        f"{best_total}T > {playable_turns} playable turns (ends start of Turn {end_turn})"
                    ],
                    best_total,
                    best_deliver_only,
                )
            return [], best_total, best_deliver_only

        timed_checks = [
            ("CH09", "GRADO_CHAR_AMELIA", (11, 2)),
            ("CH09", "GRADO_CHAR_DUESSEL", (2, 3)),
            ("CH10", "GRADO_CHAR_AMELIA", (2, 1)),
            ("CH10", "GRADO_CHAR_AMELIA", (16, 1)),
            ("CH18", "GRADO_CHAR_CORMAG", (22, 14)),
            ("CH18X", "GRADO_CHAR_AMELIA", (12, 2)),
            ("CH18X", "GRADO_CHAR_AMELIA", (12, 14)),
        ]
        for ch_key, char_name, dst_xy in timed_checks:
            u = _find_unit(ch_key, char_name, "FACTION_ID_BLUE")
            self.assertEqual(
                _check_timed_route(
                    ch_key, str(u["class"]), (int(u["x"]), int(u["y"])), dst_xy, end_turn_by_ch[ch_key]
                ),
                [],
            )

        # CH-15: derive Tana & Envoy positions from parsed units and model full pickup + temple delivery before Turn 9.
        ch15_tana = _find_unit("CH15", "GRADO_CHAR_TANA", "FACTION_ID_BLUE")
        ch15_envoy = _find_unit("CH15", "GRADO_CHAR_CH15_ENVOY", "FACTION_ID_GREEN")
        ch15_zone_m = re.search(
            r"\bAREA\s*\([^,]+,\s*EventScr_GradoCh15_TempleArrival\s*,\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*\)",
            all_ch_data["CH15"][3],
        )
        self.assertIsNotNone(ch15_zone_m, "CH15 missing EventScr_GradoCh15_TempleArrival AREA coordinates")
        zx1, zy1, zx2, zy2 = (int(ch15_zone_m.group(i)) for i in range(1, 5))
        ch15_zone_tiles = [(zx, zy) for zy in range(zy1, zy2 + 1) for zx in range(zx1, zx2 + 1)]
        ch15_escort_errs, ch15_total_t, ch15_deliver_only_t = _check_escort_pickup_and_delivery(
            "CH15",
            str(ch15_tana["class"]),
            (int(ch15_tana["x"]), int(ch15_tana["y"])),
            (int(ch15_envoy["x"]), int(ch15_envoy["y"])),
            ch15_zone_tiles,
            end_turn_by_ch["CH15"],
        )
        self.assertEqual(ch15_escort_errs, [])
        self.assertIsNotNone(ch15_total_t)
        self.assertIsNotNone(ch15_deliver_only_t)
        # Negative control: arriving on the Blue-Phase ending turn (t_req == end_turn > end_turn - 1) fails closed.
        ch09_amelia = _find_unit("CH09", "GRADO_CHAR_AMELIA", "FACTION_ID_BLUE")
        ch09_t = _min_turns(
            all_ch_data["CH09"][0], str(ch09_amelia["class"]), int(ch09_amelia["x"]), int(ch09_amelia["y"]), 11, 2
        )
        self.assertIsNotNone(ch09_t)
        self.assertTrue(
            _check_timed_route(
                "CH09", str(ch09_amelia["class"]), (int(ch09_amelia["x"]), int(ch09_amelia["y"])), (11, 2), int(ch09_t)
            )
        )
        # Negative control: CH-15 deadline that fits only the carrying leg (end_turn = deliver_only + 1)
        # fails closed once pickup travel + Rescue is modeled.
        self.assertGreater(int(ch15_total_t), int(ch15_deliver_only_t))
        over_budget_errs, _, _ = _check_escort_pickup_and_delivery(
            "CH15",
            str(ch15_tana["class"]),
            (int(ch15_tana["x"]), int(ch15_tana["y"])),
            (int(ch15_envoy["x"]), int(ch15_envoy["y"])),
            ch15_zone_tiles,
            int(ch15_deliver_only_t) + 1,
        )
        self.assertTrue(over_budget_errs)

        # Escort units must be rescuable by deployed mounted/flying allies (Con <= Aid)
        for esc_char, esc_cls, carrier_char, carrier_cls in (
            ("GRADO_CHAR_CH11_GRAIN_WAGON", "CLASS_CIVILIAN_M1", "GRADO_CHAR_CORMAG", "CLASS_WYVERN_RIDER"),
            ("GRADO_CHAR_CH15_ENVOY", "CLASS_BISHOP", "GRADO_CHAR_TANA", "CLASS_FALCON_KNIGHT"),
            ("GRADO_CHAR_CH16_EVACUEE", "CLASS_CIVILIAN_M1", "GRADO_CHAR_CORMAG", "CLASS_WYVERN_RIDER"),
        ):
            con, _ = _unit_con_aid(esc_char, esc_cls)
            _, aid = _unit_con_aid(carrier_char, carrier_cls)
            self.assertLessEqual(con, aid, f"{esc_char} Con {con} exceeds {carrier_char} Aid {aid}")

        # 5. Pre-fix negative controls proving every fixed chapter-design bug fails closed
        def _mutate_unit(
            ch_key: str, arr_name: str, idx: int, patch: dict[str, object]
        ) -> list[str]:
            bt, uas, le, txt = all_ch_data[ch_key]
            matched = 0
            mut = []
            for nm, us in uas:
                new_us = []
                for i, u in enumerate(us):
                    if nm == arr_name and i == idx:
                        matched += 1
                        new_us.append({**u, **patch})
                    else:
                        new_us.append(dict(u))
                mut.append((nm, new_us))
            self.assertEqual(matched, 1, f"_mutate_unit did not match {ch_key}.{arr_name}[{idx}]")
            return _audit_chapter_feasibility(ch_key, bt, mut, le, txt)

        # CH-01 reported bug: X2 at (15,7) AI_B_04 destroys Village 2 on Turn 2 before player/Amelia; X1 at (7,4) AI_B_04 destroys V1 Turn 1 & V2 Turn 2
        e_ch01_x2 = _mutate_unit("CH01", "sGradoCh01EnemiesNormal", 1, {"x": 15, "y": 7, "ai": ["AI_A_00", "AI_B_04", "0", "0"]})
        self.assertTrue(any("(11,7)" in e and "Turn 2" in e for e in e_ch01_x2), e_ch01_x2)
        e_ch01_x1 = _mutate_unit("CH01", "sGradoCh01EnemiesNormal", 0, {"x": 7, "y": 4, "ai": ["AI_A_00", "AI_B_04", "0", "0"]})
        self.assertTrue(any("(5,4)" in e and "Turn 1" in e for e in e_ch01_x1), e_ch01_x1)

        # CH-04: Bael at (16,8) & Mercenary at (10,2) AI_A_00 (even with AI_B_03!) one-shot unreachable CIV-02/CIV-03/Rein on Turn 1
        e_ch04_bael = _mutate_unit("CH04", "sGradoCh04EnemiesNormal", 5, {"x": 16, "y": 8})
        self.assertTrue(any("GRADO_CHAR_CH04_CIV_03" in e or "GRADO_CHAR_REIN" in e for e in e_ch04_bael), e_ch04_bael)
        e_ch04_merc = _mutate_unit("CH04", "sGradoCh04EnemiesNormal", 1, {"ai": ["AI_A_00", "AI_B_00", "0", "0"]})
        self.assertTrue(any("GRADO_CHAR_CH04_CIV_02" in e for e in e_ch04_merc), e_ch04_merc)
        e_ch04_merc_a0_b3 = _mutate_unit("CH04", "sGradoCh04EnemiesNormal", 1, {"ai": ["AI_A_00", "AI_B_03", "0", "0"]})
        self.assertTrue(any("GRADO_CHAR_CH04_CIV_02" in e for e in e_ch04_merc_a0_b3), e_ch04_merc_a0_b3)

        # CH-09, CH-10, CH-11, CH-13, CH-14, CH-16, CH-18, CH-FINAL pre-fix regressions
        self.assertTrue(_mutate_unit("CH09", "sGradoCh09Enemies", 0, {"x": 7, "y": 6}))
        self.assertTrue(_mutate_unit("CH10", "sGradoCh10Enemies", 0, {"x": 5, "y": 6}))
        self.assertTrue(_mutate_unit("CH10", "sGradoCh10Enemies", 1, {"x": 15, "y": 6}))
        self.assertTrue(_mutate_unit("CH11", "sGradoCh11Enemies", 0, {"x": 8, "y": 7}))
        self.assertTrue(_mutate_unit("CH13", "sGradoCh13Enemies", 0, {"ai": ["AI_A_00", "AI_B_00", "0", "0"]}))
        self.assertTrue(_mutate_unit("CH13", "sGradoCh13Enemies", 0, {"ai": ["AI_A_00", "AI_B_03", "0", "0"]}))
        self.assertTrue(_mutate_unit("CH13", "sGradoCh13Enemies", 2, {"x": 17, "y": 6}))
        self.assertTrue(_mutate_unit("CH14", "sGradoCh14Enemies", 0, {"x": 12, "y": 7}))
        self.assertTrue(_mutate_unit("CH14", "sGradoCh14HostileExtra", 0, {"x": 14, "y": 9}))
        self.assertTrue(_mutate_unit("CH16", "sGradoCh16RetainedDataExtra", 0, {"ai": ["AI_A_00", "AI_B_00", "0", "0"]}))
        self.assertTrue(_mutate_unit("CH18", "sGradoCh18Enemies", 0, {"x": 6, "y": 13}))
        self.assertTrue(_mutate_unit("CH18", "sGradoCh18Enemies", 1, {"x": 19, "y": 13}))
        self.assertTrue(_mutate_unit("CHFINAL", "sGradoChFinalEnemies", 0, {"x": 11, "y": 12}))
        e_chfinal_gorgon = _mutate_unit("CHFINAL", "sGradoChFinalWitnessWave", 0, {"x": 11, "y": 11, "ai": ["AI_A_00", "AI_B_00", "0", "0"]})
        self.assertTrue(any("[Normal]" in e and "GRADO_CHAR_CHFINAL_MED_NPC" in e for e in e_chfinal_gorgon), e_chfinal_gorgon)
        self.assertTrue(_mutate_unit("CHFINAL", "sGradoChFinalMartyrWave", 0, {"x": 14, "y": 13}))

        # Per-stage autolevel variance/rounding lethal-threshold negative control:
        # A level-6 autoleveled Fighter (base Pow 5, growth 55, Iron Axe Mt 8) has floored combined
        # growth int(55*5/100)=2 -> Pow 7 -> 7+8-0=15 < 16 HP, whereas GetAutoleveledStatIncrease's
        # max roll (tot=275, var_max=68-34=34 -> eff=309 -> ceil=4) yields Pow 9 -> 9+8=17 >= 16 HP.
        e_autolv_roll = _mutate_unit(
            "CH04",
            "sGradoCh04EnemiesNormal",
            0,
            {"class": "CLASS_FIGHTER", "level": 6, "autolevel": True, "x": 4, "y": 2, "items": ["ITEM_AXE_IRON"], "ai": ["AI_A_00", "AI_B_00", "0", "0"]},
        )
        self.assertTrue(any("[Normal]" in e and "GRADO_CHAR_CH04_CIV_01" in e for e in e_autolv_roll), e_autolv_roll)

        # Chest-theft race & AiGetChestUnlockItemSlot negative controls (CH-05 Lyon Box chest at (8,2)):
        # 1) Lockpick + CA_STEAL Thief or Chest Key unit with <5 items next to (8,2) fails closed.
        e_chest_thief = _mutate_unit(
            "CH05",
            "sGradoCh05EnemiesNormal",
            0,
            {"class": "CLASS_THIEF", "x": 8, "y": 3, "items": ["ITEM_SWORD_IRON", "ITEM_LOCKPICK"], "ai": ["AI_A_00", "AI_B_04", "0", "0"]},
        )
        self.assertTrue(any("chest (8,2)" in e for e in e_chest_thief), e_chest_thief)
        e_chest_key = _mutate_unit(
            "CH05",
            "sGradoCh05EnemiesNormal",
            0,
            {"class": "CLASS_BRIGAND", "x": 8, "y": 3, "items": ["ITEM_AXE_IRON", "ITEM_CHESTKEY"], "ai": ["AI_A_00", "AI_B_04", "0", "0"]},
        )
        self.assertTrue(any("chest (8,2)" in e for e in e_chest_key), e_chest_key)
        # 2) Non-steal class with only Lockpick, or Thief with full 5-item inventory, cannot loot chests.
        e_chest_no_steal = _mutate_unit(
            "CH05",
            "sGradoCh05EnemiesNormal",
            0,
            {"class": "CLASS_BRIGAND", "x": 8, "y": 3, "items": ["ITEM_AXE_IRON", "ITEM_LOCKPICK"], "ai": ["AI_A_00", "AI_B_04", "0", "0"]},
        )
        self.assertEqual(e_chest_no_steal, [])
        e_chest_full_inv = _mutate_unit(
            "CH05",
            "sGradoCh05EnemiesNormal",
            0,
            {"class": "CLASS_THIEF", "x": 8, "y": 3, "items": ["ITEM_SWORD_IRON", "ITEM_LOCKPICK", "ITEM_VULNERARY", "ITEM_VULNERARY", "ITEM_VULNERARY"], "ai": ["AI_A_00", "AI_B_04", "0", "0"]},
        )
        self.assertEqual(e_chest_full_inv, [])

        # CH-02 CENTRAL opening-event Green conversion negative controls:
        # Reverting OATHSWORN Fighter to (10,3)/AI_A_00 or INGRID_THIEF to (10,6) fails closed under CENTRAL.
        e_ch02_fighter = _mutate_unit(
            "CH02",
            "sGradoCh02EnemyUnitsNormal",
            0,
            {"x": 10, "y": 3, "ai": ["AI_A_00", "AI_B_00", "0", "0"]},
        )
        self.assertTrue(any("CH02/CENTRAL" in e and "GRADO_CHAR_CH02_WAVERING_GARRISON" in e for e in e_ch02_fighter), e_ch02_fighter)
        e_ch02_thief = _mutate_unit(
            "CH02",
            "sGradoCh02EnemyUnitsNormal",
            2,
            {"x": 10, "y": 6, "ai": ["AI_A_00", "AI_B_00", "0", "0"]},
        )
        self.assertTrue(any("CH02/CENTRAL" in e and "GRADO_CHAR_CH02_WAVERING_GARRISON" in e for e in e_ch02_thief), e_ch02_thief)
        # Negative control: placing CH-02 AI_B_05 Thief at (14,7) triggers Turn 1 instant chest loot failure!
        e_ch02_thief_t1_loot = _mutate_unit(
            "CH02",
            "sGradoCh02EnemyUnitsNormal",
            2,
            {"x": 14, "y": 7},
        )
        self.assertTrue(any("loots chest (14,5) on Turn 1 Enemy Phase" in e for e in e_ch02_thief_t1_loot), e_ch02_thief_t1_loot)

        # IA_BRAVE lethal-boundary negative control:
        # Non-autoleveled Lv1 Thief (Pow 3, Spd 9, Con 6) with ITEM_SWORD_BRAVE (Mt 9, Wt 12 -> AS 3)
        # against CH-04 CIV-01 (16 HP, Def 0, Spd 0, Hoplon Shield negating crit):
        # 1 strike = 12 < 16 HP (non-doubling: AS 3 - 0 < 4), while IA_BRAVE doubles hits to 24 >= 16 HP.
        self.assertIn("ITEM_HOPLON_SHIELD", item_by_id)
        ch04_bt, ch04_uas, ch04_le, ch04_txt = all_ch_data["CH04"]
        brave_uas = []
        brave_hits = 0
        for nm, us in ch04_uas:
            new_us = []
            for i, u in enumerate(us):
                u2 = dict(u)
                if nm == "sGradoCh04NpcUnits" and i == 0:
                    u2["items"] = ["ITEM_HOPLON_SHIELD"]
                    brave_hits += 1
                if nm == "sGradoCh04EnemiesNormal" and i == 0:
                    u2.update({"class": "CLASS_THIEF", "level": 1, "autolevel": False, "x": 6, "y": 4, "items": ["ITEM_SWORD_BRAVE"], "ai": ["AI_A_00", "AI_B_00", "0", "0"]})
                    brave_hits += 1
                new_us.append(u2)
            brave_uas.append((nm, new_us))
        self.assertEqual(brave_hits, 2)
        e_brave = _audit_chapter_feasibility("CH04", ch04_bt, brave_uas, ch04_le, ch04_txt)
        self.assertTrue(any("ITEM_SWORD_BRAVE" in e and "GRADO_CHAR_CH04_CIV_01" in e for e in e_brave), e_brave)

        # Crit-only lethal-boundary negative control (plus IA_NEGATE_CRIT verification):
        # Non-autoleveled Lv1 Soldier (Pow 3, Skl 0, Spd 1, Con 6) with ITEM_LANCE_KILLER (Mt 10, Wt 9, Crit 30 -> AS 0)
        # vs CH-04 CIV-01 (16 HP, Def 0, Lck 0, Spd 0): non-crit = 13 < 16 HP (1 hit), crit = 39 >= 16 HP -> FAILS.
        # Adding ITEM_HOPLON_SHIELD (IA_NEGATE_CRIT) to CIV-01 drops effective crit to 0 -> < 16 HP -> PASSES.
        e_crit_only = _mutate_unit(
            "CH04",
            "sGradoCh04EnemiesNormal",
            0,
            {"class": "CLASS_SOLDIER", "level": 1, "autolevel": False, "x": 6, "y": 4, "items": ["ITEM_LANCE_KILLER"], "ai": ["AI_A_00", "AI_B_00", "0", "0"]},
        )
        self.assertTrue(any("ITEM_LANCE_KILLER" in e and "GRADO_CHAR_CH04_CIV_01" in e for e in e_crit_only), e_crit_only)
        hoplon_uas = []
        hoplon_hits = 0
        for nm, us in ch04_uas:
            new_us = []
            for i, u in enumerate(us):
                u2 = dict(u)
                if nm == "sGradoCh04NpcUnits" and i == 0:
                    u2["items"] = ["ITEM_HOPLON_SHIELD"]
                    hoplon_hits += 1
                if nm == "sGradoCh04EnemiesNormal" and i == 0:
                    u2.update({"class": "CLASS_SOLDIER", "level": 1, "autolevel": False, "x": 6, "y": 4, "items": ["ITEM_LANCE_KILLER"], "ai": ["AI_A_00", "AI_B_00", "0", "0"]})
                    hoplon_hits += 1
                new_us.append(u2)
            hoplon_uas.append((nm, new_us))
        self.assertEqual(hoplon_hits, 2)
        self.assertEqual(_audit_chapter_feasibility("CH04", ch04_bt, hoplon_uas, ch04_le, ch04_txt), [])

        # Eclipse (WPN_EFFECT_HPHALVE) odd-HP (7 -> 4) & 1-HP (1 -> 1 lethal) boundary controls:
        eclipse_atk = {
            "char": "GRADO_CHAR_CH04_GUARD_TROOP",
            "class": "CLASS_DRUID",
            "faction": "FACTION_ID_RED",
            "level": 1,
            "autolevel": False,
            "x": 6,
            "y": 4,
            "items": ["ITEM_DARK_ECLIPSE"],
            "ai": ["AI_A_00", "AI_B_00", "0", "0"],
        }
        civ01 = next(u for nm, us in ch04_uas if nm == "sGradoCh04NpcUnits" for u in us)
        self.assertEqual(_max_one_round_dmg("CH04", eclipse_atk, civ01, "Normal", 0, 7), (4, "ITEM_DARK_ECLIPSE"))
        self.assertEqual(_max_one_round_dmg("CH04", eclipse_atk, civ01, "Normal", 0, 1), (1, "ITEM_DARK_ECLIPSE"))

        # Easy shared-array cohort negative controls:
        # Shared enemy arrays (CH-FINAL Draco Zombie & CH-02 Easy Thief under CENTRAL) must fail under [Easy].
        e_chfinal_easy = _mutate_unit("CHFINAL", "sGradoChFinalEnemies", 0, {"x": 11, "y": 12})
        self.assertTrue(any("[Easy]" in e and "GRADO_CHAR_CHFINAL_MED_NPC" in e for e in e_chfinal_easy), e_chfinal_easy)
        e_ch02_easy_thief = _mutate_unit("CH02", "sGradoCh02EnemyUnitsEasy", 1, {"x": 10, "y": 6, "ai": ["AI_A_00", "AI_B_00", "0", "0"]})
        self.assertTrue(any("CH02/CENTRAL" in e and "[Easy]" in e and "GRADO_CHAR_CH02_WAVERING_GARRISON" in e for e in e_ch02_easy_thief), e_ch02_easy_thief)

    def test_tc_grado_chapter_destpos_001_all_22_chapters_goal_tile_markers(self) -> None:
        """TC-GRADO-CHAPTER-DESTPOS-001 (#681): verify all 22 Restoration of Grado chapters
        explicitly set ROMChapterData.destPosX/destPosY (no C zero-init (0,0) stray markers
        on non-destination chapters, and exact walkable Seize/Escape/Temple/Banner tiles on
        destination chapters) and wiki data_loader honors C zero-init semantics."""
        expected_non_dest = {
            "CH00", "CH01", "CH05X", "CH07", "CH09", "CH10",
            "CH12", "CH13", "CH17", "CH18", "CH18X", "CHFINAL",
        }
        expected_dest: dict[str, tuple[int, int]] = {
            "CH02": (14, 1),  # Seize(14, 1)
            "CH03": (8, 2),   # AREA(0, EventScr_GradoCh03_CaptureBanner, 8, 2, 8, 2)
            "CH04": (0, 4),   # AREA(0, EventScr_GradoCh04_EscapeTile, 0, 3, 0, 5)
            "CH05": (15, 5),  # Seize(15, 5)
            "CH06": (22, 8),  # Seize(22, 8)
            "CH08": (15, 6),  # Seize(15, 6)
            "CH11": (24, 8),  # Seize_(0, EventScr_GradoCh11_TrySeizeDepot, 24, 8)
            "CH14": (22, 2),  # Seize(22, 2)
            "CH15": (21, 7),  # Seize(21, 7) + AREA(0, EventScr_GradoCh15_TempleArrival, 20, 6, 22, 8)
            "CH16": (1, 8),   # AREA(0, EventScr_GradoCh16_WestEscape, 1, 6, 1, 10)
        }
        self.assertEqual(expected_non_dest | set(expected_dest), set(EXPECTED_TILESETS))
        self.assertEqual(expected_non_dest & set(expected_dest), set())

        def _audit_destpos_text(chdata_src: str) -> list[str]:
            errors: list[str] = []
            seen: set[str] = set()
            for m in re.finditer(
                r"static\s+const\s+struct\s+ROMChapterData\s+sGradoCh([A-Za-z0-9]+)ChapterData\s*=\s*\{(.*?)\n\};",
                chdata_src,
                re.DOTALL,
            ):
                ch_key = "CH" + m.group(1).upper()
                body = m.group(2)
                seen.add(ch_key)
                dx_m = re.search(r"\.destPosX\s*=\s*(0x[0-9A-Fa-f]+|\d+)", body)
                dy_m = re.search(r"\.destPosY\s*=\s*(0x[0-9A-Fa-f]+|\d+)", body)
                # C designated initializers zero-initialize omitted fields (0, NOT 0xFF).
                dx = int(dx_m.group(1), 0) if dx_m else 0
                dy = int(dy_m.group(1), 0) if dy_m else 0
                if ch_key in expected_non_dest:
                    if dx != 0xFF or dy != 0:
                        errors.append(
                            f"{ch_key}: non-destination chapter has destPos=({dx:#x}, {dy}) != (0xff, 0)"
                        )
                elif ch_key in expected_dest:
                    ex, ey = expected_dest[ch_key]
                    if (dx, dy) != (ex, ey):
                        errors.append(
                            f"{ch_key}: destination chapter has destPos=({dx}, {dy}) != expected ({ex}, {ey})"
                        )
                    grid = load_map_metatiles(ch_key)
                    h, w = len(grid), len(grid[0])
                    if not (0 <= dx < w and 0 <= dy < h):
                        errors.append(f"{ch_key}: destPos=({dx}, {dy}) out of bounds ({w}x{h})")
                    else:
                        tc_num = TILE_CONFIG_ID_TO_NUM[EXPECTED_TILESETS[ch_key][3]]
                        terr = load_tile_config(tc_num)[grid[dy][dx]]
                        if terr in IMPASSABLE_FOOT_TERRAINS:
                            errors.append(f"{ch_key}: destPos=({dx}, {dy}) sits on impassable terrain {terr}")
                    ev_text = (GRADO / "src" / f"{ch_key.lower()}_events.c").read_text(encoding="utf-8")
                    seize_hits = [
                        (int(sm.group(1)), int(sm.group(2)))
                        for sm in re.finditer(r"\bSeize\s*\(\s*(\d+)\s*,\s*(\d+)\s*\)", ev_text)
                    ] + [
                        (int(sm.group(1)), int(sm.group(2)))
                        for sm in re.finditer(r"\bSeize_\s*\([^,]+,[^,]+,\s*(\d+)\s*,\s*(\d+)\s*\)", ev_text)
                    ]
                    area_hits = [
                        (int(am.group(1)), int(am.group(2)), int(am.group(3)), int(am.group(4)))
                        for am in re.finditer(
                            r"\bAREA\s*\([^,]+,[^,]+,\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*\)",
                            ev_text,
                        )
                    ]
                    matches_seize = (dx, dy) in seize_hits
                    matches_area = any(x1 <= dx <= x2 and y1 <= dy <= y2 for x1, y1, x2, y2 in area_hits)
                    if not (matches_seize or matches_area):
                        errors.append(f"{ch_key}: destPos=({dx}, {dy}) matches neither Seize nor AREA event")
            missing = set(EXPECTED_TILESETS) - seen
            if missing:
                errors.append(f"missing ROMChapterData entries: {sorted(missing)}")
            return errors

        chdata_text = CHAPTERDATA_C.read_text(encoding="utf-8")
        self.assertEqual(_audit_destpos_text(chdata_text), [])

        # Verify wiki data_loader faithfully parses all 22 chapters' destPos with C zero-init default.
        import importlib.util
        import tempfile
        mod_name = "grado_wiki_data_loader_destpos_test"
        dl_spec = importlib.util.spec_from_file_location(mod_name, GRADO / "wiki/data_loader.py")
        assert dl_spec is not None and dl_spec.loader is not None
        dl_mod = importlib.util.module_from_spec(dl_spec)
        sys.modules[mod_name] = dl_mod
        try:
            dl_spec.loader.exec_module(dl_mod)
            parsed = dl_mod._parse_chapterdata(ROOT)
            self.assertEqual(len(parsed), 22)
            for ch_key in expected_non_dest:
                self.assertEqual((parsed[ch_key]["destPosX"], parsed[ch_key]["destPosY"]), (0xFF, 0), ch_key)
            for ch_key, exp_xy in expected_dest.items():
                self.assertEqual((parsed[ch_key]["destPosX"], parsed[ch_key]["destPosY"]), exp_xy, ch_key)

            # Negative control on wiki data_loader: omitted .destPosX parses as 0 (C zero-init), not 0xFF.
            with tempfile.TemporaryDirectory() as td:
                fake_root = Path(td)
                fake_cd = fake_root / "examples/restoration-of-grado/providers/chapterdata.c"
                fake_cd.parent.mkdir(parents=True, exist_ok=True)
                fake_cd.write_text(
                    'static const struct ROMChapterData sGradoCh05xChapterData = {\n'
                    '    .internalName = "GRADO_CH05X",\n'
                    '    .goalWindowDataType = GOAL_TYPE_DEFEAT_ALL,\n'
                    '};\n',
                    encoding="utf-8",
                )
                neg_parsed = dl_mod._parse_chapterdata(fake_root)
                self.assertEqual((neg_parsed["CH05X"]["destPosX"], neg_parsed["CH05X"]["destPosY"]), (0, 0))
        finally:
            sys.modules.pop(mod_name, None)

        # Negative controls:
        # 1. Omitting .destPosX on CH05X (exact pre-fix bug) must fail closed as (0x0, 0).
        broken_ch05x = chdata_text.replace(
            ".goalWindowDataType = GOAL_TYPE_DEFEAT_ALL, .destPosX = 0xFF, .destPosY = 0,",
            ".goalWindowDataType = GOAL_TYPE_DEFEAT_ALL,",
            1,
        )
        self.assertNotEqual(broken_ch05x, chdata_text)
        errs_ch05x = _audit_destpos_text(broken_ch05x)
        self.assertTrue(any("CH05X" in e and "(0x0, 0)" in e for e in errs_ch05x), errs_ch05x)

        # 2. Moving CH15's destPos off the (21, 7) temple/Seize tile to (0, 0) must fail closed.
        broken_ch15 = chdata_text.replace(
            ".goalWindowDataType = GOAL_TYPE_DEFENSE, .goalWindowEndTurnNumber = 9, .destPosX = 21, .destPosY = 7,",
            ".goalWindowDataType = GOAL_TYPE_DEFENSE, .goalWindowEndTurnNumber = 9,",
            1,
        )
        self.assertNotEqual(broken_ch15, chdata_text)
        errs_ch15 = _audit_destpos_text(broken_ch15)
        self.assertTrue(any("CH15" in e and "(0, 0)" in e for e in errs_ch15), errs_ch15)


    def test_tc_grado_char_class_species_001_monster_and_human_consistency(self) -> None:
        """TC-GRADO-CHAR-CLASS-SPECIES-001 (#683): verify monster characters strictly use
        monster classes & monster minimugs, human characters strictly use human classes &
        non-monster minimugs, and weapon species match across all 22 Grado chapters."""
        itemuse_text = (ROOT / "src/data_itemuse.c").read_text(encoding="utf-8")
        mm = re.search(
            r"CONST_DATA\s+u8\s+ItemEffectiveness_Monsters\s*\[\s*\]\s*=\s*\{([^}]+)\}",
            itemuse_text,
            re.DOTALL,
        )
        self.assertIsNotNone(mm, "ItemEffectiveness_Monsters not found in src/data_itemuse.c")
        assert mm is not None
        monster_classes = {
            tok for tok in re.findall(r"\bCLASS_[A-Z0-9_]+\b", mm.group(1)) if tok != "CLASS_NONE"
        } | {"CLASS_GORGONEGG2"}
        self.assertTrue({"CLASS_CYCLOPS_2", "CLASS_ELDER_BAEL_2", "CLASS_MANAKETE_2"} <= monster_classes)
        monster_mini_portraits = {1, 4, 7}  # 1=dragon head, 4=red monster eye, 7=blue phantom eye
        red_human_soldier_slots = {0x89, 0x8A, 0x8E, 0x94, 0x95, 0x9F, 0xA2, 0xA6, 0xAA}
        # Named CH-17 fallen-general phantoms intentionally pair human general classes/class-cards with miniPortrait=4.
        named_phantom_human_bosses = {
            "GRADO_CHAR_PHANTOM_VALTER",
            "GRADO_CHAR_PHANTOM_SELENA",
            "GRADO_CHAR_PHANTOM_CAELLACH",
            "GRADO_CHAR_PHANTOM_RIEV",
            "GRADO_CHAR_PHANTOM_GLEN",
        }

        char_ids = resolve_char_ids()
        chars_doc = json.loads(CHARACTERS_JSON.read_text(encoding="utf-8"))
        char_by_num: dict[int, dict] = {}
        for row in chars_doc["characters"]:
            if "characterId" in row:
                char_by_num[int(row["characterId"])] = row
            elif row.get("character") in char_ids:
                char_by_num[char_ids[row["character"]]] = row

        items_doc = json.loads((ROOT / "src/data/items.json").read_text(encoding="utf-8"))
        item_by_id = {it["item"]: it for it in items_doc["items"]}

        roster_text = (GRADO / "include/grado_roster.h").read_text(encoding="utf-8")
        grado_to_num: dict[str, int] = {}
        for rm in re.finditer(r"\b(GRADO_CHAR_\w+)\s*=\s*(CHARACTER_\w+|0x[0-9A-Fa-f]+|\d+)", roster_text):
            val = rm.group(2)
            grado_to_num[rm.group(1)] = char_ids[val] if val.startswith("CHARACTER_") else int(val, 0)

        def _audit_species(
            chapter_units: dict[str, list[tuple[str, list[dict]]]],
            chars_map: dict[int, dict],
        ) -> list[str]:
            errors: list[str] = []
            for ch_key, arrays in sorted(chapter_units.items()):
                for arr_name, units in arrays:
                    for idx, u in enumerate(units):
                        ch_sym = u["char"]
                        cl_sym = u["class"]
                        num = grado_to_num.get(ch_sym)
                        if num is None or num not in chars_map:
                            errors.append(f"{ch_key}:{arr_name}[{idx}]: unresolved char {ch_sym}")
                            continue
                        crow = chars_map[num]
                        dcls = crow.get("defaultClass", "")
                        ntid = int(crow.get("nameTextId", 0))
                        dtid = int(crow.get("descTextId", 0))
                        mp = int(crow.get("miniPortrait", 0))
                        port = int(crow.get("portrait", 0))
                        is_monster_char = (ntid == 0x0255 or dtid == 0x02B1)
                        is_monster_def = dcls in monster_classes
                        is_monster_spawn = cl_sym in monster_classes
                        if is_monster_char != is_monster_def:
                            errors.append(
                                f"{ch_key}:{arr_name}[{idx}] {ch_sym}(0x{num:02X}): "
                                f"defaultClass {dcls} disagrees with monster identity ({is_monster_char})"
                            )
                        if is_monster_char and not is_monster_spawn:
                            errors.append(
                                f"{ch_key}:{arr_name}[{idx}] {ch_sym}(0x{num:02X}): "
                                f"monster character spawned with human class {cl_sym}"
                            )
                        if (not is_monster_char) and is_monster_spawn:
                            errors.append(
                                f"{ch_key}:{arr_name}[{idx}] {ch_sym}(0x{num:02X}): "
                                f"human character spawned with monster class {cl_sym}"
                            )
                        if is_monster_char and mp != 4:
                            errors.append(
                                f"{ch_key}:{arr_name}[{idx}] {ch_sym}(0x{num:02X}): "
                                f"monster character has miniPortrait={mp} != 4 (monster eye)"
                            )
                        if (
                            (not is_monster_char)
                            and ch_sym not in named_phantom_human_bosses
                            and mp in monster_mini_portraits
                        ):
                            errors.append(
                                f"{ch_key}:{arr_name}[{idx}] {ch_sym}(0x{num:02X}): "
                                f"human character uses monster miniPortrait={mp}"
                            )
                        if num in red_human_soldier_slots and mp != 3:
                            errors.append(
                                f"{ch_key}:{arr_name}[{idx}] {ch_sym}(0x{num:02X}): "
                                f"red human soldier slot has miniPortrait={mp} != 3 (red soldier helmet)"
                            )
                        for it_sym in u.get("items", []):
                            it = item_by_id.get(it_sym)
                            if it:
                                is_monster_item = (
                                    it.get("weaponType") == "ITYPE_MONSTER"
                                    or it_sym.startswith("ITEM_MONSTER_")
                                    or "IA_LOCK_3" in (it.get("attributes") or [])
                                )
                                if is_monster_item and not is_monster_spawn:
                                    errors.append(
                                        f"{ch_key}:{arr_name}[{idx}] {ch_sym}: human class {cl_sym} equips monster weapon {it_sym}"
                                    )
            return errors

        chapter_units: dict[str, list[tuple[str, list[dict]]]] = {}
        for ch_key in sorted(EXPECTED_TILESETS):
            ev_text = (GRADO / "src" / f"{ch_key.lower()}_events.c").read_text(encoding="utf-8")
            chapter_units[ch_key] = parse_unit_arrays(ev_text)

        self.assertEqual(_audit_species(chapter_units, char_by_num), [])

        # Confirm build_grado_characters.py matches committed characters.json byte-for-byte.
        import importlib.util
        bgc_name = "grado_build_chars_species_test"
        bgc_spec = importlib.util.spec_from_file_location(bgc_name, GRADO / "data/build_grado_characters.py")
        assert bgc_spec is not None and bgc_spec.loader is not None
        bgc_mod = importlib.util.module_from_spec(bgc_spec)
        sys.modules[bgc_name] = bgc_mod
        try:
            bgc_spec.loader.exec_module(bgc_mod)
            self.assertEqual(bgc_mod.build_characters_document(ROOT), chars_doc)
        finally:
            sys.modules.pop(bgc_name, None)

        # Negative controls reproducing every fixed defect class:
        # 1. CH-05X GRADO_CHAR_CH05X_PHANTOM spawned as CLASS_SHAMAN (exact #20864508 bug).
        mut_ch05x = {
            "CH05X": [
                (
                    nm,
                    [
                        ({**u, "class": "CLASS_SHAMAN"} if (nm == "sGradoCh05xEnemies" and i == 0) else u)
                        for i, u in enumerate(us)
                    ],
                )
                for nm, us in chapter_units["CH05X"]
            ]
        }
        e_ch05x = _audit_species(mut_ch05x, char_by_num)
        self.assertTrue(any("GRADO_CHAR_CH05X_PHANTOM" in e and "CLASS_SHAMAN" in e for e in e_ch05x), e_ch05x)

        # 2. CH-FINAL GRADO_CHAR_CHFINAL_ECHO_FOE spawned as CLASS_PALADIN.
        mut_chfin = {
            "CHFINAL": [
                (
                    nm,
                    [
                        ({**u, "class": "CLASS_PALADIN"} if (nm == "sGradoChFinalMartyrWave" and i == 0) else u)
                        for i, u in enumerate(us)
                    ],
                )
                for nm, us in chapter_units["CHFINAL"]
            ]
        }
        e_chfin = _audit_species(mut_chfin, char_by_num)
        self.assertTrue(any("GRADO_CHAR_CHFINAL_ECHO_FOE" in e and "CLASS_PALADIN" in e for e in e_chfin), e_chfin)

        # 3. Human character spawned as monster classes (including alternate Cyclops/Bael/Manakete).
        for bad_monster_cls in ("CLASS_REVENANT", "CLASS_CYCLOPS_2", "CLASS_ELDER_BAEL_2", "CLASS_MANAKETE_2"):
            mut_human = {
                "CH01": [
                    (
                        nm,
                        [
                            ({**u, "class": bad_monster_cls} if (nm == "sGradoCh01EnemiesNormal" and i == 0) else u)
                            for i, u in enumerate(us)
                        ],
                    )
                    for nm, us in chapter_units["CH01"]
                ]
            }
            e_human = _audit_species(mut_human, char_by_num)
            self.assertTrue(
                any(f"human character spawned with monster class {bad_monster_cls}" in e for e in e_human),
                e_human,
            )

        # 4. Human soldier with monster miniPortrait=4, wrong-faction non-monster miniPortrait=2,
        # and non-dragon monster with dragon miniPortrait=1 (even when portraitId != 0) must all fail closed.
        mut_chars = {k: dict(v) for k, v in char_by_num.items()}
        mut_chars[0xAA]["miniPortrait"] = 4
        mut_chars[0x92]["miniPortrait"] = 1
        mut_chars[0x92]["portrait"] = 164
        e_mp = _audit_species({"CH05X": chapter_units["CH05X"], "CH18": chapter_units["CH18"]}, mut_chars)
        self.assertTrue(any("0xAA" in e and "monster miniPortrait=4" in e for e in e_mp), e_mp)
        self.assertTrue(any("0x92" in e and "miniPortrait=1 != 4" in e for e in e_mp), e_mp)

        mut_wrong_faction = {k: dict(v) for k, v in char_by_num.items()}
        mut_wrong_faction[0xAA]["miniPortrait"] = 2  # allied/green soldier helmet on red enemy slot
        e_wf = _audit_species({"CH18": chapter_units["CH18"]}, mut_wrong_faction)
        self.assertTrue(any("0xAA" in e and "miniPortrait=2 != 3" in e for e in e_wf), e_wf)

        # 5. Human unit equipping monster magic (ITYPE_DARK: Evil Eye / Crimson Eye / Shadowshot)
        # or physical monster claws (ITYPE_MONSTER) must fail closed.
        for bad_item in ("ITEM_MONSTER_EVILEYE", "ITEM_MONSTER_CRIMSNEYE", "ITEM_MONSTER_SHADOWSHT", "ITEM_MONSTER_ROTTENCLW"):
            mut_item = {
                "CH10": [
                    (
                        nm,
                        [
                            ({**u, "items": [bad_item]} if (nm == "sGradoCh10Enemies" and i == 1) else u)
                            for i, u in enumerate(us)
                        ],
                    )
                    for nm, us in chapter_units["CH10"]
                ]
            }
            e_item = _audit_species(mut_item, char_by_num)
            self.assertTrue(any(f"equips monster weapon {bad_item}" in e for e in e_item), e_item)

    def test_tc_grado_shop_type_001_all_chapter_shops_consistent(self) -> None:
        """TC-GRADO-SHOP-TYPE-001 (#694): Verify every Grado chapter shop's map tile,
        location-event macro (Armory/Vendor/SecretShop), and item weaponTypes agree."""
        armory_types = frozenset({"ITYPE_SWORD", "ITYPE_LANCE", "ITYPE_AXE", "ITYPE_BOW"})
        vendor_types = frozenset({"ITYPE_STAFF", "ITYPE_ANIMA", "ITYPE_LIGHT", "ITYPE_DARK", "ITYPE_ITEM"})
        secret_types = armory_types | vendor_types

        items_doc = json.loads((ROOT / "src/data/items.json").read_text(encoding="utf-8"))
        item_wtype = {row["item"]: row.get("weaponType", "") for row in items_doc["items"] if "item" in row}
        tile_configs = {tc_num: load_tile_config(tc_num) for tc_num in sorted(set(TILE_CONFIG_ID_TO_NUM.values()))}

        def _parse_chapter_shops(ev_text: str) -> tuple[dict[str, list[str]], list[tuple[str, str, int, int]]]:
            cleaned = re.sub(r"/\*.*?\*/", "", ev_text, flags=re.S)
            cleaned = re.sub(r"//[^\n]*", "", cleaned)
            lists: dict[str, list[str]] = {}
            for sm in re.finditer(
                r"(?:static\s+)?(?:CONST_DATA\s+|const\s+)+u16\s+(?:CONST_DATA\s+)?(\w*(?:Armory|Vendor|Secret|Shop)\w*)\[\]\s*=\s*\{([^}]+)\};",
                cleaned,
                re.S,
            ):
                lists[sm.group(1)] = [
                    tok for tok in re.findall(r"\bITEM_[A-Z0-9_]+\b", sm.group(2)) if tok != "ITEM_NONE"
                ]
            events: list[tuple[str, str, int, int]] = []
            for kind in ("Armory", "Vendor", "SecretShop"):
                for em in re.finditer(rf"\b{kind}\s*\(\s*(\w+)\s*,\s*(\d+)\s*,\s*(\d+)\s*\)", cleaned):
                    events.append((kind, em.group(1), int(em.group(2)), int(em.group(3))))
            return lists, events

        def _audit_shops(
            grids_by_ch: dict[str, list[list[int]]],
            shops_by_ch: dict[str, tuple[dict[str, list[str]], list[tuple[str, str, int, int]]]],
        ) -> list[str]:
            errors: list[str] = []
            for ch_key, grid in sorted(grids_by_ch.items()):
                tc_num = TILE_CONFIG_ID_TO_NUM[EXPECTED_TILESETS[ch_key][3]]
                tcs = tile_configs[tc_num]
                lists, events = shops_by_ch[ch_key]

                map_tiles: dict[tuple[int, int], str] = {}
                for y, row in enumerate(grid):
                    for x, mt in enumerate(row):
                        ter = tcs[mt]
                        if ter in ("TERRAIN_ARMORY", "TERRAIN_VENDOR"):
                            map_tiles[(x, y)] = ter

                seen_all_coords: set[tuple[int, int]] = set()
                paired_shop_coords: set[tuple[int, int]] = set()
                referenced_syms: set[str] = set()
                h, w = len(grid), len(grid[0])
                for kind, sym, sx, sy in events:
                    coord = (sx, sy)
                    referenced_syms.add(sym)
                    if coord in seen_all_coords:
                        errors.append(f"{ch_key} ({sx},{sy}): duplicate shop event {kind}({sym}) on same tile")
                    else:
                        seen_all_coords.add(coord)
                    if not (0 <= sx < w and 0 <= sy < h):
                        errors.append(f"{ch_key} ({sx},{sy}): {kind}({sym}) out of map bounds {w}x{h}")
                        continue
                    actual_ter = tcs[grid[sy][sx]]
                    if kind == "Armory":
                        paired_shop_coords.add(coord)
                        if actual_ter != "TERRAIN_ARMORY":
                            errors.append(f"{ch_key} ({sx},{sy}): Armory({sym}) sits on {actual_ter}, expected TERRAIN_ARMORY")
                    elif kind == "Vendor":
                        paired_shop_coords.add(coord)
                        if actual_ter != "TERRAIN_VENDOR":
                            errors.append(f"{ch_key} ({sx},{sy}): Vendor({sym}) sits on {actual_ter}, expected TERRAIN_VENDOR")
                    elif kind == "SecretShop" and actual_ter in ("TERRAIN_ARMORY", "TERRAIN_VENDOR"):
                        errors.append(
                            f"{ch_key} ({sx},{sy}): SecretShop({sym}) sits on ordinary shop terrain {actual_ter}"
                        )
                    if sym not in lists or not lists[sym]:
                        errors.append(f"{ch_key} ({sx},{sy}): {kind}({sym}) references missing or empty shop list")
                        continue
                    if len(lists[sym]) > 20:
                        errors.append(f"{ch_key} ({sx},{sy}): {kind}({sym}) has {len(lists[sym])} items > SHOP_ITEMS_MAX_AMT (20)")
                    allowed = armory_types if kind == "Armory" else vendor_types if kind == "Vendor" else secret_types
                    for it in lists[sym]:
                        wt = item_wtype.get(it, "")
                        if wt not in allowed:
                            errors.append(f"{ch_key} ({sx},{sy}): {kind}({sym}) sells {it} ({wt}), disallowed for {kind}")

                for coord, ter in sorted(map_tiles.items()):
                    if coord not in paired_shop_coords:
                        errors.append(f"{ch_key} {coord}: map tile {ter} has no matching shop event")
                for sym in sorted(lists):
                    if sym not in referenced_syms:
                        errors.append(f"{ch_key}: orphaned shop item list {sym} has no shop event")
            return errors

        grids = {ch_key: load_map_metatiles(ch_key) for ch_key in sorted(EXPECTED_TILESETS)}
        shops = {
            ch_key: _parse_chapter_shops((GRADO / "src" / f"{ch_key.lower()}_events.c").read_text(encoding="utf-8"))
            for ch_key in sorted(EXPECTED_TILESETS)
        }
        self.assertEqual(_audit_shops(grids, shops), [])

        # Explicit positive invariants on the fixed chapters (#694):
        total_events = sum(len(ev) for _ls, ev in shops.values())
        self.assertEqual(total_events, 8)
        self.assertEqual(grids["CH08"][13][5], 872)  # TC6 TERRAIN_ARMORY
        self.assertEqual(shops["CH08"][1], [("Armory", "sGradoCh08ArmoryItems", 5, 13)])
        self.assertEqual(grids["CH16"][3][22], 900)  # TC1 TERRAIN_ARMORY
        self.assertEqual(grids["CH16"][3][23], 836)  # TC1 TERRAIN_VENDOR
        self.assertEqual(
            shops["CH16"][1],
            [
                ("Armory", "sGradoCh16ArmoryItems", 22, 3),
                ("Vendor", "sGradoCh16VendorItems", 23, 3),
            ],
        )

        # Negative controls reproducing every fixed defect class:
        # 1. Pre-fix CH-08 Vendor tile (871) under Armory event.
        bad_g8 = {k: [r[:] for r in v] for k, v in grids.items()}
        bad_g8["CH08"][13][5] = 871
        e1 = _audit_shops({"CH08": bad_g8["CH08"]}, {"CH08": shops["CH08"]})
        self.assertTrue(any("CH08 (5,13)" in e and "TERRAIN_VENDOR" in e for e in e1), e1)

        # 2. Pre-fix CH-08 Vendor event selling a physical weapon (ITEM_SWORD_STEEL).
        bad_s8 = (
            {"sGradoCh08VendorItems": ["ITEM_SWORD_STEEL", "ITEM_VULNERARY"]},
            [("Vendor", "sGradoCh08VendorItems", 5, 13)],
        )
        e2 = _audit_shops({"CH08": bad_g8["CH08"]}, {"CH08": bad_s8})
        self.assertTrue(any("Vendor(sGradoCh08VendorItems) sells ITEM_SWORD_STEEL" in e for e in e2), e2)

        # 3. Pre-fix Armory selling non-weapon ITYPE_ITEM entries (Vulnerary, Chest Key, Master Seal).
        for ch_key, sx, sy, bad_item in (
            ("CH02", 1, 10, "ITEM_VULNERARY"),
            ("CH14", 5, 15, "ITEM_CHESTKEY"),
            ("CH16", 22, 3, "ITEM_MASTERSEAL"),
        ):
            bad_arm = (
                {"sBadArmory": ["ITEM_SWORD_STEEL", bad_item]},
                [("Armory", "sBadArmory", sx, sy)],
            )
            e3 = _audit_shops({ch_key: grids[ch_key]}, {ch_key: bad_arm})
            self.assertTrue(any(f"sells {bad_item} (ITYPE_ITEM), disallowed for Armory" in e for e in e3), e3)

        # 4. Unpaired shop tile on a chapter map with no shop event.
        bad_g1 = [r[:] for r in grids["CH01"]]
        bad_g1[5][5] = 836  # TC1 TERRAIN_VENDOR
        e4 = _audit_shops({"CH01": bad_g1}, {"CH01": shops["CH01"]})
        self.assertTrue(any("CH01 (5, 5): map tile TERRAIN_VENDOR has no matching shop event" in e for e in e4), e4)

        # 5. SecretShop event placed on ordinary TERRAIN_VENDOR or TERRAIN_ARMORY tile must fail closed.
        bad_secret_v = (
            shops["CH06"][0],
            [("SecretShop", "sGradoCh06VendorItems", 2, 2)],
        )
        e5v = _audit_shops({"CH06": grids["CH06"]}, {"CH06": bad_secret_v})
        self.assertTrue(
            any("CH06 (2,2): SecretShop(sGradoCh06VendorItems) sits on ordinary shop terrain TERRAIN_VENDOR" in e for e in e5v),
            e5v,
        )
        self.assertTrue(
            any("CH06 (2, 2): map tile TERRAIN_VENDOR has no matching shop event" in e for e in e5v),
            e5v,
        )
        bad_secret_a = (
            shops["CH08"][0],
            [("SecretShop", "sGradoCh08ArmoryItems", 5, 13)],
        )
        e5a = _audit_shops({"CH08": grids["CH08"]}, {"CH08": bad_secret_a})
        self.assertTrue(
            any("CH08 (5,13): SecretShop(sGradoCh08ArmoryItems) sits on ordinary shop terrain TERRAIN_ARMORY" in e for e in e5a),
            e5a,
        )

        # 6. Duplicate shop event coordinates on the same tile (e.g. two CH-06 Vendors at (2,2)) must fail closed.
        bad_dup_v = (
            shops["CH06"][0],
            [
                ("Vendor", "sGradoCh06VendorItems", 2, 2),
                ("Vendor", "sGradoCh06VendorItems", 2, 2),
            ],
        )
        e6 = _audit_shops({"CH06": grids["CH06"]}, {"CH06": bad_dup_v})
        self.assertTrue(
            any("CH06 (2,2): duplicate shop event Vendor(sGradoCh06VendorItems) on same tile" in e for e in e6),
            e6,
        )

        # 7. Orphaned shop list with no event must fail closed.
        bad_orphan = (
            {**shops["CH06"][0], "sUnusedVendorItems": ["ITEM_VULNERARY"]},
            shops["CH06"][1],
        )
        e7 = _audit_shops({"CH06": grids["CH06"]}, {"CH06": bad_orphan})
        self.assertTrue(
            any("CH06: orphaned shop item list sUnusedVendorItems has no shop event" in e for e in e7),
            e7,
        )

    def test_tc_grado_map_expansion_001_mid_to_late_maps_expanded_and_early_vanilla_preserved(self) -> None:
        """TC-GRADO-MAP-EXPANSION-001 (#707): verify all 15 mid-to-late Grado maps (CH06..CHFINAL)
        are expanded to 22x16..26x20 (>=352 tiles, CHFINAL 26x20=520) with synced .json/.mar
        dimensions and 0 map_lint errors/warnings, early chapters CH00..CH05X stay compact, and
        default vanilla FE8 maps remain untouched."""
        early_chapters = ("CH00", "CH01", "CH02", "CH03", "CH04", "CH05", "CH05X")
        expanded_chapters = (
            "CH06", "CH07", "CH08", "CH09", "CH10", "CH11", "CH12",
            "CH13", "CH14", "CH15", "CH16", "CH17", "CH18", "CH18X", "CHFINAL",
        )
        self.assertEqual(set(early_chapters) | set(expanded_chapters), set(EXPECTED_TILESETS))
        self.assertEqual(set(early_chapters) & set(expanded_chapters), set())

        def _audit_expansion_dims(dims: dict[str, tuple[int, int]]) -> list[str]:
            errs: list[str] = []
            for ch in early_chapters:
                w, h = dims[ch]
                if w * h > 234:
                    errs.append(f"{ch}: early chapter unexpectedly expanded to {w}x{h} ({w * h} tiles)")
            for ch in expanded_chapters:
                w, h = dims[ch]
                if w < 22 or h < 16 or w * h < 352:
                    errs.append(f"{ch}: mid/late chapter too cramped at {w}x{h} ({w * h} tiles < 352)")
            fw, fh = dims["CHFINAL"]
            if (fw, fh) != (26, 20):
                errs.append(f"CHFINAL: expected 26x20 finale scale, got {fw}x{fh}")
            return errs

        live_dims: dict[str, tuple[int, int]] = {}
        for ch_key in EXPECTED_TILESETS:
            grid = load_map_metatiles(ch_key)
            h, w = len(grid), len(grid[0])
            live_dims[ch_key] = (w, h)
            if ch_key != "CH02":
                meta = json.loads((MAP_LAYOUT_DIR / f"{ch_key}.json").read_text(encoding="utf-8"))
                self.assertEqual((int(meta["width"]), int(meta["height"])), (w, h), ch_key)
                self.assertEqual((MAP_LAYOUT_DIR / f"{ch_key}.mar").stat().st_size, 2 * w * h, ch_key)
        self.assertEqual(_audit_expansion_dims(live_dims), [])

        # Negative control 1: pre-#707 cramped mid/late dimensions fail closed.
        cramped_dims = dict(live_dims)
        cramped_dims["CH09"] = (16, 12)
        cramped_dims["CHFINAL"] = (20, 15)
        cramped_errs = _audit_expansion_dims(cramped_dims)
        self.assertTrue(any("CH09" in e and "16x12" in e for e in cramped_errs), cramped_errs)
        self.assertTrue(any("CHFINAL" in e and "20x15" in e for e in cramped_errs), cramped_errs)

        # Negative control 2: vanilla FE8 stock maps remain untouched.
        vanilla_prologue = json.loads((ROOT / "graphics/map/layout/PrologueMap.json").read_text(encoding="utf-8"))
        self.assertEqual((int(vanilla_prologue["width"]), int(vanilla_prologue["height"])), (15, 10))
        self.assertEqual((ROOT / "graphics/map/layout/PrologueMap.mar").stat().st_size, 2 * 15 * 10)

        # Run scripts/assets/map_lint.py --grado-all --check --fail-on-warning on all 21 Grado .mar maps.
        lint_cmd = [sys.executable, "-m", "scripts.assets.map_lint", "--grado-all", "--check", "--fail-on-warning"]
        cp = subprocess.run(lint_cmd, cwd=ROOT, capture_output=True, text=True, check=False, timeout=120)
        self.assertEqual(cp.returncode, 0, f"map_lint failed:\n{cp.stdout}\n{cp.stderr}")

    def test_tc_grado_enemy_pacing_001_scaled_enemy_density_variety_and_exp_pacing(self) -> None:
        """TC-GRADO-ENEMY-PACING-001 (#705): verify all 22 Restoration of Grado chapters scale
        enemy density, class variety, and Easy/Normal/Hard reinforcement/HardExtra counts to
        GBA Fire Emblem pacing bands (CH05..CH05X >=10 init, CH06..CH12 >=12 init,
        CH13..CHFINAL >=13 init, every chapter <=30 red cap), with pre-scaling sparsity
        negative controls."""
        sys.path.insert(0, str(GRADO / "wiki"))
        try:
            import data_loader as dl
        finally:
            if str(GRADO / "wiki") in sys.path:
                sys.path.remove(str(GRADO / "wiki"))

        gd = dl.load_game_data(ROOT)
        self.assertEqual(len(gd.chapters), 22)

        early_opening = ("CH00", "CH01", "CH02", "CH03", "CH04")
        early_scaled = ("CH05", "CH05X")
        mid_scaled = ("CH06", "CH07", "CH08", "CH09", "CH10", "CH11", "CH12")
        late_scaled = ("CH13", "CH14", "CH15", "CH16", "CH17", "CH18", "CH18X", "CHFINAL")
        hard_extra_chapters = ("CH05X",) + mid_scaled + late_scaled

        # True per-difficulty repeat counts for repeating reinforcement waves.
        wave_repeats: dict[str, tuple[int, int]] = {
            "sGradoCh02R2Normal": (2, 0),
            "sGradoCh02R2Hard": (0, 2),
            "sGradoCh04R1Normal": (3, 0),
            "sGradoCh04R1Hard": (0, 3),
            "sGradoCh05ReinforceWave": (1, 2),
            "sGradoCh12SummonWave": (2, 2),
            "sGradoCh13RuinSurge": (2, 2),
        }

        def _wave_counts_by_diff(ch_key: str, w) -> tuple[int, int]:
            """Return (normal_worst_case_units, hard_worst_case_units) for one wave."""
            name = w.array_name
            n = len(w.units)
            if name in wave_repeats:
                rn, rh = wave_repeats[name]
                return (n * rn, n * rh)
            if "HardExtra" in name or name.endswith("Hard") or "Hard" in name:
                return (0, n)
            if name.endswith("Easy") or name == "sGradoCh02R1Single":
                return (0, 0)
            if name.endswith("Normal"):
                return (n, 0)
            return (n, n)

        def _audit_enemy_pacing(summary: dict[str, dict[str, int]]) -> list[str]:
            errs: list[str] = []
            for ch_key in early_opening:
                s = summary[ch_key]
                if s["init_normal"] < 8 or s["total_normal"] < 12 or s["total_hard"] < 14:
                    errs.append(f"{ch_key}: opening chapter below FE8 baseline ({s})")
            for ch_key in early_scaled:
                s = summary[ch_key]
                if s["init_normal"] < 10 or s["distinct_classes"] < 4:
                    errs.append(f"{ch_key}: early scaled chapter too sparse/homogeneous ({s})")
            for ch_key in mid_scaled:
                s = summary[ch_key]
                if s["init_normal"] < 12 or s["distinct_classes"] < 4:
                    errs.append(f"{ch_key}: mid-game chapter too sparse/homogeneous ({s})")
            for ch_key in late_scaled:
                s = summary[ch_key]
                if s["init_normal"] < 13 or s["distinct_classes"] < 5:
                    errs.append(f"{ch_key}: late-game chapter too sparse/homogeneous ({s})")
            for ch_key in hard_extra_chapters:
                s = summary[ch_key]
                if s["hard_extra"] < 2 or s["hard_extra_wired"] != 1:
                    errs.append(f"{ch_key}: missing or unwired HardExtra opening wave ({s})")
            for ch_key, s in summary.items():
                if s["total_hard"] > 30:
                    errs.append(f"{ch_key}: exceeds 30-unit worst-case active red cap ({s['total_hard']})")
                if s["easy_malus"] < 2 or s["hard_bonus"] < 2:
                    errs.append(f"{ch_key}: missing Easy/Hard difficulty level scaling ({s})")
                if s["total_hard"] <= s["total_normal"]:
                    errs.append(f"{ch_key}: Hard total enemies not strictly above Normal ({s})")
            return errs

        live_summary: dict[str, dict[str, int]] = {}
        for ch in gd.chapters:
            init_n = len(ch.initial_enemies_normal)
            hard_extra_waves = [w for w in ch.reinforcement_waves if "HardExtra" in w.array_name]
            hard_extra = sum(len(w.units) for w in hard_extra_waves)
            reinf_n = 0
            reinf_h = 0
            for w in ch.reinforcement_waves:
                wn, wh = _wave_counts_by_diff(ch.key, w)
                reinf_n += wn
                reinf_h += wh
            src_text = (GRADO / "src" / ch.event_file).read_text(encoding="utf-8")
            wired = 1 if (
                hard_extra_waves
                and "Grado_IsHardMode()" in src_text
                and all(w.array_name in src_text for w in hard_extra_waves)
            ) else 0
            classes = {u.class_index for u in ch.initial_enemies_normal}
            live_summary[ch.key] = {
                "init_normal": init_n,
                "hard_extra": hard_extra,
                "hard_extra_wired": wired,
                "total_normal": init_n + reinf_n,
                "total_hard": init_n + reinf_h,
                "distinct_classes": len(classes),
                "easy_malus": ch.easy_malus,
                "hard_bonus": ch.hard_bonus,
            }

        self.assertEqual(_audit_enemy_pacing(live_summary), [])

        # Turn-1 Blue deploy-slot safety audit across all 22 chapters on Normal and Hard
        # using canonical src/data/{classes,movecost,items}.json (exact FE8 mov, per-class
        # terrain movement costs, weapon ranges including monster attacks, and #724 AI).
        import heapq

        movecost_doc = json.loads((ROOT / "src/data/movecost.json").read_text(encoding="utf-8"))
        mov_by_sym: dict[str, dict[str, int]] = {
            p["normal"]["symbol"]: p["normal"]["values"] for p in movecost_doc["profiles"]
        }
        classes_doc = json.loads((ROOT / "src/data/classes.json").read_text(encoding="utf-8"))
        class_by_id: dict[str, dict] = {c["class"]: c for c in classes_doc["classes"]}
        items_doc = json.loads((ROOT / "src/data/items.json").read_text(encoding="utf-8"))
        item_by_id: dict[str, dict] = {it["item"]: it for it in items_doc["items"] if "item" in it}

        def _wpn_range(items) -> tuple[int, int] | None:
            lo, hi = 99, 0
            for it in items:
                if not it or it == "ITEM_NONE":
                    continue
                row = item_by_id.get(it)
                if row is None:
                    raise AssertionError(f"Unknown item symbol in Turn-1 safety audit: {it}")
                attrs = row.get("attributes") or []
                if "IA_WEAPON" not in attrs:
                    continue
                rng = row.get("range") or {}
                r_min = int(rng.get("min", 0))
                r_max = int(rng.get("max", 0))
                if r_max > 0:
                    lo = min(lo, r_min)
                    hi = max(hi, r_max)
            return (lo, hi) if hi > 0 else None

        def _reach(terr: list[list[str]], cls_id: str, sx: int, sy: int, blocked=()) -> dict[tuple[int, int], int]:
            cl = class_by_id[cls_id]
            mov = int(cl["base"]["mov"])
            costs = mov_by_sym[cl["movCostTable"][0]]
            h, w = len(terr), len(terr[0])
            dist = {(sx, sy): 0}
            pq = [(0, sx, sy)]
            while pq:
                d, x, y = heapq.heappop(pq)
                if d > dist[(x, y)]:
                    continue
                for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                    nx, ny = x + dx, y + dy
                    if not (0 <= nx < w and 0 <= ny < h) or (nx, ny) in blocked:
                        continue
                    c = costs.get(terr[ny][nx], -1)
                    if c <= 0:
                        continue
                    nd = d + c
                    if nd <= mov and nd < dist.get((nx, ny), 999):
                        dist[(nx, ny)] = nd
                        heapq.heappush(pq, (nd, nx, ny))
            return dist

        def _audit_blue_turn1_safety(
            ch, reds, *, npcs=None, allowed_1hit_chars: frozenset[str] = frozenset()
        ) -> list[str]:
            terr = ch.terrain_grid
            h, w = len(terr), len(terr[0])
            red_coords = {(r.x, r.y) for r in reds}
            npc_coords = {(n.x, n.y) for n in (ch.npc_units if npcs is None else npcs)}
            hitters: dict[tuple[int, int], int] = {}
            for r in reds:
                rng = _wpn_range(r.items)
                if rng is None:
                    continue
                lo, hi = rng
                stationary = (r.ai[0] == "AI_A_03")
                origins = {(r.x, r.y): 0} if stationary else _reach(terr, r.class_index, r.x, r.y)
                covered: set[tuple[int, int]] = set()
                for ox, oy in origins:
                    if (ox, oy) != (r.x, r.y) and (ox, oy) in red_coords:
                        continue
                    for dy in range(-hi, hi + 1):
                        rem = hi - abs(dy)
                        for dx in range(-rem, rem + 1):
                            d = abs(dx) + abs(dy)
                            if lo <= d <= hi and 0 <= ox + dx < w and 0 <= oy + dy < h:
                                covered.add((ox + dx, oy + dy))
                for cell in covered:
                    hitters[cell] = hitters.get(cell, 0) + 1
            traps: list[str] = []
            for bu in ch.player_start_units:
                # Blue allies may traverse Green NPC tiles during Player Phase (AreUnitsAllied),
                # but Green NPCs move after Player Phase so Blue cannot legally stop on them.
                b_reach = _reach(terr, bu.class_index, bu.x, bu.y, blocked=red_coords)
                legal_stops = [
                    cell for cell in b_reach
                    if cell == (bu.x, bu.y) or cell not in npc_coords
                ]
                if not legal_stops:
                    traps.append(f"{ch.key}: {bu.char_index}@({bu.x},{bu.y}) no legal stopping tiles")
                    continue
                min_hit = min(hitters.get(cell, 0) for cell in legal_stops)
                slot_limit = 1 if bu.char_index in allowed_1hit_chars else 0
                if min_hit > slot_limit:
                    traps.append(f"{ch.key}: {bu.char_index}@({bu.x},{bu.y}) min_t1_hitters={min_hit} > {slot_limit}")
            return traps

        # Audit every reachable Turn-1 opening-state variant on Normal and Hard using
        # each chapter's opening waves (explicitly excluding waves that arrive after Turn 1).
        # Exact per-slot pre-existing 1-hitter baselines (all other slots in all 80 opening
        # states MUST have strict min_t1_hitters == 0):
        #   CH18X: GRADO_CHAR_KNOLL (Mogall@(19,3)) & GRADO_CHAR_NATASHA (Gargoyle@(19,13))
        #   CH16 + sGradoCh16RetainedDataExtra: GRADO_CHAR_AMELIA & GRADO_CHAR_NATASHA
        #          (pre-existing Shadowshot Gorgon@(22,10))
        import itertools

        t1_traps: list[str] = []
        opening_variants_checked = 0
        for ch in gd.chapters:
            opening_hard = [
                w for w in ch.reinforcement_waves
                if "Opening" in w.phase_labels.get("en", "") and "Hard" in w.array_name
            ]
            opening_cond = [
                w for w in ch.reinforcement_waves
                if "Opening" in w.phase_labels.get("en", "") and "Hard" not in w.array_name
            ]
            for diff_label, hard_waves in (("Normal", []), ("Hard", opening_hard)):
                for mask in itertools.product((False, True), repeat=len(opening_cond)):
                    active_cond = [w for w, on in zip(opening_cond, mask) if on]
                    opening_units = [u for w in (hard_waves + active_cond) for u in w.units]
                    reds = list(ch.initial_enemies_normal) + [
                        u for u in opening_units if u.allegiance == "FACTION_ID_RED"
                    ]
                    npcs = list(ch.npc_units) + [
                        u for u in opening_units if u.allegiance == "FACTION_ID_GREEN"
                    ]
                    has_retained_shadowshot = any(
                        w.array_name == "sGradoCh16RetainedDataExtra" for w in active_cond
                    )
                    if ch.key == "CH18X":
                        allowed_1hit = frozenset({"GRADO_CHAR_KNOLL", "GRADO_CHAR_NATASHA"})
                    elif ch.key == "CH16" and has_retained_shadowshot:
                        allowed_1hit = frozenset({"GRADO_CHAR_AMELIA", "GRADO_CHAR_NATASHA"})
                    else:
                        allowed_1hit = frozenset()
                    errs = _audit_blue_turn1_safety(
                        ch, reds, npcs=npcs, allowed_1hit_chars=allowed_1hit
                    )
                    if errs:
                        tag = f"{diff_label}:{'+'.join(w.array_name for w in active_cond) or 'base'}"
                        t1_traps.extend(f"[{tag}] {e}" for e in errs)
                    opening_variants_checked += 1
        # Verify all conditional opening variants (CH03×2, CH14×2, CH16×2, CHFINAL×16, others×1) × 2 diffs = 80
        self.assertGreaterEqual(opening_variants_checked, 80)
        self.assertEqual(t1_traps, [], f"Turn-1 Blue deploy-slot traps detected: {t1_traps}")

        # Negative control 1: pre-#705 sparse mid/late chapters (3-4 enemies) MUST fail closed.
        sparse_summary = {k: dict(v) for k, v in live_summary.items()}
        sparse_summary["CH05X"]["init_normal"] = 4
        sparse_summary["CH10"]["init_normal"] = 3
        sparse_summary["CH15"]["init_normal"] = 3
        sparse_summary["CHFINAL"]["init_normal"] = 3
        sparse_errs = _audit_enemy_pacing(sparse_summary)
        for bad_ch in ("CH05X", "CH10", "CH15", "CHFINAL"):
            self.assertTrue(
                any(bad_ch in e for e in sparse_errs),
                f"Expected pre-#705 sparsity negative control to fail for {bad_ch}, got {sparse_errs}",
            )

        # Negative control 2: dropping HardExtra on a scaled chapter MUST fail closed.
        no_hard_summary = {k: dict(v) for k, v in live_summary.items()}
        no_hard_summary["CH10"]["hard_extra"] = 0
        no_hard_summary["CH10"]["total_hard"] = no_hard_summary["CH10"]["total_normal"]
        no_hard_errs = _audit_enemy_pacing(no_hard_summary)
        self.assertTrue(
            any("CH10" in e and "HardExtra" in e for e in no_hard_errs),
            f"Expected missing HardExtra negative control to fail, got {no_hard_errs}",
        )

        # Negative control 3: exceeding the 30-unit worst-case active red cap MUST fail closed.
        over_cap_summary = {k: dict(v) for k, v in live_summary.items()}
        over_cap_summary["CH12"]["total_hard"] = 31
        over_cap_errs = _audit_enemy_pacing(over_cap_summary)
        self.assertTrue(
            any("CH12" in e and "30-unit" in e for e in over_cap_errs),
            f"Expected >30 active red cap negative control to fail, got {over_cap_errs}",
        )

        # Negative control 4: placing overlapping pinch foes around CH-16 Amelia MUST fail closed.
        import dataclasses

        ch16 = next(c for c in gd.chapters if c.key == "CH16")
        base_foe = ch16.initial_enemies_normal[0]
        trap_reds = list(ch16.initial_enemies_normal) + [
            dataclasses.replace(
                base_foe,
                class_index="CLASS_TARVOS",
                level=16,
                x=13,
                y=14,
                items=["ITEM_AXE_STEEL"],
                ai=("AI_A_00", "AI_B_03", "0", "0"),
                item_drop=False,
            ),
            dataclasses.replace(
                base_foe,
                class_index="CLASS_BONEWALKER_BOW",
                level=15,
                x=13,
                y=3,
                items=["ITEM_BOW_STEEL"],
                ai=("AI_A_00", "AI_B_03", "0", "0"),
                item_drop=False,
            ),
        ]
        ch16_trap_errs = _audit_blue_turn1_safety(ch16, trap_reds)
        self.assertTrue(
            any("GRADO_CHAR_AMELIA" in e for e in ch16_trap_errs),
            f"Expected CH-16 Turn-1 Blue trap negative control to fail for Amelia, got {ch16_trap_errs}",
        )

        # Negative control 5: overlapping CH-16 RetainedDataExtra Shadowshot Gorgon with an extra
        # pinch enemy (>= 2 Turn-1 hitters on Amelia) MUST fail closed.
        ch16_retained_units = [
            u for w in ch16.reinforcement_waves
            if w.array_name == "sGradoCh16RetainedDataExtra"
            for u in w.units
        ]
        self.assertEqual(len(ch16_retained_units), 1)
        ch16_retained_trap_errs = _audit_blue_turn1_safety(
            ch16,
            trap_reds + ch16_retained_units,
            allowed_1hit_chars=frozenset({"GRADO_CHAR_AMELIA", "GRADO_CHAR_NATASHA"}),
        )
        self.assertTrue(
            any("GRADO_CHAR_AMELIA" in e for e in ch16_retained_trap_errs),
            f"Expected CH-16 RetainedDataExtra overlap negative control to fail for Amelia, got {ch16_retained_trap_errs}",
        )

        # Negative control 6: threatening previously safe CH-18X Cormag@(5,12) on Hard
        # (even with only 1 hitter) MUST fail closed under strict per-slot baseline allowlists.
        ch18x = next(c for c in gd.chapters if c.key == "CH18X")
        ch18x_hard = [
            u for w in ch18x.reinforcement_waves
            if w.array_name == "sGradoCh18xHardExtra"
            for u in w.units
        ]
        bad_ch18x_reds = list(ch18x.initial_enemies_normal) + [
            dataclasses.replace(ch18x_hard[0], x=8, y=14),
            ch18x_hard[1],
        ]
        ch18x_cormag_errs = _audit_blue_turn1_safety(
            ch18x,
            bad_ch18x_reds,
            allowed_1hit_chars=frozenset({"GRADO_CHAR_KNOLL", "GRADO_CHAR_NATASHA"}),
        )
        self.assertTrue(
            any("GRADO_CHAR_CORMAG" in e for e in ch18x_cormag_errs),
            f"Expected CH-18X Cormag Hard regression negative control to fail closed, got {ch18x_cormag_errs}",
        )

        # Negative control 7: a Green NPC occupying the sole unthreatened escape tile MUST NOT
        # count as a legal Blue stopping destination (while still allowing allied traversal).
        import types

        synth_recruit = dataclasses.replace(
            ch16.player_start_units[0],
            char_index="GRADO_CHAR_AMELIA",
            class_index="CLASS_RECRUIT",
            x=1,
            y=0,
        )
        synth_soldier = dataclasses.replace(
            base_foe,
            class_index="CLASS_SOLDIER",
            x=3,
            y=0,
            items=["ITEM_LANCE_JAVELIN"],
            ai=("AI_A_03", "AI_B_03", "0", "0"),
        )
        synth_npc_blocking = dataclasses.replace(
            base_foe,
            allegiance="FACTION_ID_GREEN",
            class_index="CLASS_SOLDIER",
            x=0,
            y=0,
        )
        synth_ch = types.SimpleNamespace(
            key="SYNTH_OCC",
            terrain_grid=[["TERRAIN_PLAINS", "TERRAIN_PLAINS", "TERRAIN_PLAINS", "TERRAIN_PLAINS"]],
            player_start_units=[synth_recruit],
            npc_units=[],
        )
        # Positive control: (0,0) empty -> safe stopping tile exists.
        self.assertEqual(_audit_blue_turn1_safety(synth_ch, [synth_soldier], npcs=[]), [])
        # Negative control: (0,0) occupied by Green NPC -> no safe stopping tile, must fail closed.
        occ_errs = _audit_blue_turn1_safety(synth_ch, [synth_soldier], npcs=[synth_npc_blocking])
        self.assertTrue(
            any("GRADO_CHAR_AMELIA" in e for e in occ_errs),
            f"Expected Green-NPC-occupied escape negative control to fail closed, got {occ_errs}",
        )
        # Traversal control: Green NPC at (1,0) on 5-tile row still allows Blue at (2,0) to pass through to (0,0).
        synth_ch_pass = types.SimpleNamespace(
            key="SYNTH_TRAV",
            terrain_grid=[["TERRAIN_PLAINS"] * 5],
            player_start_units=[dataclasses.replace(synth_recruit, x=2, y=0)],
            npc_units=[dataclasses.replace(synth_npc_blocking, x=1, y=0)],
        )
        self.assertEqual(
            _audit_blue_turn1_safety(
                synth_ch_pass,
                [dataclasses.replace(synth_soldier, x=4, y=0)],
            ),
            [],
        )


if __name__ == "__main__":
    unittest.main()
