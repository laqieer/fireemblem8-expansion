#!/usr/bin/env python3
"""M5 late-campaign verifier for Restoration of Grado (#333 / TC-GRADO-M5-001).

Verifies real M5 contracts (CH-13 / CH-14 / CH-15 / CH-16):
  1. Real map terrain & EVERY production UnitDefinition spawn coordinate parsed
     directly from ch13..ch16_events.c against TileConfiguration1.S.
  2. All 3 new M5 authored original 4-bit indexed PNG portrait packages (vosk=73,
     lund=74, holk=75; tRNS, PLTE == .pal, manifest.json ownership).
  3. Deterministic characters.json roster & project-authored descTextId >= 3414.
  4. Strict-linked native C suite (TEST-CH13-MAIN, TEST-CH14-MAIN, TEST-CH15-MAIN,
     TEST-CH16-MAIN, TEST-CHOICE-DUAL) against real ch00..ch16_events.c,
     native_flags.c, grado_chest_dispatch.c, chapterdata.c, chapter_title.c,
     data_battlequotes.c, bmsave.c, and #327 state.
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


class M5VerificationError(RuntimeError):
    """Raised when any Restoration of Grado M5 acceptance criterion fails."""


M5_PORTRAIT_SPECS: dict[str, tuple[int, str]] = {
    "vosk": (73, "CHARACTER_BERAN"),
    "lund": (74, "CHARACTER_PABLO"),
    "holk": (75, "CHARACTER_ZONTA"),
}

M5_MAP_SPECS: list[tuple[str, str, int, int, list[tuple[int, int]]]] = [
    ("CH13", "ch13_events.c", 24, 18, [(2, 2), (18, 3), (20, 2), (3, 14)]),
    ("CH14", "ch14_events.c", 25, 18, [(22, 2), (2, 15), (5, 15), (21, 2)]),
    ("CH15", "ch15_events.c", 24, 16, [(21, 7), (4, 2), (20, 2), (2, 7)]),
    ("CH16", "ch16_events.c", 26, 18, [(1, 6), (1, 8), (1, 10), (22, 3), (22, 14), (23, 8)]),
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
                raise M5VerificationError(f"{sym}.S yielded {len(vals)} entries")
            tc_cache[sym] = bytes(vals)
        by_slug[slug] = tc_cache[sym]
    return tmap, by_slug


def _decode_mar(mar_path: Path, json_path: Path, w: int, h: int) -> list[list[int]]:
    meta = json.loads(json_path.read_text(encoding="utf-8"))
    if meta.get("width") != w or meta.get("height") != h:
        raise M5VerificationError(f"{json_path.name}: expected {w}x{h}, got {meta.get('width')}x{meta.get('height')}")
    raw = mar_path.read_bytes()
    if len(raw) != w * h * 2:
        raise M5VerificationError(f"{mar_path.name}: byte size {len(raw)} != {w * h * 2}")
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
                raise M5VerificationError("unterminated C block comment")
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
                raise M5VerificationError(f"{label}: unbalanced closing brace")
        i += 1
    raise M5VerificationError(f"{label}: unbalanced opening brace")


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
            raise M5VerificationError(f"{label}: unbalanced delimiter")
        i += 1
    if brace_d != 0 or paren_d != 0 or bracket_d != 0:
        raise M5VerificationError(f"{label}: unbalanced delimiter")
    tail = body[start:].strip()
    if tail:
        parts.append(tail)
    elif not parts:
        return []
    for seg in parts:
        if not seg:
            raise M5VerificationError(f"{label}: empty initializer item")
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
            raise M5VerificationError(f"{c_path.name}:{arr_name}: empty UnitDefinition array")

        for entry_idx, raw_entry in enumerate(items):
            entry_label = f"{c_path.name}:{arr_name}[{entry_idx}]"
            if not (raw_entry.startswith("{") and raw_entry.endswith("}")):
                raise M5VerificationError(f"{entry_label}: non-braced UnitDefinition entry: {raw_entry!r}")
            if _find_matching_brace(raw_entry, 0, entry_label) != len(raw_entry) - 1:
                raise M5VerificationError(f"{entry_label}: malformed UnitDefinition entry: {raw_entry!r}")

            inner = raw_entry[1:-1].strip()
            if re.fullmatch(r"(?:0\s*,?)?", inner):
                continue

            fields = _split_top_level_commas(inner, entry_label)
            coords: dict[str, int] = {}
            for field in fields:
                fm = _DESIGNATOR_RE.match(field)
                if fm is None:
                    raise M5VerificationError(
                        f"{entry_label}: non-designated UnitDefinition field initializer: {field!r}"
                    )
                fname, fval = fm.group(1), fm.group(2).strip()
                if fname in ("xPosition", "yPosition"):
                    if fname in coords:
                        raise M5VerificationError(f"{entry_label}: duplicate .{fname} initializer")
                    if not _INT_LITERAL_RE.fullmatch(fval):
                        raise M5VerificationError(
                            f"{entry_label}: .{fname} must be a plain integer literal, got {fval!r}"
                        )
                    coords[fname] = int(fval, 0)

            if "xPosition" not in coords or "yPosition" not in coords:
                raise M5VerificationError(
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
        raise M5VerificationError(f"{c_path.name}: unparsed UnitDefinition/coordinate pattern: {stray.group(0)!r}")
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
        raise M5VerificationError(f"forbidden tracked .bin map artifact(s): {stray}")
    summary: dict[str, Any] = {}
    ldir = repo_root / "graphics/map/layout/grado"
    for slug, c_file, w, h, landmarks in M5_MAP_SPECS:
        tc = tc_by_slug[slug]
        grid = _decode_mar(ldir / f"{slug}.mar", ldir / f"{slug}.json", w, h)
        spawns = _parse_unit_spawns(repo_root / "examples/restoration-of-grado/src" / c_file)
        if not spawns:
            raise M5VerificationError(f"{c_file}: parsed zero UnitDefinition spawns")
        for x, y in list(spawns) + landmarks:
            if not (0 <= x < w and 0 <= y < h):
                raise M5VerificationError(f"{slug}: coordinate ({x},{y}) out of {w}x{h} bounds")
            if tc[grid[y][x]] in impassable:
                raise M5VerificationError(f"{slug}: coordinate ({x},{y}) sits on impassable terrain 0x{tc[grid[y][x]]:02X}")
        summary[slug] = {"width": w, "height": h, "spawns_verified": len(spawns), "landmarks_verified": len(landmarks)}
    return summary


def check_portraits(repo_root: Path = REPO_ROOT) -> dict[str, Any]:
    manifest = json.loads((repo_root / "examples/restoration-of-grado/assets/manifest.json").read_text(encoding="utf-8"))
    manifest_ids = {rec["id"] for rec in manifest.get("assets", [])}
    verified: dict[str, int] = {}
    for slug, (pid, _cid) in M5_PORTRAIT_SPECS.items():
        pdir = repo_root / "graphics/portraits/grado" / slug
        data = (pdir / f"{slug}.png").read_bytes()
        if data[:8] != b"\x89PNG\r\n\x1a\n":
            raise M5VerificationError(f"{slug}.png: invalid PNG header")
        pos = 8
        chunks: dict[bytes, bytes] = {}
        while pos < len(data):
            length = struct.unpack_from(">I", data, pos)[0]
            chunks[data[pos + 4 : pos + 8]] = data[pos + 8 : pos + 8 + length]
            pos += 12 + length
        w, h, bd, ct = struct.unpack_from(">IIBB", chunks[b"IHDR"], 0)
        if (w, h, bd, ct) != (128, 112, 4, 3):
            raise M5VerificationError(f"{slug}.png: expected 128x112 4-bit indexed PNG")
        plte = chunks.get(b"PLTE", b"")
        trns = chunks.get(b"tRNS", b"")
        if len(plte) != 48 or not trns or trns[0] != 0:
            raise M5VerificationError(f"{slug}.png: invalid PLTE or missing tRNS index-0 transparency")
        pal_lines = [ln.strip() for ln in (pdir / f"{slug}.pal").read_text(encoding="ascii").splitlines() if ln.strip()]
        for i in range(16):
            if tuple(int(t) for t in pal_lines[3 + i].split()) != tuple(plte[i * 3 : i * 3 + 3]):
                raise M5VerificationError(f"{slug}: PLTE[{i}] != .pal")
        if f"GRADO_{slug.upper()}_PORTRAIT" not in manifest_ids:
            raise M5VerificationError(f"manifest.json missing GRADO_{slug.upper()}_PORTRAIT")
        verified[slug] = pid
    return {"m5_portraits_verified": verified, "manifest_asset_count": len(manifest_ids)}


def check_roster(repo_root: Path = REPO_ROOT) -> dict[str, Any]:
    spec = importlib.util.spec_from_file_location("build_grado_characters", repo_root / "examples/restoration-of-grado/data/build_grado_characters.py")
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    expected = mod.build_characters_document(repo_root)
    committed = json.loads((repo_root / "examples/restoration-of-grado/data/characters.json").read_text(encoding="utf-8"))
    if committed != expected:
        raise M5VerificationError("characters.json drifted from build_grado_characters.py")
    by_id = {r["character"]: r for r in committed["characters"] if "character" in r}
    by_cid = {r["characterId"]: r for r in committed["characters"] if "characterId" in r}
    for slug, (pid, cid) in M5_PORTRAIT_SPECS.items():
        if by_id[cid]["portrait"] != pid:
            raise M5VerificationError(f"{cid} ({slug}): portrait {by_id[cid]['portrait']} != {pid}")
        if int(by_id[cid].get("descTextId", 0)) < 3414:
            raise M5VerificationError(f"{cid}: retained stock descTextId")
    m5_npc_cids = (0xA0, 0xA3, 0xA4, 0xA5, 0xA7)
    for npc_cid in m5_npc_cids:
        row = by_cid.get(npc_cid)
        if row is None:
            raise M5VerificationError(f"M5 NPC 0x{npc_cid:02X} missing from characters.json")
        name_id = int(row.get("nameTextId", 0))
        desc_id = int(row.get("descTextId", 0))
        if name_id == 615 or name_id < 3414:
            raise M5VerificationError(f"M5 NPC 0x{npc_cid:02X} retained stock nameTextId={name_id}")
        if desc_id < 3414:
            raise M5VerificationError(f"M5 NPC 0x{npc_cid:02X} retained stock descTextId={desc_id}")
    return {
        "character_count": len(committed["characters"]),
        "m5_desc_and_portraits_verified": len(M5_PORTRAIT_SPECS),
        "m5_npc_identities_verified": len(m5_npc_cids),
    }


def _emit_real_ranks_header(repo_root: Path, out_path: Path) -> None:
    """Emit real baseRanks & attributes directly from characters.json and src/data/classes.json."""
    chars_doc = json.loads((repo_root / "examples/restoration-of-grado/data/characters.json").read_text(encoding="utf-8"))
    classes_doc = json.loads((repo_root / "src/data/classes.json").read_text(encoding="utf-8"))
    lines = [
        "#ifndef GUARD_GRADO_TEST_RANKS_H",
        "#define GUARD_GRADO_TEST_RANKS_H",
        '#include "bmunit.h"',
        '#include "bmitem.h"',
        '#include "constants/characters.h"',
        '#include "constants/classes.h"',
        "static void GradoTest_InitRealRanksAndAttributes(struct CharacterData * chars, struct ClassData * classes) {",
    ]
    for row in chars_doc["characters"]:
        cid = row["character"] if "character" in row else f"0x{int(row['characterId']):02X}"
        for wtype, wrank in row.get("baseRanks", {}).items():
            lines.append(f"    chars[{cid}].baseRanks[{wtype}] = {wrank};")
        attrs = row.get("attributes", [])
        if attrs:
            lines.append(f"    chars[{cid}].attributes = {' | '.join(attrs)};")
    for row in classes_doc["classes"]:
        cls_id = row["class"] if "class" in row else f"0x{int(row['classId']):02X}"
        for wtype, wrank in row.get("baseRanks", {}).items():
            lines.append(f"    classes[{cls_id}].baseRanks[{wtype}] = {wrank};")
        attrs = row.get("attributes", [])
        if attrs:
            lines.append(f"    classes[{cls_id}].attributes = {' | '.join(attrs)};")
    lines.append("}")
    lines.append("#endif")
    out_path.write_text("\n".join(lines) + "\n", encoding="ascii")


def _build_native_m5_binary(repo_root: Path, td: Path) -> Path:
    cc = shutil.which("gcc") or shutil.which("cc")
    if not cc:
        raise M5VerificationError("host C compiler not found")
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
        raise M5VerificationError(f"textprocess failed: {cp_txt.stderr}")
    fb = td / "fb"
    (fb / "src/data").mkdir(parents=True, exist_ok=True)
    (fb / "src/data/chapter_settings.h").write_text("struct ROMChapterData CONST_DATA gChapterDataTable[0x50] = {};\n", encoding="ascii")
    _emit_real_ranks_header(repo_root, fb / "grado_test_ranks.h")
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
        repo_root / "examples/restoration-of-grado/m5/test_m5_late_campaign.c",
        repo_root / "examples/restoration-of-grado/src/ch00_events.c",
        repo_root / "examples/restoration-of-grado/src/ch01_events.c",
        repo_root / "examples/restoration-of-grado/src/ch02_events.c",
        repo_root / "examples/restoration-of-grado/src/ch03_events.c",
        repo_root / "examples/restoration-of-grado/src/ch04_events.c",
        repo_root / "examples/restoration-of-grado/src/ch05_events.c",
        repo_root / "examples/restoration-of-grado/src/ch05x_events.c",
        repo_root / "examples/restoration-of-grado/src/ch06_events.c",
        repo_root / "examples/restoration-of-grado/src/ch07_events.c",
        repo_root / "examples/restoration-of-grado/src/ch08_events.c",
        repo_root / "examples/restoration-of-grado/src/ch09_events.c",
        repo_root / "examples/restoration-of-grado/src/ch10_events.c",
        repo_root / "examples/restoration-of-grado/src/ch11_events.c",
        repo_root / "examples/restoration-of-grado/src/ch12_events.c",
        repo_root / "examples/restoration-of-grado/src/ch13_events.c",
        repo_root / "examples/restoration-of-grado/src/ch14_events.c",
        repo_root / "examples/restoration-of-grado/src/ch15_events.c",
        repo_root / "examples/restoration-of-grado/src/ch16_events.c",
        repo_root / "examples/restoration-of-grado/src/ch17_events.c",
        repo_root / "examples/restoration-of-grado/src/ch18_events.c",
        repo_root / "examples/restoration-of-grado/src/ch18x_events.c",
        repo_root / "examples/restoration-of-grado/src/chfinal_events.c",
        repo_root / "examples/restoration-of-grado/src/state.c",
        repo_root / "examples/restoration-of-grado/src/values.c",
        repo_root / "examples/restoration-of-grado/src/campaign_state.c",
        repo_root / "examples/restoration-of-grado/src/lifecycle.c",
        repo_root / "examples/restoration-of-grado/src/native_save_load.c",
        bw,
        repo_root / "src/bmsave-lib.c",
        repo_root / "src/bmitem.c",
        repo_root / "src/data_items.c",
        repo_root / "src/data_itemuse.c",
        repo_root / "src/data_itembonus.c",
        repo_root / "examples/restoration-of-grado/src/native_flags.c",
        repo_root / "examples/restoration-of-grado/src/grado_chest_dispatch.c",
        repo_root / "examples/restoration-of-grado/providers/bmdifficulty.c",
        repo_root / "examples/restoration-of-grado/providers/bmmenu.c",
        repo_root / "examples/restoration-of-grado/providers/chapterdata.c",
        repo_root / "examples/restoration-of-grado/providers/chapter_title.c",
        repo_root / "examples/restoration-of-grado/providers/worldmap_path.c",
        repo_root / "examples/restoration-of-grado/providers/data_battlequotes.c",
        repo_root / "examples/restoration-of-grado/providers/data_event_trigger.c",
    ]
    objs: list[str] = []
    for idx, src in enumerate(sources):
        obj = td / f"o{idx}.o"
        cp_c = subprocess.run(common + ["-c", str(src), "-o", str(obj)], cwd=repo_root, capture_output=True, text=True, check=False)
        if cp_c.returncode != 0:
            raise M5VerificationError(f"M5 host compile failed for {src.name}:\n{cp_c.stderr}")
        objs.append(str(obj))
    bin_path = td / "test_m5_late_campaign"
    cp_l = subprocess.run(
        common + objs + [
            "-Wl,--gc-sections",
            "-Wl,--wrap=GetAvailableTileEventCommand",
            "-Wl,--wrap=SramOffsetToAddr",
            "-Wl,--wrap=SramAddrToOffset",
            "-o", str(bin_path),
        ],
        cwd=repo_root, capture_output=True, text=True, check=False,
    )
    if cp_l.returncode != 0:
        raise M5VerificationError(f"M5 host link failed:\n{cp_l.stderr}")
    return bin_path


def check_native(repo_root: Path = REPO_ROOT) -> dict[str, Any]:
    with tempfile.TemporaryDirectory(prefix="grado-m5-native-") as td_str:
        bin_path = _build_native_m5_binary(repo_root, Path(td_str))
        cp_r = subprocess.run([str(bin_path)], cwd=repo_root, capture_output=True, text=True, check=False)
        if cp_r.returncode != 0:
            raise M5VerificationError(f"M5 native C suite failed (exit {cp_r.returncode}): {cp_r.stderr or cp_r.stdout}")
        return json.loads(cp_r.stdout.strip())


def _run_m5_scenario(
    gba_playtest: Any,
    rom_path: Path,
    resolver: Any,
    m5_dir: Path,
    name: str,
    *,
    sram_in: Path,
) -> dict[str, dict[str, int]]:
    sp = m5_dir / f"scenarios/{name}.json"
    fp = m5_dir / f"fingerprints/{name}.json"
    scen = gba_playtest.load_scenario(sp, symbol_resolver=resolver)
    expected = json.loads(fp.read_text(encoding="utf-8"))
    actual = gba_playtest.capture(rom_path, scen, sram_image=sram_in)
    diffs = gba_playtest.compare_fingerprints(expected, actual, policy="behavior")
    if diffs:
        raise M5VerificationError(f"M5 target-ROM scenario {name} behavior mismatch: {'; '.join(diffs[:5])}")
    return {
        c["name"]: {pr["address"].lower(): int(pr["value"], 0) for pr in c["probes"]}
        for c in actual["checkpoints"]
    }


def check_m5_emulator(
    rom_path: Path,
    elf_path: Path,
    *,
    repo_root: Path = REPO_ROOT,
) -> dict[str, Any]:
    """Run deterministic target-ROM libmGBA scenarios on the real built primary ARM7TDMI ROM:
      1. grado-m5-ch13-baldric-equipable-live: native LoadUnits/UnitLoadStatsFromChracter +
         GradoCh13_InitOpeningState raises CH-13 Baldric lance rank to B for Spear (0x1D) while
         ROM gCharacterData retains C (0x47) for CH-03/CH-07; Tana has A for Silver Lance;
         refugees receive STATE-RATION==FRONTIER 24 HP.
      2. grado-m5-ch15-dual-choice-live: real src/event.c + Event10_ModifyEvBit + src/uimenu.c
         Menu_Main input loop on Turn-2 EventScr_GradoCh15_MidNegotiation -> DualChoice:
         START-skip exposition halted by EVBIT_MODIFY(0x1), continuous held-A never commits,
         B blocked on main menu, select sets pending without mutating state/gold, B-cancel
         returns to main menu with state/gold untouched, fresh A confirms MED=FULL (+1,500G)
         and sequentially DATA=RETAIN independently.
      3. grado-m5-ch15-med-refuse-live: REFUSE keeps SHOP_OPEN=1 while pending and after
         B-cancel, then clears GRADO_FLAG_CH15_SHOP_OPEN=0 with zero gold bonus on fresh confirm.
    """
    repo_root = repo_root.resolve()
    if not rom_path.is_file() or not elf_path.is_file():
        raise M5VerificationError(f"missing ROM or ELF: {rom_path} / {elf_path}")
    playtest_dir = repo_root / "tools/gba-playtest"
    if str(playtest_dir) not in sys.path:
        sys.path.insert(0, str(playtest_dir))
    import gba_playtest  # type: ignore[import-not-found]
    import probe_bindings  # type: ignore[import-not-found]

    resolver = probe_bindings.ElfSymbolResolver(elf_path)
    m5_dir = repo_root / "examples/restoration-of-grado/m5"
    with tempfile.TemporaryDirectory(prefix="grado-m5-emu-") as td_str:
        td = Path(td_str)
        bin_path = _build_native_m5_binary(repo_root, td)
        ch13_sav = td / "ch13.sav"
        ch15_sav = td / "ch15.sav"
        for tag, out_sav in (("ch13", ch13_sav), ("ch15", ch15_sav)):
            cp = subprocess.run([str(bin_path), "--emit-sram", tag, str(out_sav)], cwd=repo_root, capture_output=True, text=True, check=False)
            if cp.returncode != 0:
                raise M5VerificationError(f"failed to emit {tag} native SRAM: {cp.stderr or cp.stdout}")

        # 1. CH-13 live native loader equipability (Baldric Spear B-rank, ROM C-rank preserved, Tana A-rank)
        c13 = _run_m5_scenario(gba_playtest, rom_path, resolver, m5_dir, "grado-m5-ch13-baldric-equipable-live", sram_in=ch13_sav)["ch13_opening_loaded"]
        if (
            c13["gplayst+0x0e"] != 14
            or c13["gbmmapsize"] != 0x00120018
            or c13["gcharacterdata+0x0f85"] != 0x47
            or (c13["gunitarrayred+0xf6"] & 0xFF) != 0x1D
            or c13["gunitarrayred+0x101"] < 0x79
            or (c13["gunitarrayblue+0x186"] & 0xFF) != 0x17
            or c13["gunitarrayblue+0x191"] < 0xB5
            or c13["gunitarraygreen+0x12"] != 24
        ):
            raise M5VerificationError(f"CH-13 live native-loader equipability assertion failed: {c13}")

        # 2. CH-15 live dual-choice skip / held-A / B-block / cancel / fresh-confirm (MED=FULL, DATA=RETAIN)
        c15 = _run_m5_scenario(gba_playtest, rom_path, resolver, m5_dir, "grado-m5-ch15-dual-choice-live", sram_in=ch15_sav)
        def _med_oh(cp_map: dict[str, int]) -> int:
            return ((cp_map["0x03005257"] | (cp_map["0x03005258"] << 8)) >> 3) & 7
        def _data_oh(cp_map: dict[str, int]) -> int:
            return ((cp_map["0x03005257"] | (cp_map["0x03005258"] << 8)) >> 6) & 7
        def _shop(cp_map: dict[str, int]) -> int:
            return (cp_map["0x03005270"] >> 7) & 1

        t1 = c15["ch15_turn1_ready"]
        m_ha = c15["ch15_med_held_a_no_commit"]
        m_bb = c15["ch15_med_b_blocked"]
        m_pb = c15["ch15_med_pending_before_cancel"]
        m_cb = c15["ch15_med_after_cancel_back"]
        m_ok = c15["ch15_med_confirmed_full"]
        d_ha = c15["ch15_data_held_a_no_commit"]
        d_pb = c15["ch15_data_pending_before_cancel"]
        d_cb = c15["ch15_data_after_cancel_back"]
        d_ok = c15["ch15_data_confirmed_retain"]
        if (
            t1["gplayst+0x0e"] != 16 or t1["gbmmapsize"] != 0x00100018
            or t1["gunitarrayblue+0x194"] < 0x47 or t1["gunitarrayblue+0x196"] < 0x47
            or m_ha["sgradoch15pendingmed"] != 0 or _med_oh(m_ha) != 0 or m_ha["gplayst+0x08"] != 1000
            or m_bb["sgradoch15pendingmed"] != 0 or _med_oh(m_bb) != 0 or m_bb["gplayst+0x08"] != 1000
            or m_pb["sgradoch15pendingmed"] != 1 or _med_oh(m_pb) != 0 or m_pb["gplayst+0x08"] != 1000
            or m_cb["sgradoch15pendingmed"] != 0 or _med_oh(m_cb) != 0 or m_cb["gplayst+0x08"] != 1000
            or m_ok["sgradoch15pendingmed"] != 0 or _med_oh(m_ok) != 1 or _data_oh(m_ok) != 0 or m_ok["gplayst+0x08"] != 2500
            or d_ha["sgradoch15pendingdata"] != 0 or _data_oh(d_ha) != 0 or _med_oh(d_ha) != 1 or d_ha["gplayst+0x08"] != 2500
            or d_pb["sgradoch15pendingdata"] != 1 or _data_oh(d_pb) != 0 or _med_oh(d_pb) != 1 or d_pb["gplayst+0x08"] != 2500
            or d_cb["sgradoch15pendingdata"] != 0 or _data_oh(d_cb) != 0 or _med_oh(d_cb) != 1 or d_cb["gplayst+0x08"] != 2500
            or d_ok["sgradoch15pendingdata"] != 0 or _data_oh(d_ok) != 4 or _med_oh(d_ok) != 1 or d_ok["gplayst+0x08"] != 2500 or _shop(d_ok) != 1
        ):
            raise M5VerificationError("CH-15 live dual-choice skip/held-A/cancel/confirm assertion failed")

        # 3. CH-15 live MED=REFUSE closes SHOP_OPEN only upon fresh confirmation (never while pending/cancelled)
        c15r = _run_m5_scenario(gba_playtest, rom_path, resolver, m5_dir, "grado-m5-ch15-med-refuse-live", sram_in=ch15_sav)
        r_pb = c15r["ch15_refuse_pending_shop_still_open"]
        r_cb = c15r["ch15_refuse_after_cancel_shop_still_open"]
        r_ok = c15r["ch15_refuse_confirmed_shop_closed"]
        if (
            r_pb["sgradoch15pendingmed"] != 3 or _med_oh(r_pb) != 0 or _shop(r_pb) != 1 or r_pb["gplayst+0x08"] != 1000
            or r_cb["sgradoch15pendingmed"] != 0 or _med_oh(r_cb) != 0 or _shop(r_cb) != 1 or r_cb["gplayst+0x08"] != 1000
            or r_ok["sgradoch15pendingmed"] != 0 or _med_oh(r_ok) != 4 or _data_oh(r_ok) != 1 or _shop(r_ok) != 0 or r_ok["gplayst+0x08"] != 1000
        ):
            raise M5VerificationError("CH-15 live REFUSE shop-close confirmation assertion failed")

    return {
        "status": "ok",
        "ch13_baldric_rom_lance_rank": "0x47 (WPN_EXP_C)",
        "ch13_baldric_live_lance_rank": f"0x{c13['gunitarrayred+0x101']:02X} (WPN_EXP_B)",
        "ch13_baldric_live_weapon": f"0x{c13['gunitarrayred+0xf6'] & 0xFF:02X} (ITEM_LANCE_SPEAR)",
        "ch15_dual_choice_full_retain": {"gold_before": 1000, "gold_after": 2500, "med_onehot": 1, "data_onehot": 4, "shop_open": 1},
        "ch15_med_refuse_surrender": {"gold": 1000, "med_onehot": 4, "data_onehot": 1, "shop_open": 0},
    }


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Restoration of Grado M5 (#333) late-campaign verifier")
    sub = parser.add_subparsers(dest="cmd", required=True)
    for c in ("check-maps", "check-portraits", "check-roster", "check-native", "check-all"):
        sub.add_parser(c)
    p_emu = sub.add_parser("check-m5-emulator", help="Run live target-ROM CH-13/CH-15 scenarios in headless libmGBA.")
    p_emu.add_argument("--rom", type=Path, required=True)
    p_emu.add_argument("--elf", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        if args.cmd == "check-maps": res = check_maps()
        elif args.cmd == "check-portraits": res = check_portraits()
        elif args.cmd == "check-roster": res = check_roster()
        elif args.cmd == "check-native": res = check_native()
        elif args.cmd == "check-m5-emulator": res = check_m5_emulator(args.rom, args.elf)
        else:
            res = {"maps": check_maps(), "portraits": check_portraits(), "roster": check_roster(), "native": check_native()}
    except M5VerificationError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(res, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
