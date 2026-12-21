"""Regression tests for Restoration of Grado 22-chapter map, tileset, event, and enemy-name overhaul (TC-GRADO-MAPS-001, TC-GRADO-MAPS-002)."""

from collections import deque
import json
from pathlib import Path
import re
import struct
import subprocess
import sys
import unittest
import xml.etree.ElementTree as ET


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
}

# Expected authentic FE8 tileset tuples (obj1Id, obj2Id, paletteId, tileConfigId, objAnimId)
EXPECTED_TILESETS = {
    "CH00":    (60, 0,  61, 62,  0),
    "CH01":    ( 1, 0,   2,  3,  5),
    "CH02":    (60, 0,  61, 62,  0),
    "CH03":    ( 1, 0,  56,  3,  5),
    "CH04":    ( 1, 0,  76,  3,  5),
    "CH05":    (24, 0,  25, 26, 28),
    "CH05X":   (24, 0,  87, 26, 28),
    "CH06":    (14, 0,  15, 16, 18),
    "CH07":    (46, 0,  47, 48,  0),
    "CH08":    (66, 0,  67, 68,  5),
    "CH09":    (14, 0,  15, 16, 18),
    "CH10":    (24, 0,  72, 26, 28),
    "CH11":    ( 1, 0,  76,  3,  5),
    "CH12":    (24, 0,  87, 26, 28),
    "CH13":    ( 1, 0,  56,  3,  5),
    "CH14":    (14, 0,  15, 16, 18),
    "CH15":    (14, 0, 114, 16, 18),
    "CH16":    ( 1, 0,  91,  3,  5),
    "CH17":    (24, 0, 185, 26, 28),
    "CH18":    (24, 0,  72, 26, 28),
    "CH18X":   (24, 0,  25, 26, 28),
    "CHFINAL": (95, 0,  96, 97,  0),
}

CHAPTER_DIMS = {
    "CH00": (16, 12), "CH01": (17, 12), "CH02": (16, 12), "CH03": (17, 13),
    "CH04": (18, 13), "CH05": (17, 12), "CH05X": (15, 11), "CH06": (19, 12),
    "CH07": (17, 13), "CH08": (19, 14), "CH09": (16, 12), "CH10": (17, 12),
    "CH11": (20, 13), "CH12": (18, 13), "CH13": (18, 13), "CH14": (19, 13),
    "CH15": (18, 12), "CH16": (20, 14), "CH17": (20, 14), "CH18": (20, 14),
    "CH18X": (18, 13), "CHFINAL": (20, 15),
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
})


def load_tile_config(tc_num: int) -> list[str]:
    text = (ROOT / f"graphics/map/TileConfiguration{tc_num}.S").read_text(encoding="utf-8")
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


