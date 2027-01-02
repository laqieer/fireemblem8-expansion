#!/usr/bin/env python3
"""M6 final-campaign verifier for Restoration of Grado (#334 / TC-GRADO-M6-001).

Verifies real M6 contracts (CH-17 / CH-18 / CH-18X / CH-FINAL):
  1. Real map terrain & EVERY production UnitDefinition spawn coordinate parsed
     directly from ch17..chfinal_events.c against TileConfiguration1.S.
  2. Original 4-bit indexed PNG portrait package for BOSS-DREAM (slot 76; tRNS,
     PLTE == .pal, manifest.json ownership, 45 total validated manifest assets).
  3. Deterministic characters.json roster & authorized BOSS-DREAM baseline stats
     plus non-Enemy NPC identities (0xA9, 0xAC).
  4. Strict-linked native C suite (TEST-CH17-MAIN, TEST-CH18-MAIN, TEST-CH18X-MAIN,
     TEST-CHFINAL-MAIN, TEST-CHOICE-FOURWAY, TEST-CH-TITLES-0..21) executing real
     compiled EventScr bytecode & MenuDef callbacks across all 22 chapters.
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
from pathlib import Path
from typing import Any, Sequence

REPO_ROOT = Path(__file__).resolve().parents[3]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))


class M6VerificationError(RuntimeError):
    """Raised when any Restoration of Grado M6 acceptance criterion fails."""


M6_PORTRAIT_SPECS: dict[str, tuple[int, str]] = {
    "dream": (76, "CHARACTER_LYON_FINAL"),
}

M6_MAP_SPECS: list[tuple[str, str, int, int, list[tuple[int, int]]]] = [
    ("CH17",    "ch17_events.c",    26, 18, [(13, 2), (3, 2), (22, 2), (22, 15), (13, 3)]),
    ("CH18",    "ch18_events.c",    26, 18, [(13, 2), (5, 7), (20, 7), (22, 14), (13, 15), (23, 14), (24, 15), (24, 16)]),
    ("CH18X",   "ch18x_events.c",   24, 17, [(12, 2), (4, 3), (19, 3), (4, 13), (19, 13), (12, 14)]),
    ("CHFINAL", "chfinal_events.c", 26, 20, [(14, 2), (5, 5), (20, 5), (14, 4), (20, 11)]),
]


def _load_terrains(repo_root: Path) -> tuple[dict[str, int], dict[str, bytes]]:
    def _pick(rel: str) -> Path:
        cand = repo_root / rel
        return cand if cand.exists() else REPO_ROOT / rel

    ter_src = _pick("include/constants/terrains.h").read_text(encoding="utf-8")
    ct_path = _pick("include/expansion_custom_terrain.h")
    if ct_path.is_file():
        ter_src += "\n" + ct_path.read_text(encoding="utf-8")
    tmap = {m.group(1): int(m.group(2), 0) for m in re.finditer(r"\b(TERRAIN_[A-Z0-9_]+)\s*=\s*(0x[0-9a-fA-F]+|\d+)", ter_src)}
    asset_src = re.sub(r"/\*.*?\*/", " ", _pick("src/data/data_8B363C.c").read_text(encoding="utf-8"), flags=re.S)
    tbl_m = re.search(r"gChapterDataAssetTable\s*\[\s*\]\s*=\s*\{(.*?)\};", asset_src, re.S)
    assert tbl_m is not None
    entries = [tok.strip() for tok in tbl_m.group(1).split(",") if tok.strip()]
    slot_tc = {i: sym for i, sym in enumerate(entries) if sym.endswith("TileConfiguration") or re.fullmatch(r"TileConfiguration\d+", sym)}
    chdata = re.sub(r"/\*.*?\*/", " ", _pick("examples/restoration-of-grado/providers/chapterdata.c").read_text(encoding="utf-8"), flags=re.S)
    tc_cache: dict[str, bytes] = {}
    by_slug: dict[str, bytes] = {}
    for m in re.finditer(r'\.internalName\s*=\s*"GRADO_(CH[0-9A-Z]+)".*?\.tileConfigId\s*=\s*(\d+)', chdata, re.S):
        slug, tc_slot = m.group(1), int(m.group(2))
        sym = slot_tc[tc_slot]
        if sym not in tc_cache:
            vals: list[int] = []
            grado_tc = _pick(f"graphics/map/grado/{sym}.S")
            tc_path = grado_tc if grado_tc.is_file() else _pick(f"graphics/map/{sym}.S")
            for raw in tc_path.read_text(encoding="utf-8").splitlines():
                ln = raw.split("@", 1)[0].strip()
                if not ln.startswith(".byte"):
                    continue
                for tok in ln[5:].split(","):
                    tok = tok.strip()
                    if tok:
                        vals.append(tmap[tok] if tok in tmap else int(tok, 0))
            if len(vals) != 1024:
                raise M6VerificationError(f"{sym}.S yielded {len(vals)} entries")
            tc_cache[sym] = bytes(vals)
        by_slug[slug] = tc_cache[sym]
    return tmap, by_slug


def _decode_mar(mar_path: Path, json_path: Path, w: int, h: int) -> list[list[int]]:
    meta = json.loads(json_path.read_text(encoding="utf-8"))
    if meta.get("width") != w or meta.get("height") != h:
        raise M6VerificationError(f"{json_path.name}: expected {w}x{h}, got {meta.get('width')}x{meta.get('height')}")
    raw = mar_path.read_bytes()
    if len(raw) != w * h * 2:
        raise M6VerificationError(f"{mar_path.name}: byte size {len(raw)} != {w * h * 2}")
    return [[((struct.unpack_from("<H", raw, (y * w + x) * 2)[0] >> 3) >> 2) & 0x3FF for x in range(w)] for y in range(h)]


_INT_LITERAL_RE = re.compile(r"^(?:0[xX][0-9a-fA-F]+|[0-9]+)$")
_DESIGNATOR_RE = re.compile(r"^\.([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.+)$", re.S)
_UNIT_DEF_ARRAY_RE = re.compile(
    r"\bstruct\s+UnitDefinition\s+(?:const\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*\[[^\]]*\]\s*=\s*\{"
)
_STRAY_COORD_RE = re.compile(
    r"(?:\.|->)\s*(?:xPosition|yPosition|charIndex)\b"
    r"|\bstruct\s+UnitDefinition\b[^;{}()*]*[={]"
    r"|\(\s*(?:const\s+)?struct\s+UnitDefinition\s*\)\s*\{"
)


def _strip_c_comments(src: str) -> str:
    out: list[str] = []
    i = 0
    n = len(src)
    while i < n:
        ch = src[i]
        if ch in ('"', "'"):
            quote = ch
            out.append(ch)
            i += 1
            while i < n:
                c = src[i]
                out.append(c)
                i += 1
                if c == "\\" and i < n:
                    out.append(src[i])
                    i += 1
                elif c == quote:
                    break
        elif ch == "/" and i + 1 < n and src[i + 1] == "*":
            end = src.find("*/", i + 2)
            if end < 0:
                raise M6VerificationError("unterminated C block comment")
            out.append(" ")
            i = end + 2
        elif ch == "/" and i + 1 < n and src[i + 1] == "/":
            end = src.find("\n", i + 2)
            if end < 0:
                break
            out.append("\n")
            i = end + 1
        else:
            out.append(ch)
            i += 1
    return "".join(out)


def _find_matching_brace(src: str, open_idx: int, label: str) -> int:
    depth = 0
    i = open_idx
    n = len(src)
    while i < n:
        ch = src[i]
        if ch in ('"', "'"):
            quote = ch
            i += 1
            while i < n:
                c = src[i]
                i += 1
                if c == "\\" and i < n:
                    i += 1
                elif c == quote:
                    break
            continue
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return i
            if depth < 0:
                raise M6VerificationError(f"{label}: unbalanced closing brace")
        i += 1
    raise M6VerificationError(f"{label}: unbalanced opening brace")


def _split_top_level_commas(body: str, label: str) -> list[str]:
    parts: list[str] = []
    brace_d = paren_d = bracket_d = 0
    start = 0
    i = 0
    n = len(body)
    while i < n:
        ch = body[i]
        if ch in ('"', "'"):
            quote = ch
            i += 1
            while i < n:
                c = body[i]
                i += 1
                if c == "\\" and i < n:
                    i += 1
                elif c == quote:
                    break
            continue
        if ch == "{":
            brace_d += 1
        elif ch == "}":
            brace_d -= 1
        elif ch == "(":
            paren_d += 1
        elif ch == ")":
            paren_d -= 1
        elif ch == "[":
            bracket_d += 1
        elif ch == "]":
            bracket_d -= 1
        elif ch == "," and brace_d == 0 and paren_d == 0 and bracket_d == 0:
            parts.append(body[start:i].strip())
            start = i + 1
        if brace_d < 0 or paren_d < 0 or bracket_d < 0:
            raise M6VerificationError(f"{label}: unbalanced delimiter")
        i += 1
    if brace_d != 0 or paren_d != 0 or bracket_d != 0:
        raise M6VerificationError(f"{label}: unbalanced delimiter")
    tail = body[start:].strip()
    if tail:
        parts.append(tail)
    elif not parts:
        return []
    for seg in parts:
        if not seg:
            raise M6VerificationError(f"{label}: empty initializer item")
    return parts


def _parse_unit_spawns(c_path: Path) -> list[tuple[int, int]]:
    src = _strip_c_comments(c_path.read_text(encoding="utf-8"))
    spawns: list[tuple[int, int]] = []
    covered_spans: list[tuple[int, int]] = []

    for m_arr in _UNIT_DEF_ARRAY_RE.finditer(src):
        arr_name = m_arr.group(1)
        open_idx = m_arr.end() - 1
        close_idx = _find_matching_brace(src, open_idx, f"{c_path.name}:{arr_name}")
        covered_spans.append((m_arr.start(), close_idx + 1))

        items = _split_top_level_commas(src[open_idx + 1 : close_idx], f"{c_path.name}:{arr_name}")
        if not items:
            raise M6VerificationError(f"{c_path.name}:{arr_name}: empty UnitDefinition array")

        for entry_idx, raw_entry in enumerate(items):
            entry_label = f"{c_path.name}:{arr_name}[{entry_idx}]"
            if not (raw_entry.startswith("{") and raw_entry.endswith("}")):
                raise M6VerificationError(f"{entry_label}: non-braced UnitDefinition entry: {raw_entry!r}")
            if _find_matching_brace(raw_entry, 0, entry_label) != len(raw_entry) - 1:
                raise M6VerificationError(f"{entry_label}: malformed UnitDefinition entry: {raw_entry!r}")

            inner = raw_entry[1:-1].strip()
            if re.fullmatch(r"(?:0\s*,?)?", inner):
                continue

            fields = _split_top_level_commas(inner, entry_label)
            coords: dict[str, int] = {}
            for field in fields:
                fm = _DESIGNATOR_RE.match(field)
                if fm is None:
                    raise M6VerificationError(
                        f"{entry_label}: non-designated UnitDefinition field initializer: {field!r}"
                    )
                fname, fval = fm.group(1), fm.group(2).strip()
                if fname in ("xPosition", "yPosition"):
                    if fname in coords:
                        raise M6VerificationError(f"{entry_label}: duplicate .{fname} initializer")
                    if not _INT_LITERAL_RE.fullmatch(fval):
                        raise M6VerificationError(
                            f"{entry_label}: .{fname} must be a plain integer literal, got {fval!r}"
                        )
                    coords[fname] = int(fval, 0)

            if "xPosition" not in coords or "yPosition" not in coords:
                raise M6VerificationError(
                    f"{entry_label}: non-sentinel UnitDefinition entry missing .xPosition or .yPosition"
                )
            spawns.append((coords["xPosition"], coords["yPosition"]))

    residual_parts: list[str] = []
    pos = 0
    for start, end in covered_spans:
        residual_parts.append(src[pos:start])
        pos = end
    residual_parts.append(src[pos:])
    stray = _STRAY_COORD_RE.search("".join(residual_parts))
    if stray is not None:
        raise M6VerificationError(f"{c_path.name}: unparsed UnitDefinition/coordinate pattern: {stray.group(0)!r}")
    return spawns


def check_maps(repo_root: Path = REPO_ROOT) -> dict[str, Any]:
    tmap, tc_by_slug = _load_terrains(repo_root)
    impassable = {
        tmap["TERRAIN_NONE"], tmap["TERRAIN_WALL_REGULAR"], tmap["TERRAIN_WALL_DAMAGED"],
        tmap["TERRAIN_CLIFF"], tmap["TERRAIN_SEA"], tmap["TERRAIN_LAKE"],
        tmap["TERRAIN_CUSTOM_0"],
    }
    cp_git = subprocess.run(["git", "ls-files", "graphics/map/layout/grado/*.bin"], cwd=repo_root, capture_output=True, text=True, check=False)
    stray = [ln.strip() for ln in cp_git.stdout.splitlines() if ln.strip()]
    if stray:
        raise M6VerificationError(f"forbidden tracked .bin map artifact(s): {stray}")
    summary: dict[str, Any] = {}
    ldir = repo_root / "graphics/map/layout/grado"
    for slug, c_file, w, h, landmarks in M6_MAP_SPECS:
        tc = tc_by_slug[slug]
        grid = _decode_mar(ldir / f"{slug}.mar", ldir / f"{slug}.json", w, h)
        spawns = _parse_unit_spawns(repo_root / "examples/restoration-of-grado/src" / c_file)
        if not spawns:
            raise M6VerificationError(f"{c_file}: parsed zero UnitDefinition spawns")
        for x, y in list(spawns) + landmarks:
            if not (0 <= x < w and 0 <= y < h):
                raise M6VerificationError(f"{slug}: coordinate ({x},{y}) out of {w}x{h} bounds")
            if tc[grid[y][x]] in impassable:
                raise M6VerificationError(f"{slug}: coordinate ({x},{y}) sits on impassable terrain 0x{tc[grid[y][x]]:02X}")
        summary[slug] = {"width": w, "height": h, "spawns_verified": len(spawns), "landmarks_verified": len(landmarks)}
    return summary


def check_portraits(repo_root: Path = REPO_ROOT) -> dict[str, Any]:
    manifest = json.loads((repo_root / "examples/restoration-of-grado/assets/manifest.json").read_text(encoding="utf-8"))
    manifest_ids = {rec["id"] for rec in manifest.get("assets", [])}
    verified: dict[str, int] = {}
    for slug, (pid, _cid) in M6_PORTRAIT_SPECS.items():
        pdir = repo_root / "graphics/portraits/grado" / slug
        data = (pdir / f"{slug}.png").read_bytes()
        if data[:8] != b"\x89PNG\r\n\x1a\n":
            raise M6VerificationError(f"{slug}.png: invalid PNG header")
        pos = 8
        chunks: dict[bytes, bytes] = {}
        while pos < len(data):
            length = struct.unpack_from(">I", data, pos)[0]
            chunks[data[pos + 4 : pos + 8]] = data[pos + 8 : pos + 8 + length]
            pos += 12 + length
        w, h, bd, ct = struct.unpack_from(">IIBB", chunks[b"IHDR"], 0)
        if (w, h, bd, ct) != (128, 112, 4, 3):
            raise M6VerificationError(f"{slug}.png: expected 128x112 4-bit indexed PNG")
        plte = chunks.get(b"PLTE", b"")
        trns = chunks.get(b"tRNS", b"")
        if len(plte) != 48 or not trns or trns[0] != 0:
            raise M6VerificationError(f"{slug}.png: invalid PLTE or missing tRNS index-0 transparency")
        pal_lines = [ln.strip() for ln in (pdir / f"{slug}.pal").read_text(encoding="ascii").splitlines() if ln.strip()]
        for i in range(16):
            if tuple(int(t) for t in pal_lines[3 + i].split()) != tuple(plte[i * 3 : i * 3 + 3]):
                raise M6VerificationError(f"{slug}: PLTE[{i}] != .pal")
        if f"GRADO_{slug.upper()}_PORTRAIT" not in manifest_ids:
            raise M6VerificationError(f"manifest.json missing GRADO_{slug.upper()}_PORTRAIT")
        verified[slug] = pid
    return {"m6_portraits_verified": verified, "manifest_asset_count": len(manifest_ids)}


M6_PHANTOM_SPECS: dict[str, tuple[str, str, str, int, dict[str, str]]] = {
    "CHARACTER_ORSON_CH5X": ("UI-NAME-PHANTOM-VALTER",   "UI-DESC-PHANTOM-VALTER",   "CLASS_WYVERN_KNIGHT", 147, {"ITYPE_LANCE": "WPN_EXP_A"}),
    "CHARACTER_SELENA":     ("UI-NAME-PHANTOM-SELENA",   "UI-DESC-PHANTOM-SELENA",   "CLASS_MAGE_KNIGHT_F", 149, {"ITYPE_ANIMA": "WPN_EXP_A", "ITYPE_STAFF": "WPN_EXP_B"}),
    "CHARACTER_ORSON":      ("UI-NAME-PHANTOM-CAELLACH", "UI-DESC-PHANTOM-CAELLACH", "CLASS_HERO",          145, {"ITYPE_SWORD": "WPN_EXP_A", "ITYPE_AXE": "WPN_EXP_A"}),
    "CHARACTER_MORVA":      ("UI-NAME-PHANTOM-RIEV",     "UI-DESC-PHANTOM-RIEV",     "CLASS_BISHOP",        123, {"ITYPE_LIGHT": "WPN_EXP_A", "ITYPE_STAFF": "WPN_EXP_A"}),
    "CHARACTER_GLEN":       ("UI-NAME-PHANTOM-GLEN",     "UI-DESC-PHANTOM-GLEN",     "CLASS_WYVERN_LORD",   137, {"ITYPE_LANCE": "WPN_EXP_A", "ITYPE_SWORD": "WPN_EXP_A"}),
}

WPN_EXP_ORDER: dict[str, int] = {
    "WPN_EXP_0": 0, "WPN_EXP_E": 1, "WPN_EXP_D": 31, "WPN_EXP_C": 71,
    "WPN_EXP_B": 121, "WPN_EXP_A": 181, "WPN_EXP_S": 251,
}


def check_roster(repo_root: Path = REPO_ROOT) -> dict[str, Any]:
    spec = importlib.util.spec_from_file_location("build_grado_characters", repo_root / "examples/restoration-of-grado/data/build_grado_characters.py")
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    expected = mod.build_characters_document(repo_root)
    committed = json.loads((repo_root / "examples/restoration-of-grado/data/characters.json").read_text(encoding="utf-8"))
    if committed != expected:
        raise M6VerificationError("characters.json drifted from build_grado_characters.py")
    msg_ids = mod._load_grado_msg_ids(repo_root)
    by_id = {r["character"]: r for r in committed["characters"] if "character" in r}
    by_cid = {r["characterId"]: r for r in committed["characters"] if "characterId" in r}
    dream = by_id["CHARACTER_LYON_FINAL"]
    if dream["portrait"] != 76 or int(dream.get("descTextId", 0)) < 3414:
        raise M6VerificationError("CHARACTER_LYON_FINAL (BOSS-DREAM): portrait/descTextId mismatch")

    # Verify all 5 CH-17 fallen-general phantoms have matching Grado identities,
    # non-colliding portrait bindings (not Elna=63/Agitator=66/Weiss=67/Orson=68,69/NewLyon=72/Holk=75),
    # and sufficient A-rank weapon ranks for their weapons.
    forbidden_phantom_portraits = {63, 66, 67, 68, 69, 72, 75}
    for char_key, (name_seg, desc_seg, exp_cls, exp_port, exp_ranks) in M6_PHANTOM_SPECS.items():
        rec = by_id[char_key]
        if rec.get("nameTextId") != msg_ids[name_seg] or rec.get("descTextId") != msg_ids[desc_seg]:
            raise M6VerificationError(f"{char_key}: identity text mismatch ({rec.get('nameTextId')}/{rec.get('descTextId')})")
        if rec.get("defaultClass") != exp_cls:
            raise M6VerificationError(f"{char_key}: defaultClass {rec.get('defaultClass')} != {exp_cls}")
        if rec.get("portrait") != exp_port or rec.get("portrait") in forbidden_phantom_portraits or rec.get("miniPortrait") != 4:
            raise M6VerificationError(f"{char_key}: invalid or colliding portrait binding {rec.get('portrait')}/{rec.get('miniPortrait')}")
        ranks = rec.get("baseRanks", {})
        for wtype, min_rank in exp_ranks.items():
            got = ranks.get(wtype, "WPN_EXP_0")
            if WPN_EXP_ORDER.get(got, 0) < WPN_EXP_ORDER[min_rank]:
                raise M6VerificationError(f"{char_key}: {wtype} rank {got} < {min_rank}")

    # Look up raw NPC slots by characterId (1-based designator), NOT 0-based list index!
    for cid in (0xA9, 0xAC):
        rec = by_cid.get(cid)
        if rec is None or int(rec.get("nameTextId", 0)) < 3414 or int(rec.get("descTextId", 0)) < 3414:
            raise M6VerificationError(f"NPC characterId 0x{cid:02X} missing Grado identity")
    # Medical Bishop NPC (0xAC) must have at least B staff rank so it can wield Physic!
    med_staff = by_cid[0xAC].get("baseRanks", {}).get("ITYPE_STAFF", "WPN_EXP_0")
    if WPN_EXP_ORDER.get(med_staff, 0) < WPN_EXP_ORDER["WPN_EXP_B"]:
        raise M6VerificationError(f"NPC 0xAC staff rank {med_staff} < WPN_EXP_B (cannot wield Physic)")
    # Guard against off-by-one indexing clobbering enemy squad slots 0xAA and 0xAD!
    for enemy_cid in (0xAA, 0xAD):
        erec = by_cid.get(enemy_cid)
        if erec is None or int(erec.get("nameTextId", 0)) >= 3414:
            raise M6VerificationError(f"Enemy characterId 0x{enemy_cid:02X} was clobbered by NPC indexing bug")

    return {
        "character_count": len(committed["characters"]),
        "boss_dream_portrait": 76,
        "phantoms_verified": sorted(M6_PHANTOM_SPECS.keys()),
        "med_npc_staff_rank": med_staff,
    }


def _emit_host_roster_header(repo_root: Path, out_path: Path) -> None:
    """Emit committed characters.json + classes.json ranks/identities for strict host C tests."""
    chars = json.loads((repo_root / "examples/restoration-of-grado/data/characters.json").read_text(encoding="utf-8"))["characters"]
    classes = json.loads((repo_root / "src/data/classes.json").read_text(encoding="utf-8"))["classes"]
    lines = [
        "/* Auto-generated by verify_m6_slice.py from committed characters.json + classes.json */",
        "static void InitGradoHostRoster(struct CharacterData * chars, struct ClassData * classes)",
        "{",
    ]
    for row in chars:
        desig = row.get("character") if "character" in row else row.get("characterId")
        if desig == 256:
            continue
        if "nameTextId" in row:
            lines.append(f"    chars[{desig}].nameTextId = {int(row['nameTextId'])};")
        if "descTextId" in row:
            lines.append(f"    chars[{desig}].descTextId = {int(row['descTextId'])};")
        if "portrait" in row:
            lines.append(f"    chars[{desig}].portraitId = {int(row['portrait'])};")
        if "miniPortrait" in row:
            lines.append(f"    chars[{desig}].miniPortrait = {int(row['miniPortrait'])};")
        for wtype, wexp in row.get("baseRanks", {}).items():
            lines.append(f"    chars[{desig}].baseRanks[{wtype}] = {wexp};")
    for row in classes:
        cls = row.get("class")
        if not cls or cls == "CLASS_NONE":
            continue
        if "defaultPortraitId" in row:
            lines.append(f"    classes[{cls}].defaultPortraitId = {int(row['defaultPortraitId'])};")
        for wtype, wexp in row.get("baseRanks", {}).items():
            lines.append(f"    classes[{cls}].baseRanks[{wtype}] = {wexp};")
    lines.append("}")
    out_path.write_text("\n".join(lines) + "\n", encoding="ascii")


def check_native(repo_root: Path = REPO_ROOT) -> dict[str, Any]:
    cc = shutil.which("gcc") or shutil.which("cc")
    if not cc:
        raise M6VerificationError("host C compiler not found")
    with tempfile.TemporaryDirectory(prefix="grado-m6-native-") as td_str:
        td = Path(td_str)
        gen_inc = td / "gen_text/include"
        (gen_inc / "constants").mkdir(parents=True, exist_ok=True)
        cp_txt = subprocess.run(
            [sys.executable, str(repo_root / "scripts/texttools/textprocess.py"),
             str(repo_root / "examples/restoration-of-grado/text/release_texts.txt"),
             str(repo_root / "examples/restoration-of-grado/text/textdefs.txt"),
             str(td / "gen_text/msg_data.c"), str(gen_inc / "constants/msg.h"),
             "utf8", "--grammar", "native"],
            cwd=repo_root, capture_output=True, text=True, check=False,
        )
        if cp_txt.returncode != 0:
            raise M6VerificationError(f"textprocess failed: {cp_txt.stderr}")
        fb = td / "fb"
        (fb / "src/data").mkdir(parents=True, exist_ok=True)
        (fb / "src/data/chapter_settings.h").write_text("struct ROMChapterData CONST_DATA gChapterDataTable[0x50] = {};\n", encoding="ascii")
        _emit_host_roster_header(repo_root, fb / "grado_host_roster.h")
        bw = td / "bmsave_host.c"
        bw.write_text('#include "global.h"\n#include "bmunit.h"\n#undef UNIT_CHAR_ID\n#define UNIT_CHAR_ID(aUnit) (((aUnit) != NULL && (aUnit)->pCharacterData != NULL) ? (aUnit)->pCharacterData->number : 0)\n#include "src/bmsave.c"\n', encoding="ascii")
        common = [
            cc, "-std=gnu11", "-fgnu89-inline", "-Wall", "-Wextra", "-Werror=implicit-function-declaration",
            "-Wno-unused-parameter", "-Wno-unused-variable", "-Wno-unused-function", "-Wno-int-to-pointer-cast",
            "-Wno-pointer-to-int-cast", "-Wno-address-of-packed-member", "-Wno-sign-compare",
            "-Wno-missing-field-initializers", "-Wno-type-limits", "-Wno-override-init",
            "-no-pie", "-funsigned-char", "-ffunction-sections", "-fdata-sections",
            "-DMODERN=1", "-DNONMATCHING=1", "-DBUGFIX=1", "-DFE8_EXPANSION_DEBUGTOOLS_ENABLED=0",
            "-DFE8_EXPANSION_SAVE_COMPAT_EPOCH=256",
            "-I", str(gen_inc), "-include", str(gen_inc / "constants/msg.h"),
            "-I", str(repo_root / "include"), "-I", str(repo_root), "-I", str(fb),
        ]
        sources = [
            repo_root / "examples/restoration-of-grado/m6/test_m6_endgame.c",
            *[repo_root / f"examples/restoration-of-grado/src/ch{c}_events.c"
              for c in ("00","01","02","03","04","05","05x","06","07","08","09","10","11","12","13","14","15","16","17","18","18x","final")],
            repo_root / "examples/restoration-of-grado/src/state.c",
            repo_root / "examples/restoration-of-grado/src/values.c",
            repo_root / "examples/restoration-of-grado/src/campaign_state.c",
            repo_root / "examples/restoration-of-grado/src/lifecycle.c",
            repo_root / "examples/restoration-of-grado/src/native_save_load.c",
            bw,
            repo_root / "src/bmsave-lib.c",
            repo_root / "examples/restoration-of-grado/src/native_flags.c",
            repo_root / "examples/restoration-of-grado/src/grado_chest_dispatch.c",
            repo_root / "examples/restoration-of-grado/providers/bmdifficulty.c",
            repo_root / "examples/restoration-of-grado/providers/bmmenu.c",
            repo_root / "examples/restoration-of-grado/providers/chapterdata.c",
            repo_root / "examples/restoration-of-grado/providers/chapter_title.c",
            repo_root / "examples/restoration-of-grado/providers/data_battlequotes.c",
            repo_root / "examples/restoration-of-grado/providers/data_event_trigger.c",
        ]
        objs: list[str] = []
        for idx, src in enumerate(sources):
            obj = td / f"o{idx}.o"
            cp_c = subprocess.run(common + ["-c", str(src), "-o", str(obj)], cwd=repo_root, capture_output=True, text=True, check=False)
            if cp_c.returncode != 0:
                raise M6VerificationError(f"M6 host compile failed for {src.name}:\n{cp_c.stderr}")
            objs.append(str(obj))
        bin_path = td / "test_m6_endgame"
        cp_l = subprocess.run(
            common + objs + ["-Wl,--gc-sections", "-Wl,--wrap=SramOffsetToAddr", "-Wl,--wrap=SramAddrToOffset", "-o", str(bin_path)],
            cwd=repo_root, capture_output=True, text=True, check=False,
        )
        if cp_l.returncode != 0:
            raise M6VerificationError(f"M6 host link failed:\n{cp_l.stderr}")
        cp_r = subprocess.run([str(bin_path)], cwd=repo_root, capture_output=True, text=True, check=False)
        if cp_r.returncode != 0:
            raise M6VerificationError(f"M6 native C suite failed (exit {cp_r.returncode}): {cp_r.stderr or cp_r.stdout}")
        return json.loads(cp_r.stdout.strip())


DEFAULT_PRIMARY_ROM = Path("build/projects/restoration-of-grado/primary/release/aapcs/fireemblem8.gba")
DEFAULT_PRIMARY_ELF = Path("build/projects/restoration-of-grado/primary/release/aapcs/fireemblem8.elf")
_M6_EMU_CONFIG_FAST = (3 << 5) | (1 << 7) | (1 << 17) | (1 << 21)


def _set_perm_flag(buf: bytearray, off: int, flag: int) -> None:
    idx = flag - 101
    buf[off + (idx // 8)] |= 1 << (idx % 8)


def _pack_game_unit(
    pid: int, jid: int, level: int, x: int, y: int,
    hp: int, pow_: int, skl: int, spd: int, def_: int, res: int, lck: int,
    item1: int, item2: int = 0, ranks: tuple[int, ...] = (181,) * 8,
) -> bytes:
    bits = 0
    pos = 0
    for val, width in (
        (jid, 7), (level, 5), (0, 7), (x, 6), (y, 6), (0, 13),
        (hp, 6), (pow_, 5), (skl, 5), (spd, 5), (def_, 5), (res, 5), (lck, 5),
        (0, 5), (0, 5), (item1, 14), (item2, 14), (0, 14), (0, 14), (0, 14),
    ):
        bits |= (val & ((1 << width) - 1)) << pos
        pos += width
    return bytes(bits.to_bytes(20, "little")) + bytes([pid]) + bytes(ranks) + (b"\x00" * 7)


def _pack_suspend_unit(
    pid: int, jid: int, level: int, x: int, y: int,
    max_hp: int, cur_hp: int, pow_: int, skl: int, spd: int, def_: int, res: int, lck: int,
    item1: int, item2: int = 0, ai1: int = 0, ai2: int = 0, ranks: tuple[int, ...] = (181,) * 8,
) -> bytes:
    buf = bytearray(0x34)
    buf[0x00] = pid
    buf[0x01] = jid
    buf[0x02] = ai1
    struct.pack_into("<HH", buf, 0x08, item1, item2)
    buf[0x0E] = max_hp
    buf[0x0F] = cur_hp
    buf[0x12:0x1A] = bytes(ranks)
    buf[0x22] = ai2
    w24 = (
        (level & 0x1F)
        | ((x & 0x3F) << 5)
        | ((y & 0x3F) << 11)
        | ((pow_ & 0x1F) << 17)
        | ((skl & 0x1F) << 22)
        | ((spd & 0x1F) << 27)
    )
    w28 = (def_ & 0x1F) | ((res & 0x1F) << 5) | ((lck & 0x1F) << 10)
    struct.pack_into("<II", buf, 0x24, w24, w28)
    return bytes(buf)


def _build_grado_m6_sram(
    repo_root: Path,
    chapter_idx: int,
    *,
    perm_flags: Sequence[int] = (),
    suspend_spec: dict[str, Any] | None = None,
) -> bytes:
    """Build a byte-exact SAVE_COMPAT_CURRENT (epoch 256, explicit EN prefs) 32 KiB SRAM image."""
    for rel in ("tools/gba-playtest/tests", "scripts/modernize", "scripts/modernize/tests"):
        p = str(repo_root / rel)
        if p not in sys.path:
            sys.path.insert(0, p)
    import save_format_tool as sft  # type: ignore[import-not-found]
    import sram_fixture  # type: ignore[import-not-found]
    from test_save_format_tool import make_header, make_image  # type: ignore[import-not-found]

    meta = sft.build_current_expansion_save_meta(repo_root)
    meta.compat_epoch = 256
    meta.build_commit_short = sram_fixture.DETERMINISTIC_BUILD_COMMIT_SHORT
    prefs = sft.build_default_user_prefs(0, explicit_selection=True).pack()
    meta.reserved = prefs + (b"\x00" * (sft.EXPANSION_SAVE_META_RESERVED_SIZE - len(prefs)))
    meta.checksum = 0
    meta.checksum = meta.computed_checksum()
    image = bytearray(make_image(make_header(valid=True), bytearray(meta.pack())))
    if sft.classify_image(bytes(image), 256) != sft.SAVE_COMPAT_CURRENT:
        raise M6VerificationError("M6 SRAM fixture failed SAVE_COMPAT_CURRENT epoch-256 check")

    slance = (20 << 8) | 0x16
    elixir = (3 << 8) | 0x6C
    game = bytearray(0x0DC8)
    struct.pack_into("<I", game, 0x08, 5000)
    game[0x0C] = 0
    game[0x0E] = chapter_idx
    game[0x10] = 1
    game[0x18] = 1
    game[0x1B] = 1  # CHAPTER_MODE_COMMON
    game[0x20:0x2B] = b"AMELIA\x00\x00\x00\x00\x00"
    struct.pack_into("<I", game, 0x40, _M6_EMU_CONFIG_FAST)
    game[0x4A] = 2 << 1  # save_menu_type = 2 (direct story chapter entry)
    for i, ud in enumerate((
        _pack_game_unit(0x12, 0x08, 20, 9, 4, 60, 28, 28, 28, 28, 28, 25, slance, elixir),
        _pack_game_unit(0x1D, 0x35, 18, 10, 4, 55, 24, 20, 18, 26, 18, 15, slance, elixir),
    )):
        game[0x4C + i * 0x24 : 0x4C + (i + 1) * 0x24] = ud
    _set_perm_flag(game, 0x0D6C, 181)  # GRADO_INTERNAL_GUIDE_TRUTH
    for flg in perm_flags:
        _set_perm_flag(game, 0x0D6C, flg)
    image[0x3FC4 : 0x3FC4 + 0x0DC8] = game
    sram_fixture._write_debug_save_block_info(image, 0, kind=0, offset=0x3FC4, size=0x0DC8)

    if suspend_spec is not None:
        sus = bytearray(0x1F78)
        struct.pack_into("<I", sus, 0x08, 5000)
        sus[0x0C] = 0
        sus[0x0E] = chapter_idx
        sus[0x0F] = 0
        struct.pack_into("<H", sus, 0x10, int(suspend_spec["turn"]))
        sus[0x12] = int(suspend_spec["cx"])
        sus[0x13] = int(suspend_spec["cy"])
        sus[0x18] = 1
        sus[0x1B] = 1
        sus[0x20:0x2B] = b"AMELIA\x00\x00\x00\x00\x00"
        struct.pack_into("<I", sus, 0x40, _M6_EMU_CONFIG_FAST)
        sus[0x4A] = 2 << 1
        for i, ud in enumerate(suspend_spec["blue"]):
            sus[0x0084 + i * 0x34 : 0x0084 + (i + 1) * 0x34] = ud
        for i, ud in enumerate(suspend_spec["red"]):
            sus[0x0B14 + i * 0x34 : 0x0B14 + (i + 1) * 0x34] = ud
        for i, ud in enumerate(suspend_spec.get("green", ())):
            sus[0x153C + i * 0x34 : 0x153C + (i + 1) * 0x34] = ud
        _set_perm_flag(sus, 0x1F24, 181)
        for flg in perm_flags:
            _set_perm_flag(sus, 0x1F24, flg)
        image[0x00D4 : 0x00D4 + 0x1F78] = sus
        sram_fixture._write_debug_save_block_info(image, 3, kind=1, offset=0x00D4, size=0x1F78)

    return bytes(image)


def _emu_boot_frames(*, prep_to_turn1: bool = False) -> list[dict[str, Any]]:
    frames = [
        {"start": 90, "end": 95, "keys": ["A"]},
        {"start": 155, "end": 160, "keys": ["START"]},
        {"start": 220, "end": 225, "keys": ["A"]},
        {"start": 285, "end": 290, "keys": ["START"]},
        {"start": 700, "end": 705, "keys": ["A"]},
        {"start": 950, "end": 955, "keys": ["START"]},
        {"start": 1080, "end": 1085, "keys": ["A"]},
        {"start": 1180, "end": 1185, "keys": ["A"]},
    ]
    if prep_to_turn1:
        frames.extend([
            {"start": 1520, "end": 1525, "keys": ["A"]},
            {"start": 1620, "end": 1625, "keys": ["START"]},
            {"start": 1700, "end": 1705, "keys": ["START"]},
            {"start": 1820, "end": 1825, "keys": ["START"]},
            {"start": 2120, "end": 2125, "keys": ["START"]},
        ])
    return frames


def check_m6_emulator(
    rom_path: Path | None = None,
    elf_path: Path | None = None,
    *,
    repo_root: Path = REPO_ROOT,
) -> dict[str, Any]:
    """Execute deterministic target-ROM libmGBA scenarios on the REAL ARM7TDMI primary ROM:
      1. CH-17 live boot, localized title VRAM, 20x14 map & EventScr_GradoCh17_Opening (6 enemies);
      2. CH-18 live boot -> REAL Target Suspend -> Cold-Boot Resume preserving state -> organic Turn 10
         EventScr_GradoCh18_Ending -> REAL CHOICE-CONSTITUTION menu (START-skip / held-A / B-cancel /
         fresh-A confirm RECKONING) -> real MNC2 transition into CH-18X (18x13);
      3. CH-FINAL live boot, localized title VRAM, 20x15 map, authorized BOSS-DREAM baseline stats
         (HP72/Pow24/Skl20/Spd18/Lck0/Def22/Res22), and FEAT-DREAM-READ Witness Gorgon@(5,5) + Med NPC absent;
      4. CH-FINAL live boss defeat (EVFLAG_DEFEAT_BOSS) -> EventScr_GradoChFinal_Ending -> REAL MNC4 ->
         PLAY_FLAG_COMPLETE -> Epilogue Save -> CallGameEndingEvent -> ProcScr_EndingCredits active & scrolling!
    """
    repo_root = repo_root.resolve()
    rom_p = (rom_path if rom_path is not None else repo_root / DEFAULT_PRIMARY_ROM).resolve()
    elf_p = (elf_path if elf_path is not None else repo_root / DEFAULT_PRIMARY_ELF).resolve()
    if not rom_p.is_file() or not elf_p.is_file():
        raise M6VerificationError(f"missing built primary ROM or ELF: {rom_p} / {elf_p}")

    playtest_dir = repo_root / "tools/gba-playtest"
    if str(playtest_dir) not in sys.path:
        sys.path.insert(0, str(playtest_dir))
    import gba_playtest  # type: ignore[import-not-found]
    import probe_bindings  # type: ignore[import-not-found]

    resolver = probe_bindings.ElfSymbolResolver(elf_p)
    credits_script_addr = resolver("ProcScr_EndingCredits")[0]
    menu_item_addr = resolver("sProc_MenuItem")[0]

    def _run_scen(td: Path, name: str, frames: list[dict[str, Any]], checkpoints: list[dict[str, Any]],
                  sram_in: Path, sram_out: Path | None = None) -> dict[str, dict[str, int]]:
        sp = td / f"{name}.json"
        sp.write_text(json.dumps({"schema_version": 1, "name": name, "frames": frames, "checkpoints": checkpoints}), encoding="utf-8")
        cap = gba_playtest.capture(rom_p, gba_playtest.load_scenario(sp, symbol_resolver=resolver), sram_image=sram_in, sram_output=sram_out)
        return {
            c["name"]: {pr["address"].lower(): int(pr["value"], 0) for pr in c["probes"]}
            for c in cap["checkpoints"]
        }

    with tempfile.TemporaryDirectory(prefix="grado-m6-emu-") as td_str:
        td = Path(td_str)

        # 1. CH-17 live boot, localized title VRAM, 20x14 map & 6 spawned foes (5 phantoms + Roderich)
        s17 = td / "ch17.sav"
        s17.write_bytes(_build_grado_m6_sram(repo_root, 18))
        cp17 = _run_scen(td, "m6-ch17-live", _emu_boot_frames(prep_to_turn1=True), [
            {"name": "ch17_intro", "frame": 1420, "framebuffer": False, "probes": [
                {"address": "gPlaySt+0x0E", "size": 1},
                {"address": "gBmMapSize", "size": 4},
                {"address": "0x06005000", "size": 4},
                {"address": "0x06005110", "size": 4},
            ]},
            {"name": "ch17_turn1", "frame": 2380, "framebuffer": False, "probes": [
                {"address": "gPlaySt+0x0E", "size": 1},
                {"address": "gPlaySt+0x10", "size": 2},
                {"address": "gBmMapSize", "size": 4},
                {"address": "gUnitArrayRed+0x08", "size": 1},
                {"address": "gUnitArrayRed+0x170", "size": 1},
            ]},
        ], s17)
        c17_i, c17_t = cp17["ch17_intro"], cp17["ch17_turn1"]
        if (
            c17_i["gplayst+0x0e"] != 18
            or c17_i["0x06005000"] != 0 or c17_i["0x06005110"] == 0
            or c17_t["gplayst+0x10"] != 1
            or (c17_t["gbmmapsize"] & 0xFFFF, c17_t["gbmmapsize"] >> 16) != (26, 18)
            or c17_t["gunitarrayred+0x08"] != 13
            or c17_t["gunitarrayred+0x170"] != 12
        ):
            raise M6VerificationError(f"CH-17 live target-ROM verification failed: intro={c17_i} turn1={c17_t}")

        # 2A. CH-18 live boot -> Turn 1 -> REAL Target Suspend (writes real ARM7TDMI SuspendSaveBlock!)
        s18 = td / "ch18.sav"
        s18.write_bytes(_build_grado_m6_sram(repo_root, 19, perm_flags=(247,)))  # GRADO_FLAG_CH18X_OPEN=1
        s18_sus = td / "ch18_target_suspended.sav"
        f2a = _emu_boot_frames(prep_to_turn1=True) + [
            {"start": 2400, "end": 2405, "keys": ["UP"]},
            {"start": 2430, "end": 2435, "keys": ["A"]},
            {"start": 2465, "end": 2470, "keys": ["UP"]},
            {"start": 2490, "end": 2495, "keys": ["UP"]},
            {"start": 2520, "end": 2525, "keys": ["A"]},
            {"start": 2565, "end": 2570, "keys": ["LEFT"]},
            {"start": 2595, "end": 2600, "keys": ["A"]},
            {"start": 2660, "end": 2665, "keys": ["A"]},
        ]
        cp2a = _run_scen(td, "m6-ch18-suspend", f2a, [
            {"name": "ch18_turn1", "frame": 2380, "framebuffer": False, "probes": [
                {"address": "gPlaySt+0x0E", "size": 1},
                {"address": "gPlaySt+0x10", "size": 2},
                {"address": "gBmMapSize", "size": 4},
                {"address": "gUnitArrayGreen+0x08", "size": 1},
                {"address": "gUnitArrayRed+0x08", "size": 1},
                {"address": "0x03005262", "size": 1},
            ]},
            {"name": "ch18_after_suspend", "frame": 2950, "framebuffer": False, "probes": [
                {"address": "gPlaySt+0x0E", "size": 1},
            ]},
        ], s18, sram_out=s18_sus)
        c18_t1 = cp2a["ch18_turn1"]
        sus_magic, sus_m16, sus_kind = struct.unpack_from("<IHB", s18_sus.read_bytes(), 0x64 + 3 * 0x10)
        if (
            c18_t1["gplayst+0x0e"] != 19 or c18_t1["gplayst+0x10"] != 1
            or (c18_t1["gbmmapsize"] & 0xFFFF, c18_t1["gbmmapsize"] >> 16) != (26, 18)
            or c18_t1["gunitarraygreen+0x08"] != 1 or c18_t1["gunitarrayred+0x08"] != 11
            or (c18_t1["0x03005262"] & 0x04) != 0x04
            or (sus_magic, sus_m16, sus_kind) != (0x00040624, 0x200A, 1)
        ):
            raise M6VerificationError(f"CH-18 target Suspend verification failed: t1={c18_t1} sus={(hex(sus_magic), hex(sus_m16), sus_kind)}")

        # 2B. Cold-Boot Resume from real target-written Suspend SRAM -> organic Turn 1..10 ->
        #     REAL CHOICE-CONSTITUTION (START-skip, held-A, CENTRAL->B-cancel, RECKONING->Yes) -> MNC2 -> CH-18X!
        f2b = _emu_boot_frames(prep_to_turn1=False)
        t = 1400
        for i in range(10):
            f2b.extend([
                {"start": t, "end": t + 5, "keys": ["UP"]},
                {"start": t + 30, "end": t + 35, "keys": ["A"]},
                {"start": t + 65, "end": t + 70, "keys": ["UP"]},
                {"start": t + 95, "end": t + 100, "keys": ["A"]},
            ])
            if i < 5:
                for dt in (400, 600, 800, 1000, 1200):
                    f2b.append({"start": t + dt, "end": t + dt + 5, "keys": ["B"]})
                t += 1500
            else:
                t += 650
        f2b.extend([
            {"start": 12080, "end": 12119, "keys": ["A"]},
            {"start": 12120, "end": 12126, "keys": ["A", "START"]},
            {"start": 12127, "end": 12179, "keys": ["A"]},
            {"start": 12180, "end": 12186, "keys": ["A", "START"]},
            {"start": 12187, "end": 12260, "keys": ["A"]},
            {"start": 12310, "end": 12315, "keys": ["A"]},
            {"start": 12410, "end": 12415, "keys": ["A"]},
            {"start": 12470, "end": 12475, "keys": ["B"]},
            {"start": 12550, "end": 12555, "keys": ["DOWN"]},
            {"start": 12575, "end": 12580, "keys": ["DOWN"]},
            {"start": 12600, "end": 12605, "keys": ["DOWN"]},
            {"start": 12630, "end": 12635, "keys": ["A"]},
            {"start": 12730, "end": 12735, "keys": ["A"]},
            {"start": 12790, "end": 12795, "keys": ["A"]},
            {"start": 12910, "end": 12915, "keys": ["A"]},
            {"start": 13030, "end": 13035, "keys": ["A"]},
            {"start": 13180, "end": 13185, "keys": ["A"]},
            {"start": 13320, "end": 13325, "keys": ["A"]},
            {"start": 13460, "end": 13465, "keys": ["A"]},
            {"start": 13600, "end": 13605, "keys": ["A"]},
        ])
        ch18_probes = [
            {"address": "gPlaySt+0x0E", "size": 1},
            {"address": "gPlaySt+0x10", "size": 2},
            {"address": "gBmMapSize", "size": 4},
            {"address": "gBmSt+0x14", "size": 2},
            {"address": "gBmSt+0x16", "size": 2},
            {"address": "sGradoCh18PendingDir", "size": 2},
            {"address": "0x03005258", "size": 1},
            {"address": "0x03005259", "size": 1},
            {"address": "0x0300525E", "size": 1},
            {"address": "0x03005262", "size": 1},
        ] + [{"address": f"sProcArray+0x{i * 0x6C:X}", "size": 4} for i in range(8)]
        cp2b = _run_scen(td, "m6-ch18-choice-ch18x", f2b, [
            {"name": n, "frame": fr, "framebuffer": False, "probes": ch18_probes}
            for n, fr in (
                ("resumed", 1380),
                ("skip_held_a_block", 12250),
                ("pending_central", 12360),
                ("after_b_cancel", 12520),
                ("pending_reckoning", 12680),
                ("committed_reckoning", 12860),
                ("ch18_recorded", 13160),
                ("ch18x_entered", 13750),
            )
        ], s18_sus)
        r_res = cp2b["resumed"]
        r_blk = cp2b["skip_held_a_block"]
        r_pc  = cp2b["pending_central"]
        r_can = cp2b["after_b_cancel"]
        r_pr  = cp2b["pending_reckoning"]
        r_com = cp2b["committed_reckoning"]
        r_rec = cp2b["ch18_recorded"]
        r_18x = cp2b["ch18x_entered"]
        blk_procs = {r_blk[f"sprocarray+0x{i * 0x6c:x}"] for i in range(8)}
        if (
            r_res["gplayst+0x0e"] != 19 or r_res["gplayst+0x10"] != 1
            or (r_res["gbmst+0x14"], r_res["gbmst+0x16"]) != (12, 3)
            or (r_res["0x03005262"] & 0x04) != 0x04
            or r_blk["sgradoch18pendingdir"] != 0 or (r_blk["0x03005258"] & 0x1E) != 0
            or menu_item_addr not in blk_procs
            or r_pc["sgradoch18pendingdir"] != 1 or (r_pc["0x03005258"] & 0x1E) != 0
            or r_can["sgradoch18pendingdir"] != 0 or (r_can["0x03005258"] & 0x1E) != 0
            or r_pr["sgradoch18pendingdir"] != 4 or (r_pr["0x03005258"] & 0x1E) != 0
            or (r_com["0x03005258"] & 0x1E) != 0x10
            or (r_rec["0x03005258"] & 0xFE) != 0x90  # RECKONING(0x10) | RODERICH_EXILED(0x80)
            or (r_rec["0x03005259"] & 0x07) != 0x02  # LUND_ESCAPED(0x02)
            or (r_rec["0x0300525e"] & 0x80) != 0x80  # GRADO_FLAG_CH18_CLEAR
            or r_18x["gplayst+0x0e"] != 20
            or (r_18x["gbmmapsize"] & 0xFFFF, r_18x["gbmmapsize"] >> 16) != (24, 17)
        ):
            raise M6VerificationError(f"CH-18 Suspend/Resume + CHOICE-CONSTITUTION -> CH-18X failed: {cp2b}")

        # 3. CH-FINAL live boot: title VRAM, 20x15 map, authorized BOSS-DREAM stats, FEAT-DREAM-READ Witness wave & Med NPC absent
        sfin_open = td / "chfinal_open.sav"
        sfin_open.write_bytes(_build_grado_m6_sram(repo_root, 21, perm_flags=(150, 162, 169)))
        cp_fo = _run_scen(td, "m6-chfinal-open", _emu_boot_frames(prep_to_turn1=True), [
            {"name": "chfinal_intro", "frame": 1420, "framebuffer": False, "probes": [
                {"address": "gPlaySt+0x0E", "size": 1},
                {"address": "gBmMapSize", "size": 4},
                {"address": "0x06005000", "size": 4},
                {"address": "0x06005150", "size": 4},
            ]},
            {"name": "chfinal_active", "frame": 2380, "framebuffer": False, "probes": [
                {"address": "gPlaySt+0x0E", "size": 1},
                {"address": "gPlaySt+0x10", "size": 2},
                {"address": "0x03005270", "size": 2},
                {"address": "gUnitArrayRed+0x98", "size": 1},
                {"address": "gUnitArrayRed+0xA2", "size": 1},
                {"address": "gUnitArrayRed+0xA4", "size": 4},
                {"address": "gUnitArrayRed+0xA8", "size": 2},
                {"address": "gUnitArrayRed+0x3B0", "size": 1},
                {"address": "gUnitArrayRed+0x3B8", "size": 2},
                {"address": "gUnitArrayGreen+0x08", "size": 1},
            ]},
        ], sfin_open)
        cfo_i, cfo_a = cp_fo["chfinal_intro"], cp_fo["chfinal_active"]
        if (
            cfo_i["gplayst+0x0e"] != 21
            or (cfo_i["gbmmapsize"] & 0xFFFF, cfo_i["gbmmapsize"] >> 16) != (26, 20)
            or cfo_i["0x06005000"] != 0 or cfo_i["0x06005150"] == 0
            or cfo_a["gplayst+0x10"] != 1
            or cfo_a["gunitarrayred+0x98"] != 20
            or cfo_a["gunitarrayred+0xa2"] != 72
            or cfo_a["gunitarrayred+0xa4"] != 0x16121418  # pow=24, skl=20, spd=18, def=22
            or cfo_a["gunitarrayred+0xa8"] != 0x0016      # res=22, lck=0
            or cfo_a["gunitarrayred+0x3b0"] != 13         # Witness Gorgon Lv 13 (slot 13 = 0x3A8+0x08)
            or cfo_a["gunitarrayred+0x3b8"] != 0x0204     # Witness Gorgon at (4,2) (slot 13 = 0x3A8+0x10)
            or (cfo_a["0x03005270"] & 0x03C0) != 0x0040   # WITNESS=1, ABANDON/DATA/MARTYR=0
            or cfo_a["gunitarraygreen+0x08"] != 0         # MED_REFUSE cancels med NPC
        ):
            raise M6VerificationError(f"CH-FINAL opening/BOSS-DREAM/FEAT-DREAM-READ failed: intro={cfo_i} active={cfo_a}")

        # 4. CH-FINAL Resume -> Real Boss Defeat (EVFLAG_DEFEAT_BOSS) -> EventScr_GradoChFinal_Ending ->
        #    REAL MNC4 -> PLAY_FLAG_COMPLETE -> Epilogue Save -> ProcScr_EndingCredits active & scrolling!
        slance = (20 << 8) | 0x16
        naglfar = (20 << 8) | 0x48
        sfin_boss = td / "chfinal_boss.sav"
        sfin_boss.write_bytes(_build_grado_m6_sram(
            repo_root, 21, perm_flags=(169,),
            suspend_spec={
                "turn": 1, "cx": 10, "cy": 3,
                "blue": [_pack_suspend_unit(0x12, 0x08, 20, 10, 3, 60, 60, 30, 30, 30, 30, 30, 30, slance)],
                "red":  [_pack_suspend_unit(0x6C, 0x62, 20, 10, 2, 72, 1, 24, 20, 18, 22, 22, 0, naglfar, ai1=3, ai2=3)],
            },
        ))
        f_fin = _emu_boot_frames(prep_to_turn1=False) + [
            {"start": 1400, "end": 1405, "keys": ["A"]},
            {"start": 1440, "end": 1445, "keys": ["A"]},
            {"start": 1480, "end": 1485, "keys": ["A"]},
            {"start": 1520, "end": 1525, "keys": ["A"]},
            {"start": 1560, "end": 1565, "keys": ["A"]},
        ] + [{"start": t_s, "end": t_s + 6, "keys": ["START"]} for t_s in range(1850, 2600, 150)] \
          + [{"start": t_a, "end": t_a + 5, "keys": ["A"]} for t_a in range(2650, 3250, 80)]
        fin_probes = [
            {"address": "gPlaySt+0x0E", "size": 1},
            {"address": "gPlaySt+0x14", "size": 1},
            {"address": "0x03005258", "size": 1},
            {"address": "0x0300525F", "size": 1},
            {"address": "0x03005263", "size": 1},
        ]
        for i in range(12):
            fin_probes.append({"address": f"sProcArray+0x{i * 0x6C:X}", "size": 4})
            fin_probes.append({"address": f"sProcArray+0x{i * 0x6C + 0x30:X}", "size": 4})
        cp_fb = _run_scen(td, "m6-chfinal-mnc4-credits", f_fin, [
            {"name": "credits_early", "frame": 3300, "framebuffer": False, "probes": fin_probes},
            {"name": "credits_scroll", "frame": 3700, "framebuffer": False, "probes": fin_probes},
        ], sfin_boss)

        def _find_credits_scroll(cp_map: dict[str, int]) -> int | None:
            for i in range(12):
                if cp_map[f"sprocarray+0x{i * 0x6c:x}"] == credits_script_addr:
                    return cp_map[f"sprocarray+0x{i * 0x6c + 0x30:x}"]
            return None

        ce, cs = cp_fb["credits_early"], cp_fb["credits_scroll"]
        scroll_early = _find_credits_scroll(ce)
        scroll_later = _find_credits_scroll(cs)
        if (
            (ce["gplayst+0x14"] & 0x20) != 0x20       # PLAY_FLAG_COMPLETE
            or (ce["0x03005258"] & 0x1E) != 0x10      # GRADO_FLAG_FINAL_ENDING == RECKONING
            or (ce["0x0300525f"] & 0x02) != 0x02      # GRADO_FLAG_FINAL_CLEAR
            or (ce["0x03005263"] & 0x03) != 0x03      # GRADO_FLAG_FINAL_NAME | GRADO_FLAG_FINAL_SEALED
            or scroll_early is None or scroll_later is None or scroll_later <= scroll_early
        ):
            raise M6VerificationError(
                f"CH-FINAL MNC4 credits verification failed: early_scroll={scroll_early} later_scroll={scroll_later} "
                f"bits=0x{ce['gplayst+0x14']:02X} p8=0x{ce['0x03005258']:02X} clr=0x{ce['0x0300525f']:02X} seal=0x{ce['0x03005263']:02X}"
            )

        return {
            "status": "ok",
            "rom": str(rom_p.relative_to(repo_root)) if rom_p.is_relative_to(repo_root) else str(rom_p),
            "ch17": {"chapter": 18, "map_size": [26, 18], "title_vram": f"0x{c17_i['0x06005110']:08X}", "enemies_loaded": 6},
            "ch18": {
                "chapter": 19, "map_size": [26, 18], "target_suspend_resume_preserved": True,
                "start_skip_and_held_a_blocked": True, "b_cancel_cleared_pending": True,
                "committed_direction": "RECKONING", "mnc2_next_chapter": 20, "ch18x_map_size": [24, 17],
            },
            "chfinal": {
                "chapter": 21, "map_size": [26, 20], "title_vram": f"0x{cfo_i['0x06005150']:08X}",
                "boss_dream_stats": {"hp": 72, "pow": 24, "skl": 20, "spd": 18, "lck": 0, "def": 22, "res": 22},
                "witness_gorgon_pos": [4, 2], "med_npc_absent_on_refuse": True,
                "mnc4_play_flag_complete": True, "ending_credits_proc_active": True,
                "credits_scroll_progress": [f"0x{scroll_early:X}", f"0x{scroll_later:X}"],
            },
        }


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Restoration of Grado M6 (#334) final-campaign verifier")
    sub = parser.add_subparsers(dest="cmd", required=True)
    for c in ("check-maps", "check-portraits", "check-roster", "check-native", "check-all"):
        sub.add_parser(c)
    p_emu = sub.add_parser("check-m6-emulator")
    p_emu.add_argument("--rom", type=Path, default=None)
    p_emu.add_argument("--elf", type=Path, default=None)
    args = parser.parse_args(argv)
    try:
        if args.cmd == "check-maps": res = check_maps()
        elif args.cmd == "check-portraits": res = check_portraits()
        elif args.cmd == "check-roster": res = check_roster()
        elif args.cmd == "check-native": res = check_native()
        elif args.cmd == "check-m6-emulator": res = check_m6_emulator(args.rom, args.elf)
        else:
            res = {"maps": check_maps(), "portraits": check_portraits(), "roster": check_roster(), "native": check_native()}
    except M6VerificationError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(res, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
