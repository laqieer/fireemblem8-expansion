#!/usr/bin/env python3
"""M1 vertical-slice verifier for Restoration of Grado (#329 / TC-GRADO-M1-001).

Exercises real M1 contracts without mocks:
  1. Real map terrain & coordinate walkability on committed CH00.mar and CH02.tmx
     decoded through TileConfiguration10 (ObjectType10 / MapPalette18 / TileConfig10).
  2. Deterministic characters.json roster & #325 portrait binding check.
  3. Native C gameplay suite compiling and linking the real M1 providers and
     event hooks (ch00_events.c, ch02_events.c, native_flags.c, bmdifficulty.c,
     bmmenu.c, chapterdata.c, data_battlequotes.c, data_event_trigger.c, #327 state).
  4. Optional linked-ELF/ROM verification across release profiles plus negative control.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any, Sequence

REPO_ROOT = Path(__file__).resolve().parents[3]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))


class M1VerificationError(RuntimeError):
    """Raised when any Restoration of Grado M1 acceptance criterion fails."""


# TileConfiguration10 terrain IDs (include/constants/terrains.h)
IMPASSABLE_TERRAINS: frozenset[int] = frozenset((0x00, 0x1A, 0x1B, 0x1F, 0x20, 0x22, 0x33))
TERRAIN_THRONE = 0x1F  # Wait: checked dynamically against include/constants/terrains.h below!


def _load_terrain_constants(repo_root: Path) -> dict[str, int]:
    out: dict[str, int] = {}
    for rel in ("include/constants/terrains.h", "include/expansion_custom_terrain.h"):
        p = repo_root / rel
        if not p.is_file():
            continue
        src = p.read_text(encoding="utf-8")
        for m in re.finditer(r"\b(TERRAIN_[A-Z0-9_]+)\s*=\s*(0x[0-9a-fA-F]+|\d+)", src):
            out[m.group(1)] = int(m.group(2), 0)
    return out


def _decompress_lz77(data: bytes) -> bytes:
    if len(data) < 4 or data[0] != 0x10:
        raise M1VerificationError("invalid GBA LZ77 header")
    out_len = data[1] | (data[2] << 8) | (data[3] << 16)
    out = bytearray()
    pos = 4
    while len(out) < out_len:
        if pos >= len(data):
            raise M1VerificationError("truncated LZ77 stream")
        flags = data[pos]
        pos += 1
        for bit in range(7, -1, -1):
            if len(out) >= out_len:
                break
            if (flags >> bit) & 1:
                b1, b2 = data[pos], data[pos + 1]
                pos += 2
                length = ((b1 >> 4) & 0xF) + 3
                disp = (((b1 & 0xF) << 8) | b2) + 1
                for _ in range(length):
                    out.append(out[-disp])
            else:
                out.append(data[pos])
                pos += 1
    return bytes(out[:out_len])


def _load_tileconfig5_terrains(repo_root: Path) -> bytes:
    """Load the 1024-entry Grado Keep TileConfiguration10 terrain table from committed source (clean-checkout safe)."""
    src_s = repo_root / "graphics/map/grado/TileConfiguration10.S"
    if not src_s.is_file():
        src_s = repo_root / "graphics/map/TileConfiguration10.S"
    if src_s.is_file():
        terrains = _load_terrain_constants(repo_root)
        values: list[int] = []
        for raw_line in src_s.read_text(encoding="utf-8").splitlines():
            line = raw_line.split("@", 1)[0].strip()
            if not line.startswith(".byte"):
                continue
            for tok in line[len(".byte") :].split(","):
                name = tok.strip()
                if not name:
                    continue
                values.append(terrains[name] if name in terrains else int(name, 0))
        if len(values) != 1024:
            raise M1VerificationError(
                f"{src_s} yielded {len(values)} terrain entries (expected 1024)"
            )
        return bytes(values)
    tc_path = repo_root / "graphics/map/TileConfiguration10.bin"
    if not tc_path.is_file():
        tc_lz = repo_root / "graphics/map/TileConfiguration10.bin.lz"
        if not tc_lz.is_file():
            raise M1VerificationError(f"missing TileConfiguration10 source/asset under {repo_root / 'graphics/map'}")
        raw = _decompress_lz77(tc_lz.read_bytes())
    else:
        raw = tc_path.read_bytes()
    # FE8 TileConfiguration layout: 1024 * 8 bytes metatile TSA + 1024 bytes terrain table.
    if len(raw) < 1024 * 9:
        raise M1VerificationError(f"TileConfiguration10 too small ({len(raw)} B)")
    return raw[1024 * 8 : 1024 * 9]


def _decode_ch00_mar(repo_root: Path) -> tuple[int, int, list[list[int]]]:
    mar_path = repo_root / "graphics/map/layout/grado/CH00.mar"
    meta_path = repo_root / "graphics/map/layout/grado/CH00.json"
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    w = int(meta["width"])
    h = int(meta["height"])
    raw = mar_path.read_bytes()
    if len(raw) != w * h * 2:
        raise M1VerificationError(f"unexpected CH00.mar byte size {len(raw)} != {w * h * 2}")
    grid: list[list[int]] = []
    for y in range(h):
        row = []
        for x in range(w):
            # scripts/mar_to_map.py shifts each little-endian MAR u16 right by 3;
            # FE8 map tiles store metatile index in bits [11:2] of the resulting u16.
            v = struct.unpack_from("<H", raw, (y * w + x) * 2)[0] >> 3
            row.append((v >> 2) & 0x3FF)
        grid.append(row)
    return w, h, grid


def _decode_ch02_tmx(repo_root: Path) -> tuple[int, int, list[list[int]]]:
    tmx_path = repo_root / "examples/restoration-of-grado/assets/maps/CH02.tmx"
    tree = ET.parse(tmx_path)
    root = tree.getroot()
    w = int(root.attrib["width"])
    h = int(root.attrib["height"])
    layer = root.find("layer")
    if layer is None:
        raise M1VerificationError("CH02.tmx missing <layer>")
    data_el = layer.find("data")
    if data_el is None or not data_el.text:
        raise M1VerificationError("CH02.tmx missing <data>")
    vals = [int(tok.strip()) for tok in data_el.text.replace("\n", ",").split(",") if tok.strip()]
    if len(vals) != w * h:
        raise M1VerificationError(f"CH02.tmx tile count {len(vals)} != {w * h}")
    grid: list[list[int]] = []
    for y in range(h):
        row = []
        for x in range(w):
            gid = vals[y * w + x]
            # FE8 TMX metatiles store 1-based shifted FE8 tile values ((metatile << 2) + 1).
            row.append(((gid - 1) >> 2) & 0x3FF if gid > 0 else 0)
        grid.append(row)
    return w, h, grid


def _extract_unit_coords(c_source: str) -> list[tuple[str, int, int]]:
    """Extract all (array_name, xPosition, yPosition) from struct UnitDefinition initializers.

    Parses each brace-delimited entry independently of field order and integer literal radix
    (decimal, 0x hex, etc.) so reordered or hex spawns can never bypass walkability checks.
    """
    stripped = re.sub(r"/\*.*?\*/", " ", c_source, flags=re.DOTALL)
    stripped = re.sub(r"//[^\n]*", " ", stripped)
    out: list[tuple[str, int, int]] = []
    arr_re = re.compile(r"struct\s+UnitDefinition\s+(\w+)\s*\[\s*\]\s*=\s*\{")
    x_re = re.compile(r"\.xPosition\s*=\s*(-?(?:0[xX][0-9a-fA-F]+|\d+))")
    y_re = re.compile(r"\.yPosition\s*=\s*(-?(?:0[xX][0-9a-fA-F]+|\d+))")
    for m_arr in arr_re.finditer(stripped):
        cur_arr = m_arr.group(1)
        idx = m_arr.end()
        depth = 1
        entry_start: int | None = None
        while idx < len(stripped) and depth > 0:
            ch = stripped[idx]
            if ch == "{":
                if depth == 1:
                    entry_start = idx + 1
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 1 and entry_start is not None:
                    entry_body = stripped[entry_start:idx]
                    xm = x_re.search(entry_body)
                    ym = y_re.search(entry_body)
                    if xm is not None or ym is not None:
                        if xm is None or ym is None:
                            raise M1VerificationError(
                                f"{cur_arr}: UnitDefinition entry missing xPosition or yPosition"
                            )
                        out.append((cur_arr, int(xm.group(1), 0), int(ym.group(1), 0)))
                    entry_start = None
            idx += 1
    return out


def check_map_walkability(repo_root: Path = REPO_ROOT) -> dict[str, Any]:
    """Verify every M1 CH00/CH02 spawn, reinforcement, and objective tile against TileConfiguration10."""
    repo_root = repo_root.resolve()
    terrains = _load_terrain_constants(repo_root)
    tc5 = _load_tileconfig5_terrains(repo_root)

    impassable = {
        terrains[k]
        for k in (
            "TERRAIN_NONE",
            "TERRAIN_FENCE_REGULAR",
            "TERRAIN_WALL_REGULAR",
            "TERRAIN_WALL_DAMAGED",
            "TERRAIN_DOOR",
            "TERRAIN_ROOF",
            "TERRAIN_CLIFF",
            "TERRAIN_FENCE_32",
            "TERRAIN_BRACE",
            "TERRAIN_MAST",
        )
    }
    throne_id = terrains["TERRAIN_THRONE"]

    ch00_w, ch00_h, ch00_grid = _decode_ch00_mar(repo_root)
    ch02_w, ch02_h, ch02_grid = _decode_ch02_tmx(repo_root)

    ch00_src = (repo_root / "examples/restoration-of-grado/src/ch00_events.c").read_text(encoding="utf-8")
    ch02_src = (repo_root / "examples/restoration-of-grado/src/ch02_events.c").read_text(encoding="utf-8")

    # Verify key map landmarks directly on real TileConfiguration10 terrain grids.
    ch00_altar_t = tc5[ch00_grid[3][4]]
    if ch00_altar_t != throne_id:
        raise M1VerificationError(f"CH00 Altar (4,3) terrain 0x{ch00_altar_t:02X} != TERRAIN_THRONE (0x{throne_id:02X})")
    ch02_dais_t = tc5[ch02_grid[1][14]]
    if ch02_dais_t != throne_id:
        raise M1VerificationError(f"CH02 Seize Dais (14,1) terrain 0x{ch02_dais_t:02X} != TERRAIN_THRONE (0x{throne_id:02X})")

    def _bfs_reachable(w: int, h: int, grid: list[list[int]], start: tuple[int, int]) -> set[tuple[int, int]]:
        sx, sy = start
        if not (0 <= sx < w and 0 <= sy < h) or tc5[grid[sy][sx]] in impassable:
            return set()
        seen = {(sx, sy)}
        q = [(sx, sy)]
        while q:
            cx, cy = q.pop(0)
            for nx, ny in ((cx - 1, cy), (cx + 1, cy), (cx, cy - 1), (cx, cy + 1)):
                if 0 <= nx < w and 0 <= ny < h and (nx, ny) not in seen:
                    if tc5[grid[ny][nx]] not in impassable:
                        seen.add((nx, ny))
                        q.append((nx, ny))
        return seen

    def _validate_chapter(label: str, w: int, h: int, grid: list[list[int]], src: str) -> dict[str, Any]:
        coords = _extract_unit_coords(src)
        if not coords:
            raise M1VerificationError(f"{label}: no UnitDefinition coordinates found")
        by_arr: dict[str, list[tuple[int, int]]] = {}
        for arr_name, x, y in coords:
            if not (0 <= x < w and 0 <= y < h):
                raise M1VerificationError(f"{label} {arr_name}: out-of-bounds spawn ({x},{y}) for {w}x{h}")
            tid = tc5[grid[y][x]]
            if tid in impassable:
                raise M1VerificationError(
                    f"{label} {arr_name}: spawn ({x},{y}) lands on impassable terrain 0x{tid:02X}"
                )
            by_arr.setdefault(arr_name, []).append((x, y))
        for arr_name, pts in by_arr.items():
            if len(pts) != len(set(pts)):
                raise M1VerificationError(f"{label} {arr_name}: duplicate unit coordinates in {pts}")
        return {"width": w, "height": h, "unit_definitions_checked": len(coords), "arrays": len(by_arr)}

    r00 = _validate_chapter("CH00", ch00_w, ch00_h, ch00_grid, ch00_src)
    r02 = _validate_chapter("CH02", ch02_w, ch02_h, ch02_grid, ch02_src)

    # Prove Amelia's infantry movement reaches every required objective, boss, and visit tile
    # without needing closed-door map changes or Duessel (4929601860).
    ch00_reach = _bfs_reachable(ch00_w, ch00_h, ch00_grid, (2, 5))
    for lbl, pt in (("Altar", (4, 3)), ("Boss Raider", (12, 4))):
        if pt not in ch00_reach:
            raise M1VerificationError(f"CH00 Amelia (2,5) cannot traverse to {lbl} {pt} (reached {len(ch00_reach)} tiles)")
    ch02_reach = _bfs_reachable(ch02_w, ch02_h, ch02_grid, (5, 10))
    for lbl, pt in (
        ("Seize Dais", (14, 1)),
        ("Civic Hall", (13, 5)),
        ("Capital Armory", (1, 10)),
        ("Odo", (7, 4)),
        ("Perrin", (4, 7)),
    ):
        if pt not in ch02_reach:
            raise M1VerificationError(f"CH02 Amelia (5,10) cannot traverse to {lbl} {pt} (reached {len(ch02_reach)} tiles)")
    return {"ch00": r00, "ch02": r02, "ch00_altar_throne": True, "ch02_dais_throne": True}


def check_roster_contract(repo_root: Path = REPO_ROOT) -> dict[str, Any]:
    """Verify characters.json matches build_grado_characters.py and preserves #325 portraits & Amelia CA_LORD."""
    repo_root = repo_root.resolve()
    builder_path = repo_root / "examples/restoration-of-grado/data/build_grado_characters.py"
    spec = importlib.util.spec_from_file_location("grado_char_builder", builder_path)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    expected = mod.build_characters_document(repo_root)
    committed_path = repo_root / "examples/restoration-of-grado/data/characters.json"
    committed = json.loads(committed_path.read_text(encoding="utf-8"))
    if committed != expected:
        raise M1VerificationError("examples/restoration-of-grado/data/characters.json is out of sync with build_grado_characters.py")

    by_id = {r["character"]: r for r in committed["characters"] if "character" in r}
    by_cid = {r["characterId"]: r for r in committed["characters"] if "characterId" in r}
    amelia = by_id["CHARACTER_AMELIA"]
    if "CA_LORD" not in amelia.get("attributes", []):
        raise M1VerificationError("Amelia missing CA_LORD attribute in Grado characters.json")
    expected_portraits = {
        "CHARACTER_MANSEL": 108,   # Ingrid (#325 original)
        "CHARACTER_GILLIAM": 110,  # Odo (#325 original)
        "CHARACTER_FORDE": 112,    # Perrin (#325 original)
        "CHARACTER_VIGARDE": 113,  # Roderich (#325 original)
    }
    for cid, pid in expected_portraits.items():
        if by_id[cid].get("portrait") != pid:
            raise M1VerificationError(f"{cid} portrait {by_id[cid].get('portrait')} != expected {pid}")

    # Verify every remapped M1 character binds its project-authored GRADO_MSG_UI_DESC_* ID (>= 3414)
    # rather than retaining a stock FE8 description (e.g. Frelia/Renais/Rausten/Carcino/Vigarde) or 0.
    msg_ids = mod._load_grado_msg_ids(repo_root)
    base_count = 3414
    expected_remapped_descs: dict[str, tuple[dict[str, Any], str]] = {
        "CHARACTER_GILLIAM": (by_id["CHARACTER_GILLIAM"], "UI-DESC-CHAR-ODO"),
        "CHARACTER_FORDE": (by_id["CHARACTER_FORDE"], "UI-DESC-CHAR-PERRIN"),
        "CHARACTER_ROSS": (by_id["CHARACTER_ROSS"], "UI-DESC-CHAR-REVA"),
        "CHARACTER_VIGARDE": (by_id["CHARACTER_VIGARDE"], "UI-DESC-CHAR-RODERICH"),
        "CHARACTER_MANSEL": (by_id["CHARACTER_MANSEL"], "UI-DESC-NPC-CH02-INGRID"),
        "CHARACTER_ONEILL": (by_id["CHARACTER_ONEILL"], "UI-DESC-BOSS-CH00-RAIDER"),
        "CHARACTER_BREGUET": (by_id["CHARACTER_BREGUET"], "UI-DESC-BOSS-CH02-DRUS"),
        "CHARACTER_CITIZEN": (by_id["CHARACTER_CITIZEN"], "UI-DESC-NPC-CH00-CORTEGE"),
        "CHARACTER_BANDIT_CH5": (by_id["CHARACTER_BANDIT_CH5"], "UI-DESC-ENEMY-CH00-RAIDER"),
        "CHARACTER_0x67": (by_cid[0x67], "UI-DESC-ENEMY-CH00-RAIDER"),
    }
    verified_descs: dict[str, int] = {}
    for label, (row, seg_id) in expected_remapped_descs.items():
        exp_desc_id = msg_ids[seg_id]
        actual_desc_id = row.get("descTextId")
        if actual_desc_id != exp_desc_id or not isinstance(actual_desc_id, int) or actual_desc_id < base_count:
            raise M1VerificationError(
                f"{label} descTextId {actual_desc_id!r} != project-authored {seg_id} ({exp_desc_id})"
            )
        verified_descs[label] = actual_desc_id

    # Verify zero inherited vanilla FE8 supportData links remain: before M7 supports.json
    # exists, all characters must have supportData == None; once M7 supports.json lands,
    # every character must match supports.json's exact authored Grado support table.
    sup_path = repo_root / "examples/restoration-of-grado/data/supports.json"
    grado_sup_owners = (
        {r["owner"]: r["symbol"] for r in json.loads(sup_path.read_text(encoding="utf-8"))["records"]}
        if sup_path.is_file()
        else {}
    )
    remaining_supports = [
        row.get("character", row.get("characterId"))
        for row in committed["characters"]
        if row.get("supportData") != grado_sup_owners.get(row.get("character"))
    ]
    if remaining_supports:
        raise M1VerificationError(
            f"Grado characters.json has unexpected supportData on: {remaining_supports[:8]}"
        )

    return {
        "characters": len(committed["characters"]),
        "amelia_ca_lord": True,
        "inherited_supports_cleared": True,
        "original_portraits_verified": expected_portraits,
        "remapped_descriptions_verified": verified_descs,
        "retired_duessel_drus_combat": check_retired_duessel_drus_defeat(repo_root),
    }