def parse_map_change_tiles() -> dict[str, list[tuple[int, int, str, list[int]]]]:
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

    changes_by_ch: dict[str, list[tuple[int, int, str, list[int]]]] = {}
    for m in re.finditer(
        r"static\s+const\s+struct\s+MapChange\s+sGradoCh([A-Za-z0-9]+)MapChanges\[\]\s*=\s*\{(.*?)\n\};",
        text,
        re.DOTALL,
    ):
        key = "CH" + m.group(1).upper()
        entries = []
        for em in re.finditer(
            r"\.id\s*=\s*(-?\d+).*?\.xOrigin\s*=\s*(\d+).*?\.yOrigin\s*=\s*(\d+).*?\.data\s*=\s*([A-Za-z0-9_]+)",
            m.group(2),
            re.DOTALL,
        ):
            cid = int(em.group(1))
            if cid < 0:
                continue
            arr_name = em.group(4)
            entries.append((int(em.group(2)), int(em.group(3)), arr_name, tile_arrays[arr_name]))
        changes_by_ch[key] = entries
    return changes_by_ch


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

    def test_all_22_chapters_use_authentic_setting_matched_tilesets(self) -> None:
        self.assertEqual(set(self.tilesets.keys()), set(EXPECTED_TILESETS.keys()))
        for ch_key, expected in EXPECTED_TILESETS.items():
            with self.subTest(chapter=ch_key):
                self.assertEqual(self.tilesets[ch_key], expected)
        # Verify indoor castle chapters switched off outdoor Plains (obj1Id=1, tileConfigId=3)
        for indoor_ch in ("CH05", "CH05X", "CH10", "CH12", "CH17", "CH18", "CH18X"):
            self.assertEqual(self.tilesets[indoor_ch][0], 24, f"{indoor_ch} must use Castle Interior obj1Id=24")
            self.assertEqual(self.tilesets[indoor_ch][3], 26, f"{indoor_ch} must use Castle Interior tileConfigId=26")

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

                for ox, oy, arr_name, vals in map_changes.get(ch_key, []):
                    non_zero = [v for v in vals if v != 0]
                    self.assertTrue(non_zero, f"{ch_key} MapChange {arr_name} at ({ox},{oy}) must replace at least one tile")
                    for raw_tile in non_zero:
                        self.assertEqual(raw_tile & 3, 0, f"{ch_key} {arr_name} raw tile 0x{raw_tile:04X} not 4-aligned")
                        mt = raw_tile >> 2
                        self.assertLess(mt, 1024)
                        self.assertNotEqual(
                            terrains[mt],
                            "TERRAIN_NONE",
                            f"{ch_key} MapChange {arr_name} at ({ox},{oy}) metatile {mt} is TERRAIN_NONE in TC{tc_num}",
                        )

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
        # CH-00: zero dead-end cracked walls
        tc5 = self.tile_configs[5]
        ch00 = load_map_metatiles("CH00")
        damaged_ch00 = [
            (x, y)
            for y, row in enumerate(ch00)
            for x, mt in enumerate(row)
            if tc5[mt] == "TERRAIN_WALL_DAMAGED"
        ]
        self.assertEqual(damaged_ch00, [], f"CH-00 must have zero dead-end cracked walls, found {damaged_ch00}")

        # CH-01: central House at (8,5) is TERRAIN_HOUSE
        tc1 = self.tile_configs[1]
        ch01 = load_map_metatiles("CH01")
        self.assertEqual(tc1[ch01[5][8]], "TERRAIN_HOUSE")

        # CH-02: (14,5) is a real full chest with clean floor beside it and registered MapChange at (14,5)
        ch02 = load_map_metatiles("CH02")
        self.assertEqual(tc5[ch02[5][14]], "TERRAIN_CHEST_FULL")
        self.assertEqual(tc5[ch02[5][15]], "TERRAIN_FLOOR_REGULAR")
        ch02_changes = parse_map_change_tiles().get("CH02", [])
        self.assertTrue(
            any(ox == 14 and oy == 5 for ox, oy, _, _ in ch02_changes),
            f"CH-02 must register a MapChange at (14,5), found {ch02_changes}",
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

        # CH-05 Lyon's Library: Castle Interior TC3 with indoor throne, steward room, and 3 reachable vaults
        tc3 = self.tile_configs[3]
        ch05 = load_map_metatiles("CH05")
        self.assertEqual(tc3[ch05[5][15]], "TERRAIN_THRONE")
        self.assertEqual(tc3[ch05[2][3]], "TERRAIN_HOUSE")
        for cx, cy in ((8, 2), (13, 1), (13, 10)):
            self.assertEqual(tc3[ch05[cy][cx]], "TERRAIN_CHEST_FULL")
        # BFS reachability from deploy (2,6) to all 3 vaults, steward (3,2), and throne (15,5)
        w, h = CHAPTER_DIMS["CH05"]
        seen = {(2, 6)}
        q = deque([(2, 6)])
        while q:
            x, y = q.popleft()
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                nx, ny = x + dx, y + dy
                if 0 <= nx < w and 0 <= ny < h and (nx, ny) not in seen:
                    if tc3[ch05[ny][nx]] not in IMPASSABLE_FOOT_TERRAINS:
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

        def _audit_landmark_grid(ch_key: str, tc_num: int, grid: list[list[int]]) -> list[str]:
            errs: list[str] = []
            terrains = self.tile_configs[tc_num]
            h = len(grid)
            w = len(grid[0])
            distinct_mts = {mt for row in grid for mt in row}
            if len(distinct_mts) < 15:
                errs.append(f"{ch_key} has only {len(distinct_mts)} distinct metatiles (< 15)")
            if tc_num == 3:
                for y, row in enumerate(grid):
                    for x, mt in enumerate(row):
                        if mt == 128:
                            errs.append(f"{ch_key} ({x},{y}) uses outdoor remnant metatile 128 in indoor TC3")
            for y, row in enumerate(grid):
                for x, mt in enumerate(row):
                    if terrains[mt] == "TERRAIN_VILLAGE_REGULAR" and tc_num != 3:
                        if not (1 <= x <= w - 2 and 2 <= y <= h - 1):
                            errs.append(f"{ch_key} village gate ({x},{y}) lacks room for 3x3 village block")
                            continue
                        block = [grid[vy][vx] for vy in range(y - 2, y + 1) for vx in range(x - 1, x + 2)]
                        if len(set(block)) < 9:
                            errs.append(
                                f"{ch_key} village at ({x},{y}) is not a full 9-tile 3x3 structure: {block}"
                            )
            return errs

        for ch_key, tup in EXPECTED_TILESETS.items():
            tc_num = TILE_CONFIG_ID_TO_NUM[tup[3]]
            terrains = self.tile_configs[tc_num]
            grid = load_map_metatiles(ch_key)
            with self.subTest(chapter=ch_key):
                self.assertEqual(_audit_landmark_grid(ch_key, tc_num, grid), [])

                # Verify every Vendor(...) and Armory(...) event resolves to matching shop terrain (base or MapChange)
                ev_text = (GRADO / "src" / f"{ch_key.lower()}_events.c").read_text(encoding="utf-8")
                for sm in re.finditer(r"\b(Vendor|Armory)\s*\([^,]+,\s*(\d+)\s*,\s*(\d+)\s*\)", ev_text):
                    skind = sm.group(1).upper()
                    sx, sy = int(sm.group(2)), int(sm.group(3))
                    want_terr = f"TERRAIN_{skind}"
                    base_terr = terrains[grid[sy][sx]]
                    # TC5 (CH02 Fort) has no TERRAIN_ARMORY metatile and dispatches (1,10) via GradoCh02_GetArmoryItems
                    if ch_key == "CH02" and (sx, sy) == (1, 10):
                        self.assertEqual(base_terr, "TERRAIN_ROAD")
                        continue
                    if base_terr != want_terr:
                        mc_terrs = {
                            terrains[raw_tile >> 2]
                            for ox, oy, _, vals in map_changes.get(ch_key, [])
                            if ox == sx and oy == sy
                            for raw_tile in vals
                            if raw_tile != 0
                        }
                        self.assertIn(
                            want_terr,
                            mc_terrs,
                            f"{ch_key} {skind} at ({sx},{sy}) has {base_terr} and no {want_terr} MapChange",
                        )

        # Negative controls: isolated 1x1 village gate and indoor TC3 metatile 128 must fail closed
        bad_ch01 = [r[:] for r in load_map_metatiles("CH01")]
        bad_ch01[3][5] = bad_ch01[3][4]  # duplicate roof metatile in 3x3 village block above (5,4)
        self.assertTrue(_audit_landmark_grid("CH01", 1, bad_ch01))

        bad_ch17 = [r[:] for r in load_map_metatiles("CH17")]
        bad_ch17[3][10] = 128
        self.assertTrue(_audit_landmark_grid("CH17", 3, bad_ch17))

    def test_tc_grado_maps_002_ground_infantry_reachability_and_zero_trapped_spawns(self) -> None:
        movecost_doc = json.loads((ROOT / "src/data/movecost.json").read_text(encoding="utf-8"))
        foot_costs: dict[str, int] = next(
            p["normal"]["values"] for p in movecost_doc["profiles"] if p["profile"] == "CommonT2"
        )

        classes_doc = json.loads((ROOT / "src/data/classes.json").read_text(encoding="utf-8"))
        flyer_classes = {
            row["class"]
            for row in classes_doc["classes"]
            if any(a in row.get("attributes", []) for a in ("CA_PEGASUS", "CA_WYVERN"))
            or row["class"] in ("CLASS_GORGON", "CLASS_MOGALL", "CLASS_ARCH_MOGALL", "CLASS_GARGOYLE", "CLASS_DEATHGOYLE", "CLASS_DRACO_ZOMBIE", "CLASS_PHANTOM")
        }

        map_changes = parse_map_change_tiles()
        chdata_text = CHAPTERDATA_C.read_text(encoding="utf-8")

        def _reachable_from(
            terrs_base: list[list[str]],
            terrs_open: list[list[str]],
            starts: list[tuple[int, int]],
        ) -> set[tuple[int, int]]:
            h = len(terrs_open)
            w = len(terrs_open[0])
            seen = set(starts)
            q = deque(starts)
            while q:
                x, y = q.popleft()
                for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                    nx, ny = x + dx, y + dy
                    if 0 <= nx < w and 0 <= ny < h and (nx, ny) not in seen:
                        if foot_costs[terrs_base[ny][nx]] > 0 or foot_costs[terrs_open[ny][nx]] > 0:
                            seen.add((nx, ny))
                            q.append((nx, ny))
            return seen

        unit_re = re.compile(r"\{[^{}]*(?:\{[^{}]*\}[^{}]*)*\}", re.DOTALL)
        for ch_key, tup in EXPECTED_TILESETS.items():
            tc_num = TILE_CONFIG_ID_TO_NUM[tup[3]]
            terrains = self.tile_configs[tc_num]
            grid = load_map_metatiles(ch_key)
            w, h = CHAPTER_DIMS[ch_key]
            base_terrs = [[terrains[grid[y][x]] for x in range(w)] for y in range(h)]
            open_terrs = [r[:] for r in base_terrs]
            for ox, oy, _, vals in map_changes.get(ch_key, []):
                for idx, raw_tile in enumerate(vals):
                    if raw_tile != 0 and ox + idx < w and oy < h:
                        open_terrs[oy][ox + idx] = terrains[raw_tile >> 2]

            ev_text = (GRADO / "src" / f"{ch_key.lower()}_events.c").read_text(encoding="utf-8")
            blue_starts: list[tuple[int, int]] = []
            with self.subTest(chapter=ch_key):
                for bm in unit_re.finditer(ev_text):
                    blk = bm.group(0)
                    fm = re.search(r"\.allegiance\s*=\s*(FACTION_ID_[A-Z]+)", blk)
                    clm = re.search(r"\.classIndex\s*=\s*(CLASS_[A-Z0-9_]+)", blk)
                    xm = re.search(r"\.xPosition\s*=\s*(\d+)", blk)
                    ym = re.search(r"\.yPosition\s*=\s*(\d+)", blk)
                    if not (fm and clm and xm and ym):
                        continue
                    fac, cls_id, ux, uy = fm.group(1), clm.group(1), int(xm.group(1)), int(ym.group(1))
                    self.assertTrue(0 <= ux < w and 0 <= uy < h, f"{ch_key} spawn ({ux},{uy}) out of bounds")
                    if cls_id not in flyer_classes:
                        self.assertGreater(
                            foot_costs[base_terrs[uy][ux]],
                            0,
                            f"{ch_key} ground unit ({cls_id}, {fac}) at ({ux},{uy}) stands on impassable {base_terrs[uy][ux]}",
                        )
                    if fac == "FACTION_ID_BLUE":
                        blue_starts.append((ux, uy))

                self.assertTrue(blue_starts, f"{ch_key} must define at least one blue starting unit")
                reach = _reachable_from(base_terrs, open_terrs, blue_starts)

                for (lx, ly) in parse_location_events(ch_key):
                    self.assertIn((lx, ly), reach, f"{ch_key} location event ({lx},{ly}) unreachable by foot")
                for sm in re.finditer(r"\b(Vendor|Armory)\s*\([^,]+,\s*(\d+)\s*,\s*(\d+)\s*\)", ev_text):
                    sx, sy = int(sm.group(2)), int(sm.group(3))
                    self.assertIn((sx, sy), reach, f"{ch_key} shop ({sx},{sy}) unreachable by foot")

                ch_suf = ch_key[2:].capitalize() if ch_key != "CHFINAL" else "Final"
                cdm = re.search(
                    rf"sGradoCh{ch_suf}ChapterData\s*=\s*\{{(.*?)\n\}};",
                    chdata_text,
                    re.DOTALL | re.IGNORECASE,
                )
                if cdm and "GOAL_TYPE_SEIZE" in cdm.group(1):
                    dx = re.search(r"\.destPosX\s*=\s*(\d+)", cdm.group(1))
                    dy = re.search(r"\.destPosY\s*=\s*(\d+)", cdm.group(1))
                    if dx and dy:
                        seize_xy = (int(dx.group(1)), int(dy.group(1)))
                        self.assertIn(seize_xy, reach, f"{ch_key} Seize tile {seize_xy} unreachable by foot")

        # Negative control: ringing CH-01 village (11,7) with impassable walls must fail ground BFS
        g01 = load_map_metatiles("CH01")
        tc1 = self.tile_configs[1]
        b01 = [[tc1[g01[y][x]] for x in range(17)] for y in range(12)]
        for wx, wy in ((10, 7), (12, 7), (11, 6), (11, 8)):
            b01[wy][wx] = "TERRAIN_WALL_REGULAR"
        self.assertNotIn((11, 7), _reachable_from(b01, b01, [(3, 9)]))


if __name__ == "__main__":
    unittest.main()