_WEXP_ORDER: dict[str, int] = {
    "WPN_EXP_0": 0,
    "WPN_EXP_E": 1,
    "WPN_EXP_D": 31,
    "WPN_EXP_C": 71,
    "WPN_EXP_B": 121,
    "WPN_EXP_A": 181,
    "WPN_EXP_S": 251,
}

_ARMOR_CLASSES: frozenset[str] = frozenset((
    "CLASS_ARMOR_KNIGHT",
    "CLASS_ARMOR_KNIGHT_F",
    "CLASS_GENERAL",
    "CLASS_GENERAL_F",
    "CLASS_GREAT_KNIGHT",
    "CLASS_GREAT_KNIGHT_F",
))


def _parse_ch02_available_items(ch02_events_src: str) -> tuple[list[str], list[str]]:
    """Extract Odo's starting items from sGradoCh02NpcUnits and sGradoCh02ArmoryItems."""
    npc_m = re.search(
        r"sGradoCh02NpcUnits\[\]\s*=\s*\{(.*?)\n\};",
        ch02_events_src,
        re.S,
    )
    if npc_m is None:
        raise M1VerificationError("ch02_events.c: missing sGradoCh02NpcUnits")
    odo_m = re.search(
        r"\.charIndex\s*=\s*GRADO_CHAR_ODO\b[^}]*?\.items\s*=\s*\{([^}]+)\}",
        npc_m.group(1),
        re.S,
    )
    if odo_m is None:
        raise M1VerificationError("ch02_events.c: missing GRADO_CHAR_ODO UnitDefinition items in sGradoCh02NpcUnits")
    odo_items = re.findall(r"\bITEM_[A-Z0-9_]+\b", odo_m.group(1))

    arm_m = re.search(
        r"sGradoCh02ArmoryItems\[\]\s*=\s*\{([^}]+)\}",
        ch02_events_src,
        re.S,
    )
    if arm_m is None:
        raise M1VerificationError("ch02_events.c: missing sGradoCh02ArmoryItems inventory")
    armory_items = [
        tok for tok in re.findall(r"\bITEM_[A-Z0-9_]+\b", arm_m.group(1)) if tok != "ITEM_NONE"
    ]
    return odo_items, armory_items


def check_retired_duessel_drus_defeat(
    repo_root: Path = REPO_ROOT,
    *,
    available_items_override: Sequence[str] | None = None,
) -> dict[str, Any]:
    """Verify a retired-Duessel CH-02 Council/Local party at base Strength can overcome
    Drus's Throne defense and regeneration using real FE8 combat math (4969258790)."""
    repo_root = repo_root.resolve()
    chars_doc = json.loads(
        (repo_root / "examples/restoration-of-grado/data/characters.json").read_text(encoding="utf-8")
    )
    classes_doc = json.loads((repo_root / "src/data/classes.json").read_text(encoding="utf-8"))
    items_doc = json.loads((repo_root / "src/data/items.json").read_text(encoding="utf-8"))
    ch02_src = (repo_root / "examples/restoration-of-grado/src/ch02_events.c").read_text(encoding="utf-8")

    by_char = {r["character"]: r for r in chars_doc["characters"] if "character" in r}
    by_class = {r["class"]: r for r in classes_doc["classes"] if "class" in r}
    by_item = {r["item"]: r for r in items_doc["items"] if "item" in r}

    def _effective_stats(char_key: str) -> dict[str, int]:
        crow = by_char[char_key]
        cls = by_class[crow["defaultClass"]]
        cb = cls.get("base", {})
        pb = crow.get("base", {})
        return {k: int(cb.get(k, 0)) + int(pb.get(k, 0)) for k in ("hp", "pow", "skl", "spd", "def", "res")}

    drus_row = by_char["CHARACTER_BREGUET"]
    drus_class = drus_row["defaultClass"]
    drus_stats = _effective_stats("CHARACTER_BREGUET")
    throne_def_bonus = 3
    drus_eff_def = drus_stats["def"] + throne_def_bonus
    drus_throne_heal = drus_stats["hp"] // 10

    odo_items, armory_items = _parse_ch02_available_items(ch02_src)
    if available_items_override is not None:
        item_pool = list(available_items_override)
    else:
        item_pool = sorted(set(odo_items) | set(armory_items) | {"ITEM_LANCE_IRON", "ITEM_SWORD_IRON", "ITEM_BOW_IRON"})

    # Non-Duessel, non-Knoll CH-02 combat allies at base stats (zero Strength gains).
    allies = (
        ("Amelia", "CHARACTER_AMELIA"),
        ("Odo", "CHARACTER_GILLIAM"),
        ("Perrin", "CHARACTER_FORDE"),
        ("Reva", "CHARACTER_ROSS"),
    )
    defeat_options: dict[str, dict[str, Any]] = {}
    for label, char_key in allies:
        crow = by_char[char_key]
        stats = _effective_stats(char_key)
        ranks = {k: _WEXP_ORDER[v] for k, v in crow.get("baseRanks", {}).items()}
        best: dict[str, Any] | None = None
        for item_key in item_pool:
            irow = by_item.get(item_key)
            if irow is None or "IA_WEAPON" not in irow.get("attributes", []):
                continue
            wtype = irow.get("weaponType")
            req = _WEXP_ORDER.get(irow.get("requiredWexp", "WPN_EXP_0"), 0)
            if ranks.get(wtype, 0) < req:
                continue
            mt = int(irow["might"])
            # FE8 src/bmbattle.c:569-586: non-sacred effective weapons multiply might by 3.
            if irow.get("effectiveness") == "ItemEffectiveness_Armor" and drus_class in _ARMOR_CLASSES:
                mt *= 3
            dmg = max(0, stats["pow"] + mt - drus_eff_def)
            if best is None or dmg > best["damage_per_hit"]:
                best = {
                    "item": item_key,
                    "damage_per_hit": dmg,
                    "hits_to_defeat": (
                        (drus_stats["hp"] + dmg - 1) // dmg if dmg > drus_throne_heal else None
                    ),
                }
        if best is not None and best["damage_per_hit"] > drus_throne_heal:
            defeat_options[label] = best

    if not defeat_options:
        raise M1VerificationError(
            f"retired-Duessel CH-02 party at base Strength has no guaranteed way to overcome "
            f"Drus (HP={drus_stats['hp']}, Def={drus_eff_def}, throne_heal={drus_throne_heal}/turn) "
            f"with available weapons {item_pool}"
        )

    return {
        "drus_hp": drus_stats["hp"],
        "drus_effective_def": drus_eff_def,
        "drus_throne_heal": drus_throne_heal,
        "odo_items": odo_items,
        "armory_has_heavy_spear": "ITEM_LANCE_HEAVYSPEAR" in armory_items,
        "retired_duessel_defeat_options": defeat_options,
    }


def check_native_c_suite(repo_root: Path = REPO_ROOT) -> dict[str, Any]:
    """Compile and run the native C M1 gameplay suite against real M1 providers and event hooks."""
    repo_root = repo_root.resolve()
    cc = shutil.which("cc")
    if cc is None:
        raise M1VerificationError("host C compiler 'cc' unavailable")

    with tempfile.TemporaryDirectory(prefix="grado-m1-host-test-") as td_str:
        td = Path(td_str)
        # Generate constants/msg.h directly from real Grado release_texts.txt + textdefs.txt.
        gen_inc = td / "gen_inc"
        (gen_inc / "constants").mkdir(parents=True, exist_ok=True)
        cp_txt = subprocess.run(
            [
                sys.executable,
                str(repo_root / "scripts/texttools/textprocess.py"),
                str(repo_root / "examples/restoration-of-grado/text/release_texts.txt"),
                str(repo_root / "examples/restoration-of-grado/text/textdefs.txt"),
                str(td / "msg_data.c"),
                str(gen_inc / "constants/msg.h"),
                "utf8",
                "--grammar",
                "native",
            ],
            cwd=repo_root,
            capture_output=True,
            text=True,
            check=False,
        )
        if cp_txt.returncode != 0:
            raise M1VerificationError(f"textprocess failed: {cp_txt.stdout}\n{cp_txt.stderr}")

        # Generate real data_characters.c from Grado characters.json so the host C suite links
        # the exact production gCharacterData[] (bases, growths, CA_LORD, NULL pSupportData).
        gen_data = td / "gen_data"
        gen_data.mkdir(parents=True, exist_ok=True)
        cp_chars = subprocess.run(
            [
                sys.executable,
                "-m",
                "scripts.generated_data",
                "--message-header",
                str(gen_inc / "constants/msg.h"),
                "generate",
                "--table",
                "characters",
                "--source",
                str(repo_root / "examples/restoration-of-grado/data/characters.json"),
                "--out-dir",
                str(gen_data),
                "--inventory",
                str(gen_data / "characters_inventory.md"),
                "--no-roundtrip",
            ],
            cwd=repo_root,
            capture_output=True,
            text=True,
            check=False,
        )
        if cp_chars.returncode != 0:
            raise M1VerificationError(
                f"generated_data characters failed: {cp_chars.stdout}\n{cp_chars.stderr}"
            )

        sup_json = repo_root / "examples/restoration-of-grado/data/supports.json"
        if sup_json.is_file():
            cp_sup = subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "scripts.generated_data",
                    "generate",
                    "--table",
                    "supports",
                    "--source",
                    str(sup_json),
                    "--out-dir",
                    str(gen_data),
                    "--inventory",
                    str(gen_data / "supports_inventory.md"),
                    "--no-roundtrip",
                ],
                cwd=repo_root,
                capture_output=True,
                text=True,
                check=False,
            )
            if cp_sup.returncode != 0:
                raise M1VerificationError(
                    f"generated_data supports failed: {cp_sup.stdout}\n{cp_sup.stderr}"
                )

        # Generate a lightweight real gClassData[] table directly from src/data/classes.json
        # (bases, caps, growths, attributes, promotion, number) without pulling in anim/terrain blobs.
        classes_doc = json.loads((repo_root / "src/data/classes.json").read_text(encoding="utf-8"))
        cls_lines = [
            '#include "global.h"',
            '#include "bmunit.h"',
            '#include "constants/classes.h"',
            "",
            "CONST_DATA struct ClassData gClassData[0x100] = {",
        ]
        for row in classes_doc["classes"]:
            cname = row["class"]
            promo = row.get("promotion") or "CLASS_NONE"
            b = row.get("base", {})
            mx = row.get("max", {})
            gr = row.get("growth", {})
            attrs = " | ".join(row.get("attributes", [])) or "CA_NONE"
            cls_lines.append(
                f"    [{cname} - 1] = {{ "
                f".number = {cname}, .promotion = {promo}, "
                f".baseHP = {int(b.get('hp', 0))}, .basePow = {int(b.get('pow', 0))}, "
                f".baseSkl = {int(b.get('skl', 0))}, .baseSpd = {int(b.get('spd', 0))}, "
                f".baseDef = {int(b.get('def', 0))}, .baseRes = {int(b.get('res', 0))}, "
                f".baseCon = {int(b.get('con', 0))}, .baseMov = {int(b.get('mov', 0))}, "
                f".maxHP = {int(mx.get('hp', 60))}, .maxPow = {int(mx.get('pow', 20))}, "
                f".maxSkl = {int(mx.get('skl', 20))}, .maxSpd = {int(mx.get('spd', 20))}, "
                f".maxDef = {int(mx.get('def', 20))}, .maxRes = {int(mx.get('res', 20))}, "
                f".maxCon = {int(mx.get('con', 20))}, "
                f".growthHP = {int(gr.get('hp', 0))}, .growthPow = {int(gr.get('pow', 0))}, "
                f".growthSkl = {int(gr.get('skl', 0))}, .growthSpd = {int(gr.get('spd', 0))}, "
                f".growthDef = {int(gr.get('def', 0))}, .growthRes = {int(gr.get('res', 0))}, "
                f".growthLck = {int(gr.get('lck', 0))}, "
                f".attributes = {attrs} }},"
            )
        cls_lines.append("};")
        gen_classes_c = gen_data / "test_classes.c"
        gen_classes_c.write_text("\n".join(cls_lines) + "\n", encoding="ascii")

        fallback_inc = td / "fallback_inc"
        (fallback_inc / "src/data").mkdir(parents=True, exist_ok=True)
        (fallback_inc / "src/data/chapter_settings.h").write_text(
            'struct ROMChapterData CONST_DATA gChapterDataTable[0x50] = {\n'
            '    [0] = { .chapTitleId = 0 },\n'
            '    [2] = { .chapTitleId = 2 },\n'
            '};\n',
            encoding="ascii",
        )

        common = [
            cc,
            "-std=gnu11",
            "-fgnu89-inline",
            "-Wall",
            "-Wextra",
            "-Werror=implicit-function-declaration",
            "-Wno-unused-parameter",
            "-Wno-unused-variable",
            "-Wno-unused-function",
            "-Wno-int-to-pointer-cast",
            "-Wno-pointer-to-int-cast",
            "-Wno-address-of-packed-member",
            "-Wno-sign-compare",
            "-Wno-missing-field-initializers",
            "-Wno-type-limits",
            "-Wno-override-init",
            "-no-pie",
            "-funsigned-char",
            "-ffunction-sections",
            "-fdata-sections",
            "-DMODERN=1",
            "-DNONMATCHING=1",
            "-DBUGFIX=1",
            "-DFE8_EXPANSION_DEBUGTOOLS_ENABLED=0",
            "-DFE8_EXPANSION_SAVE_COMPAT_EPOCH=256",
            "-I",
            str(gen_inc),
            "-include",
            str(gen_inc / "constants/msg.h"),
            "-I",
            str(repo_root / "include"),
            "-I",
            str(repo_root),
            "-I",
            str(fallback_inc),
        ]

        bmsave_wrapper = td / "bmsave_host.c"
        bmsave_wrapper.write_text(
            '#include "global.h"\n'
            '#include "bmunit.h"\n'
            '#undef UNIT_CHAR_ID\n'
            '#define UNIT_CHAR_ID(aUnit) (((aUnit) != NULL && (aUnit)->pCharacterData != NULL) ? (aUnit)->pCharacterData->number : 0)\n'
            '#include "src/bmsave.c"\n',
            encoding="ascii",
        )

        sources = [
            ("harness", repo_root / "examples/restoration-of-grado/m1/test_m1_vertical_slice.c"),
            ("data_characters", gen_data / "data_characters.c"),
            *(
                [("data_supports", gen_data / "data_supports.c")]
                if (gen_data / "data_supports.c").is_file()
                else []
            ),
            ("test_classes", gen_classes_c),
            ("bmreliance", repo_root / "src/bmreliance.c"),
            ("ch00", repo_root / "examples/restoration-of-grado/src/ch00_events.c"),
            ("ch01", repo_root / "examples/restoration-of-grado/src/ch01_events.c"),
            ("ch02", repo_root / "examples/restoration-of-grado/src/ch02_events.c"),
            ("ch03", repo_root / "examples/restoration-of-grado/src/ch03_events.c"),
            ("ch04", repo_root / "examples/restoration-of-grado/src/ch04_events.c"),
            ("ch05", repo_root / "examples/restoration-of-grado/src/ch05_events.c"),
            ("ch05x", repo_root / "examples/restoration-of-grado/src/ch05x_events.c"),
            ("ch06", repo_root / "examples/restoration-of-grado/src/ch06_events.c"),
            ("ch07", repo_root / "examples/restoration-of-grado/src/ch07_events.c"),
            ("ch08", repo_root / "examples/restoration-of-grado/src/ch08_events.c"),
            ("ch09", repo_root / "examples/restoration-of-grado/src/ch09_events.c"),
            ("ch10", repo_root / "examples/restoration-of-grado/src/ch10_events.c"),
            ("ch11", repo_root / "examples/restoration-of-grado/src/ch11_events.c"),
            ("ch12", repo_root / "examples/restoration-of-grado/src/ch12_events.c"),
            ("ch13", repo_root / "examples/restoration-of-grado/src/ch13_events.c"),
            ("ch14", repo_root / "examples/restoration-of-grado/src/ch14_events.c"),
            ("ch15", repo_root / "examples/restoration-of-grado/src/ch15_events.c"),
            ("ch16", repo_root / "examples/restoration-of-grado/src/ch16_events.c"),
            ("ch17", repo_root / "examples/restoration-of-grado/src/ch17_events.c"),
            ("ch18", repo_root / "examples/restoration-of-grado/src/ch18_events.c"),
            ("ch18x", repo_root / "examples/restoration-of-grado/src/ch18x_events.c"),
            ("chfinal", repo_root / "examples/restoration-of-grado/src/chfinal_events.c"),
            ("chest_dispatch", repo_root / "examples/restoration-of-grado/src/grado_chest_dispatch.c"),
            ("state", repo_root / "examples/restoration-of-grado/src/state.c"),
            ("values", repo_root / "examples/restoration-of-grado/src/values.c"),
            ("campaign_state", repo_root / "examples/restoration-of-grado/src/campaign_state.c"),
            ("lifecycle", repo_root / "examples/restoration-of-grado/src/lifecycle.c"),
            ("native_save_load", repo_root / "examples/restoration-of-grado/src/native_save_load.c"),
            ("bmsave", bmsave_wrapper),
            ("bmsave_lib", repo_root / "src/bmsave-lib.c"),
            ("native_flags", repo_root / "examples/restoration-of-grado/src/native_flags.c"),
            ("bmdifficulty", repo_root / "examples/restoration-of-grado/providers/bmdifficulty.c"),
            ("bmmenu", repo_root / "examples/restoration-of-grado/providers/bmmenu.c"),
            ("chapterdata", repo_root / "examples/restoration-of-grado/providers/chapterdata.c"),
            ("chapter_title", repo_root / "examples/restoration-of-grado/providers/chapter_title.c"),
            ("battlequotes", repo_root / "examples/restoration-of-grado/providers/data_battlequotes.c"),
            ("event_trigger", repo_root / "examples/restoration-of-grado/providers/data_event_trigger.c"),
        ]
        objs: list[Path] = []
        for label, src in sources:
            obj = td / f"{label}.o"
            cp_c = subprocess.run(
                common + ["-c", str(src), "-o", str(obj)],
                cwd=repo_root,
                capture_output=True,
                text=True,
                check=False,
            )
            if cp_c.returncode != 0:
                raise M1VerificationError(f"M1 host compile failed for {label}:\n{cp_c.stdout}\n{cp_c.stderr}")
            objs.append(obj)

        bin_path = td / "test_m1_vertical_slice"
        cp_l = subprocess.run(
            common + [str(o) for o in objs] + [
                "-Wl,--gc-sections",
                "-Wl,--wrap=GetAvailableTileEventCommand",
                "-Wl,--wrap=SramOffsetToAddr",
                "-Wl,--wrap=SramAddrToOffset",
                "-o",
                str(bin_path),
            ],
            cwd=repo_root,
            capture_output=True,
            text=True,
            check=False,
        )
        if cp_l.returncode != 0:
            raise M1VerificationError(f"M1 host link failed:\n{cp_l.stdout}\n{cp_l.stderr}")

        cp_r = subprocess.run([str(bin_path)], cwd=repo_root, capture_output=True, text=True, check=False)
        if cp_r.returncode != 0:
            raise M1VerificationError(
                f"M1 native C test suite failed (exit {cp_r.returncode}): {cp_r.stderr.strip() or cp_r.stdout.strip()}"
            )
        return json.loads(cp_r.stdout.strip())


def _run_and_compare_scenario(
    gba_playtest: Any,
    rom_path: Path,
    resolver: Any,
    m1_dir: Path,
    name: str,
    *,
    sram_in: Path,
    sram_out: Path | None = None,
) -> dict[str, dict[str, int]]:
    sp = m1_dir / f"scenarios/{name}.json"
    fp = m1_dir / f"fingerprints/{name}.json"
    scen = gba_playtest.load_scenario(sp, symbol_resolver=resolver)
    expected = json.loads(fp.read_text(encoding="utf-8"))
    actual = gba_playtest.capture(rom_path, scen, sram_image=sram_in, sram_output=sram_out)
    diffs = gba_playtest.compare_fingerprints(expected, actual, policy="behavior")
    if diffs:
        raise M1VerificationError(f"M1 target-ROM scenario {name} behavior mismatch: {'; '.join(diffs[:5])}")
    return {
        c["name"]: {pr["address"].lower(): int(pr["value"], 0) for pr in c["probes"]}
        for c in actual["checkpoints"]
    }


def _is_valid_grado_title_fg_word(word: int) -> bool:
    nibbles = [(word >> (px * 4)) & 0xF for px in range(8)]
    return all(n in (0, 1, 3, 6) for n in nibbles) and any(n in (1, 3, 6) for n in nibbles)


def check_ch02_emulator(
    rom_path: Path,
    elf_path: Path,
    *,
    repo_root: Path = REPO_ROOT,
) -> dict[str, Any]:
    """Run zero-SRAM-patch end-to-end M1 target-ROM scenarios in headless libmGBA:
      1. Blank SRAM -> CH-00 clear -> EventScr_GradoCh00_Ending -> CH-02 Intro Grado title VRAM
         -> EventScr_GradoCh02_Opening (1,500G + Reva) -> CH-02 Prep Save;
      2. Cold-boot reload of CH-02 Prep Save -> SaveMenu Grado title VRAM + 1,500G idempotency;
      3. Organic CH-02 Prep cursor + START-skip / held-A / cancel-back / 3-way choices;
      4. Live Natasha retirement (no Game Over) + choice -> Target Suspend -> Cold-boot Resume;
      5. Target Suspend -> Cold-boot Resume -> Drus defeat -> Seize (14,1) -> EventScr_GradoCh02_Ending -> CH-03.
    """
    repo_root = repo_root.resolve()
    playtest_dir = repo_root / "tools/gba-playtest"
    if str(playtest_dir) not in sys.path:
        sys.path.insert(0, str(playtest_dir))
    import gba_playtest  # type: ignore[import-not-found]
    import probe_bindings  # type: ignore[import-not-found]

    resolver = probe_bindings.ElfSymbolResolver(elf_path)
    m1_dir = repo_root / "examples/restoration-of-grado/m1"
    with tempfile.TemporaryDirectory(prefix="grado-m1-ch02-emu-") as td_str:
        td = Path(td_str)
        blank = td / "blank.sav"
        blank.write_bytes(b"\xFF" * 0x8000)

        # 1. Real CH-00 -> CH-01 (Reva recruitment + Rout) -> CH-02 Prep Save from blank SRAM!
        prep_sav = td / "ch02_prep_real.sav"
        cp_c0 = _run_and_compare_scenario(
            gba_playtest, rom_path, resolver, m1_dir,
            "grado-m1-ch00-clear-to-ch02-prep", sram_in=blank, sram_out=prep_sav,
        )
        ch01_intro = cp_c0["ch01_intro_grado_title"]
        ch01_reva = cp_c0["ch01_reva_recruited"]
        intro = cp_c0["ch02_intro_grado_title"]
        prep_ent = cp_c0["ch02_prep_entered"]
        if (
            ch01_intro["gplayst+0x0e"] != 1
            or ch01_intro["gbmmapsize"] != ((12 << 16) | 17)
            or (ch01_intro["0x0300525c"] & 0x10) != 0x10
            or ch01_intro["0x06005000"] != 0
            or not _is_valid_grado_title_fg_word(ch01_intro["0x06005110"])
            or not _is_valid_grado_title_fg_word(ch01_intro["0x0600519c"])
            or ch01_reva["gplayst+0x08"] != 500
            or ch01_reva["gunitarrayblue+0xe0"] != 2
            or intro["gplayst+0x0e"] != 2
            or (intro["0x0300525c"] & 0x30) != 0x30
            or (intro["0x0300525f"] & 0x04) != 0x04
            or intro["0x06005000"] != 0
            or not _is_valid_grado_title_fg_word(intro["0x060050d0"])
            or not _is_valid_grado_title_fg_word(intro["0x060050f0"])
            or not _is_valid_grado_title_fg_word(intro["0x06005110"])
            or not _is_valid_grado_title_fg_word(intro["0x06005150"])
            or prep_ent["gplayst+0x08"] != 2000
            or (prep_ent["gplayst+0x14"] & 0x10) != 0x10
            or (prep_ent["0x0300525c"] & 0x30) != 0x30
            or (prep_ent["0x0300525f"] & 0x04) != 0x04
            or (prep_ent["0x03005270"] & 0x2000) != 0x2000
            or prep_ent["gunitarrayblue+0x08"] == 0
            or prep_ent["gunitarrayblue+0x50"] == 0
            or prep_ent["gunitarrayblue+0x98"] == 0
            or prep_ent["gunitarrayblue+0xe0"] != 2
        ):
            raise M1VerificationError("CH-00 -> CH-01 -> CH-02 Prep transition or Grado title VRAM check failed")

        # 2. Cold-boot reload of CH-02 Prep Save -> SaveMenu Grado title VRAM + no 1,500G double-grant!
        cp_pr = _run_and_compare_scenario(
            gba_playtest, rom_path, resolver, m1_dir,
            "grado-m1-ch02-prep-reload-idempotent", sram_in=prep_sav,
        )
        sm_vram = cp_pr["savemenu_grado_title_vram"]
        pr_ok = cp_pr["after_prep_reload_no_double_gold"]
        if (
            sm_vram["0x06016800"] != 0
            or sm_vram["0x060168d0"] != intro["0x060050d0"]
            or pr_ok["gplayst+0x0e"] != 2
            or pr_ok["gplayst+0x08"] != 2000
            or (pr_ok["gplayst+0x14"] & 0x10) != 0x10
            or (pr_ok["0x0300525c"] & 0x30) != 0x30
            or (pr_ok["0x0300525f"] & 0x04) != 0x04
            or (pr_ok["0x03005270"] & 0x2000) != 0x2000
            or pr_ok["gbmst+0x14"] != 5
            or pr_ok["gbmst+0x16"] != 10
        ):
            raise M1VerificationError("CH-02 Prep save/reload idempotency or SaveMenu title VRAM check failed")

        # 3. Organic 3-way legitimacy choices from the REAL CH-00-cleared prep_sav (zero SRAM edits!)
        results: dict[str, Any] = {}
        for branch_name, exp_onehot, exp_shop, exp_green, exp_red in (
            ("central", 1, 1, 5, 4),
            ("council", 2, 0, 3, 6),
            ("local", 4, 0, 3, 6),
        ):
            by_cp = _run_and_compare_scenario(
                gba_playtest, rom_path, resolver, m1_dir,
                f"grado-m1-ch02-choice-{branch_name}", sram_in=prep_sav,
            )
            cp_t1 = by_cp["ch02_turn1_prep_cursor"]
            cp_ha = by_cp["ch02_held_a_no_commit"]
            cp_pb = by_cp["ch02_pending_before_cancel"]
            cp_cb = by_cp["ch02_after_cancel_back"]
            cp_ok = by_cp[f"ch02_confirmed_{branch_name}"]
            g_cnt = sum(1 for i in range(6) if cp_ok[f"gunitarraygreen+0x{i * 0x48 + 0x08:02x}"] != 0)
            r_cnt = sum(1 for i in range(10) if cp_ok[f"gunitarrayred+0x{i * 0x48 + 0x08:02x}"] != 0)
            if (
                cp_t1["gbmst+0x14"] != 5
                or cp_t1["gbmst+0x16"] != 10
                or cp_ha["sgradoch02pendinglegitimacy+0x00"] != 0
                or ((cp_ha["0x03005254"] >> 6) & 7) != 0
                or cp_pb["sgradoch02pendinglegitimacy+0x00"] != 1
                or cp_cb["sgradoch02pendinglegitimacy+0x00"] != 0
                or ((cp_cb["0x03005254"] >> 6) & 7) != 0
                or ((cp_ok["0x03005254"] >> 6) & 7) != exp_onehot
                or ((cp_ok["0x03005252"] >> 3) & 1) != exp_shop
                or ((cp_ok["0x03005268"] >> 7) & 1) != 1
                or g_cnt != exp_green
                or r_cnt != exp_red
            ):
                raise M1VerificationError(f"CH-02 semantic assertion failed for branch {branch_name}")
            results[branch_name] = {
                "prep_cursor": [cp_t1["gbmst+0x14"], cp_t1["gbmst+0x16"]],
                "onehot": exp_onehot,
                "shop_open": exp_shop,
                "green_units": g_cnt,
                "red_units": r_cnt,
            }

        # 4. Live Natasha retirement (no Game Over) + choice -> Target Suspend -> Cold-boot Resume!
        ret_sus = td / "retire_sus.sav"
        _run_and_compare_scenario(
            gba_playtest, rom_path, resolver, m1_dir,
            "grado-m1-ch02-retire-suspend", sram_in=prep_sav, sram_out=ret_sus,
        )
        cp_rr = _run_and_compare_scenario(
            gba_playtest, rom_path, resolver, m1_dir,
            "grado-m1-ch02-retire-resume", sram_in=ret_sus,
        )["resumed_after_retire_and_choice"]
        if (
            cp_rr["gplayst+0x0e"] != 2
            or cp_rr["gplayst+0x10"] != 4
            or cp_rr["gplayst+0x08"] != 2000
            or ((cp_rr["0x03005254"] >> 6) & 3) != 1
            or ((cp_rr["0x03005259"] >> 7) & 1) != 1
            or (cp_rr["gunitarrayblue+0x9c"] & 0x4) != 0x4
        ):
            raise M1VerificationError("CH-02 live retirement + Target Suspend/Resume check failed")

        # 5. Target Suspend -> Cold-boot Resume -> Drus defeat -> Seize (14,1) -> EventScr_GradoCh02_Ending -> CH-03!
        seize_sus = td / "seize_sus.sav"
        _run_and_compare_scenario(
            gba_playtest, rom_path, resolver, m1_dir,
            "grado-m1-ch02-seize-ending-suspend", sram_in=prep_sav, sram_out=seize_sus,
        )
        cp_sz = _run_and_compare_scenario(
            gba_playtest, rom_path, resolver, m1_dir,
            "grado-m1-ch02-seize-ending-resume", sram_in=seize_sus,
        )
        sz_dais = cp_sz["t8_duessel_on_dais_before_seize"]
        sz_ch03_title = cp_sz["ch03_intro_grado_title"]
        sz_end = cp_sz["ch02_ending_cleared_to_ch03"]
        if (
            ((sz_dais["gunitarrayred+0x178"] >> 24) & 0xFF) != 0
            or sz_ch03_title["gplayst+0x0e"] != 3
            or (sz_ch03_title["0x0300525c"] & 0x70) != 0x70
            or sz_ch03_title["0x06005000"] != 0
            or not _is_valid_grado_title_fg_word(sz_ch03_title["0x06005110"])
            or not _is_valid_grado_title_fg_word(sz_ch03_title["0x06005130"])
            or not _is_valid_grado_title_fg_word(sz_ch03_title["0x0600519c"])
            or sz_end["gplayst+0x0e"] != 3
            or (sz_end["0x0300525c"] & 0x70) != 0x70
        ):
            raise M1VerificationError("CH-02 Seize victory / CH-03 title VRAM / EventScr_GradoCh02_Ending check failed")

    return {
        "status": "ok",
        "ch00_clear_to_ch02_prep_gold": 2000,
        "prep_reload_gold": 2000,
        "title_vram_matches_intro_and_savemenu": True,
        "retire_suspend_resume": {"turn": 4, "legitimacy": 1, "natasha_retired": 1},
        "seize_ending_next_chapter": 3,
        "branches": results,
    }


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Restoration of Grado M1 vertical-slice verifier (#329).")
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("check-maps", help="Verify CH00.mar and CH02.tmx walkability and landmarks.")
    sub.add_parser("check-roster", help="Verify Grado characters.json and #325 original portrait bindings.")
    sub.add_parser("check-native", help="Compile and run native C M1 vertical-slice contract suite.")
    p_emu = sub.add_parser(
        "check-ch02-emulator",
        help="Run live target-ROM CH-02 Prep + START-skip/held-A/cancel/3-way choice scenarios in libmGBA.",
    )
    p_emu.add_argument("--rom", required=True, type=Path)
    p_emu.add_argument("--elf", required=True, type=Path)
    sub.add_parser("check-all", help="Run all offline M1 map, roster, and native C vertical-slice checks.")

    args = parser.parse_args(argv)
    try:
        if args.cmd == "check-maps":
            out = check_map_walkability()
        elif args.cmd == "check-roster":
            out = check_roster_contract()
        elif args.cmd == "check-native":
            out = check_native_c_suite()
        elif args.cmd == "check-ch02-emulator":
            out = check_ch02_emulator(args.rom, args.elf)
        else:
            out = {
                "maps": check_map_walkability(),
                "roster": check_roster_contract(),
                "native_c_suite": check_native_c_suite(),
            }
    except M1VerificationError as err:
        print(f"ERROR: {err}", file=sys.stderr)
        return 1
    print(json.dumps(out, indent=2, sort_keys=True, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
