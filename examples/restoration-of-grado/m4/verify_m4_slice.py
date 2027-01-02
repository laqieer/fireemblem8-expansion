#!/usr/bin/env python3
"""M4 crisis-arc verifier for Restoration of Grado (#332 / TC-GRADO-M4-001).

Verifies real M4 contracts (CH-09 / CH-10 / CH-11 / CH-12):
  1. Real map terrain & EVERY production UnitDefinition spawn coordinate parsed
     directly from ch09..ch12_events.c against TileConfiguration1.S.
  2. All 4 new M4 authored original 4-bit indexed PNG portrait packages (tRNS,
     PLTE == .pal, manifest.json ownership).
  3. Deterministic characters.json roster & project-authored descTextId >= 3414
     and zero inherited stock supportData on remapped M4 recruit (Elna).
  4. Strict-linked native C suite (TEST-CH09-MAIN, TEST-CH10-MAIN,
     TEST-CH11-MAIN, TEST-CH12-MAIN) against real ch00..ch12_events.c,
     native_flags.c, chapterdata.c, chapter_title.c, data_battlequotes.c,
     bmsave.c, and #327 state.
"""

from __future__ import annotations

import argparse
import concurrent.futures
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


class M4VerificationError(RuntimeError):
    """Raised when any Restoration of Grado M4 acceptance criterion fails."""


M4_PORTRAIT_SPECS: dict[str, tuple[int, str]] = {
    "elna": (63, "CHARACTER_MOULDER"),
    "agitator": (66, "CHARACTER_VALTER"),
    "weiss": (67, "CHARACTER_CAELLACH"),
    "newlyon": (72, "CHARACTER_RIEV"),
}

M4_MAP_SPECS: list[tuple[str, str, int, int, list[tuple[int, int]]]] = [
    ("CH09", "ch09_events.c", 22, 16, [(11, 2), (2, 3), (19, 3), (10, 12)]),
    ("CH10", "ch10_events.c", 22, 16, [(2, 1), (16, 1), (10, 7), (10, 13)]),
    ("CH11", "ch11_events.c", 26, 17, [(24, 8), (23, 7), (25, 9), (2, 1), (23, 15), (14, 8)]),
    ("CH12", "ch12_events.c", 24, 17, [(2, 2), (21, 2), (21, 14), (12, 2)]),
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
                raise M4VerificationError(f"{sym}.S yielded {len(vals)} entries")
            tc_cache[sym] = bytes(vals)
        by_slug[slug] = tc_cache[sym]
    return tmap, by_slug


def _decode_mar(mar_path: Path, json_path: Path, w: int, h: int) -> list[list[int]]:
    meta = json.loads(json_path.read_text(encoding="utf-8"))
    if meta.get("width") != w or meta.get("height") != h:
        raise M4VerificationError(f"{json_path.name}: expected {w}x{h}, got {meta.get('width')}x{meta.get('height')}")
    raw = mar_path.read_bytes()
    if len(raw) != w * h * 2:
        raise M4VerificationError(f"{mar_path.name}: byte size {len(raw)} != {w * h * 2}")
    return [[((struct.unpack_from("<H", raw, (y * w + x) * 2)[0] >> 3) >> 2) & 0x3FF for x in range(w)] for y in range(h)]


_INT_LITERAL_RE = re.compile(r"^-?(?:0[xX][0-9a-fA-F]+|0|[1-9][0-9]*)$")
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
    """Remove C block and line comments while preserving string/char literals."""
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
                raise M4VerificationError("unterminated C block comment")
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
                raise M4VerificationError(f"{label}: unbalanced closing brace")
        i += 1
    raise M4VerificationError(f"{label}: unbalanced opening brace")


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
            raise M4VerificationError(f"{label}: unbalanced delimiter")
        i += 1
    if brace_d != 0 or paren_d != 0 or bracket_d != 0:
        raise M4VerificationError(f"{label}: unbalanced delimiter")
    tail = body[start:].strip()
    if tail:
        parts.append(tail)
    elif not parts:
        return []
    for seg in parts:
        if not seg:
            raise M4VerificationError(f"{label}: empty initializer item")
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

        arr_body = src[open_idx + 1 : close_idx]
        items = _split_top_level_commas(arr_body, f"{c_path.name}:{arr_name}")
        if not items:
            raise M4VerificationError(f"{c_path.name}:{arr_name}: empty UnitDefinition array")

        for entry_idx, raw_entry in enumerate(items):
            entry_label = f"{c_path.name}:{arr_name}[{entry_idx}]"
            if not (raw_entry.startswith("{") and raw_entry.endswith("}")):
                raise M4VerificationError(f"{entry_label}: non-braced UnitDefinition entry: {raw_entry!r}")
            if _find_matching_brace(raw_entry, 0, entry_label) != len(raw_entry) - 1:
                raise M4VerificationError(f"{entry_label}: malformed UnitDefinition entry: {raw_entry!r}")

            inner = raw_entry[1:-1].strip()
            if re.fullmatch(r"(?:0\s*,?)?", inner):
                continue

            fields = _split_top_level_commas(inner, entry_label)
            if not fields:
                continue

            coords: dict[str, int] = {}
            for field in fields:
                fm = _DESIGNATOR_RE.match(field)
                if fm is None:
                    raise M4VerificationError(
                        f"{entry_label}: non-designated UnitDefinition field initializer: {field!r}"
                    )
                fname, fval = fm.group(1), fm.group(2).strip()
                if fname in ("xPosition", "yPosition"):
                    if fname in coords:
                        raise M4VerificationError(f"{entry_label}: duplicate .{fname} initializer")
                    if not _INT_LITERAL_RE.fullmatch(fval):
                        raise M4VerificationError(
                            f"{entry_label}: .{fname} must be a plain integer literal, got {fval!r}"
                        )
                    try:
                        coords[fname] = int(fval, 0)
                    except ValueError as exc:
                        raise M4VerificationError(
                            f"{entry_label}: invalid .{fname} integer literal {fval!r}"
                        ) from exc

            if "xPosition" not in coords or "yPosition" not in coords:
                raise M4VerificationError(
                    f"{entry_label}: non-sentinel UnitDefinition entry missing .xPosition or .yPosition"
                )
            spawns.append((coords["xPosition"], coords["yPosition"]))

    residual_parts: list[str] = []
    pos = 0
    for start, end in covered_spans:
        residual_parts.append(src[pos:start])
        residual_parts.append(" ")
        pos = end
    residual_parts.append(src[pos:])
    residual = "".join(residual_parts)
    stray = _STRAY_COORD_RE.search(residual)
    if stray is not None:
        raise M4VerificationError(
            f"{c_path.name}: unparsed UnitDefinition or coordinate reference outside verified arrays: {stray.group(0)!r}"
        )

    return spawns


def check_maps(repo_root: Path = REPO_ROOT) -> dict[str, Any]:
    tmap, tc_by_slug = _load_terrains(repo_root)
    impassable = {
        tmap["TERRAIN_NONE"],
        tmap["TERRAIN_WALL_REGULAR"],
        tmap["TERRAIN_WALL_DAMAGED"],
        tmap["TERRAIN_CLIFF"],
        tmap["TERRAIN_SEA"],
        tmap["TERRAIN_LAKE"],
        tmap["TERRAIN_CUSTOM_0"],
    }
    cp_git = subprocess.run(["git", "ls-files", "graphics/map/layout/grado/*.bin"], cwd=repo_root, capture_output=True, text=True, check=False)
    stray = [ln.strip() for ln in cp_git.stdout.splitlines() if ln.strip()]
    if stray:
        raise M4VerificationError(f"forbidden tracked .bin map artifact(s): {stray}")

    summary: dict[str, Any] = {}
    ldir = repo_root / "graphics/map/layout/grado"
    for slug, c_file, w, h, landmarks in M4_MAP_SPECS:
        tc = tc_by_slug[slug]
        grid = _decode_mar(ldir / f"{slug}.mar", ldir / f"{slug}.json", w, h)
        spawns = _parse_unit_spawns(repo_root / "examples/restoration-of-grado/src" / c_file)
        if not spawns:
            raise M4VerificationError(f"{c_file}: parsed zero UnitDefinition spawns")
        for x, y in list(spawns) + landmarks:
            if not (0 <= x < w and 0 <= y < h):
                raise M4VerificationError(f"{slug}: coordinate ({x},{y}) out of {w}x{h} bounds")
            if tc[grid[y][x]] in impassable:
                raise M4VerificationError(f"{slug}: coordinate ({x},{y}) sits on impassable terrain 0x{tc[grid[y][x]]:02X}")
        summary[slug] = {"width": w, "height": h, "spawns_verified": len(spawns), "landmarks_verified": len(landmarks)}
    return summary


def check_portraits(repo_root: Path = REPO_ROOT) -> dict[str, Any]:
    manifest = json.loads((repo_root / "examples/restoration-of-grado/assets/manifest.json").read_text(encoding="utf-8"))
    manifest_ids = {rec["id"] for rec in manifest.get("assets", [])}
    verified: dict[str, int] = {}
    for slug, (pid, _cid) in M4_PORTRAIT_SPECS.items():
        pdir = repo_root / "graphics/portraits/grado" / slug
        data = (pdir / f"{slug}.png").read_bytes()
        if data[:8] != b"\x89PNG\r\n\x1a\n":
            raise M4VerificationError(f"{slug}.png: invalid PNG header")
        pos = 8
        chunks: dict[bytes, bytes] = {}
        while pos < len(data):
            length = struct.unpack_from(">I", data, pos)[0]
            chunks[data[pos + 4 : pos + 8]] = data[pos + 8 : pos + 8 + length]
            pos += 12 + length
        w, h, bd, ct = struct.unpack_from(">IIBB", chunks[b"IHDR"], 0)
        if (w, h, bd, ct) != (128, 112, 4, 3):
            raise M4VerificationError(f"{slug}.png: expected 128x112 4-bit indexed PNG")
        plte = chunks.get(b"PLTE", b"")
        trns = chunks.get(b"tRNS", b"")
        if len(plte) != 48 or not trns or trns[0] != 0:
            raise M4VerificationError(f"{slug}.png: invalid PLTE or missing tRNS index-0 transparency")
        pal_lines = [ln.strip() for ln in (pdir / f"{slug}.pal").read_text(encoding="ascii").splitlines() if ln.strip()]
        for i in range(16):
            if tuple(int(t) for t in pal_lines[3 + i].split()) != tuple(plte[i * 3 : i * 3 + 3]):
                raise M4VerificationError(f"{slug}: PLTE[{i}] != .pal")
        if f"GRADO_{slug.upper()}_PORTRAIT" not in manifest_ids:
            raise M4VerificationError(f"manifest.json missing GRADO_{slug.upper()}_PORTRAIT")
        verified[slug] = pid
    return {"m4_portraits_verified": verified, "manifest_asset_count": len(manifest_ids)}


def check_roster(repo_root: Path = REPO_ROOT) -> dict[str, Any]:
    spec = importlib.util.spec_from_file_location("build_grado_characters", repo_root / "examples/restoration-of-grado/data/build_grado_characters.py")
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    expected = mod.build_characters_document(repo_root)
    committed = json.loads((repo_root / "examples/restoration-of-grado/data/characters.json").read_text(encoding="utf-8"))
    if committed != expected:
        raise M4VerificationError("characters.json drifted from build_grado_characters.py")
    by_id = {r["character"]: r for r in committed["characters"] if "character" in r}
    by_cid = {r["characterId"]: r for r in committed["characters"] if "characterId" in r}
    for slug, (pid, cid) in M4_PORTRAIT_SPECS.items():
        if by_id[cid]["portrait"] != pid:
            raise M4VerificationError(f"{cid} ({slug}): portrait {by_id[cid]['portrait']} != {pid}")
        if int(by_id[cid].get("descTextId", 0)) < 3414:
            raise M4VerificationError(f"{cid}: retained stock descTextId")
    sup_path = repo_root / "examples/restoration-of-grado/data/supports.json"
    grado_sup_owners = (
        {r["owner"]: r["symbol"] for r in json.loads(sup_path.read_text(encoding="utf-8"))["records"]}
        if sup_path.is_file()
        else {}
    )
    expected_elna_sd = grado_sup_owners.get("CHARACTER_MOULDER")
    if by_id["CHARACTER_MOULDER"].get("supportData") != expected_elna_sd:
        raise M4VerificationError(f"CHARACTER_MOULDER (Elna): unexpected supportData {by_id['CHARACTER_MOULDER'].get('supportData')!r}")
    m4_npc_names: dict[str, int] = {}
    for npc_cid, label in ((0x98, "CH09_DOCTOR"), (0x9A, "CH10_WITNESS"), (0x9C, "CH11_WAGON")):
        row = by_cid.get(npc_cid)
        if row is None:
            raise M4VerificationError(f"missing M4 friendly NPC characterId 0x{npc_cid:02X} ({label})")
        ntid = int(row.get("nameTextId", 0))
        if ntid == 615 or ntid < 3414:
            raise M4VerificationError(
                f"0x{npc_cid:02X} ({label}): inherited stock nameTextId {ntid} (must be != 615 and >= 3414)"
            )
        if int(row.get("descTextId", 0)) < 3414:
            raise M4VerificationError(f"0x{npc_cid:02X} ({label}): retained stock descTextId")
        m4_npc_names[label] = ntid
    return {
        "character_count": len(committed["characters"]),
        "m4_desc_and_portraits_verified": len(M4_PORTRAIT_SPECS),
        "m4_friendly_npc_names_verified": m4_npc_names,
    }


def check_native(repo_root: Path = REPO_ROOT) -> dict[str, Any]:
    cc = shutil.which("gcc") or shutil.which("cc")
    if not cc:
        raise M4VerificationError("host C compiler not found")
    with tempfile.TemporaryDirectory(prefix="grado-m4-native-") as td_str:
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
            raise M4VerificationError(f"textprocess failed: {cp_txt.stderr}")
        fb = td / "fb"
        (fb / "src/data").mkdir(parents=True, exist_ok=True)
        (fb / "src/data/chapter_settings.h").write_text("struct ROMChapterData CONST_DATA gChapterDataTable[0x50] = {};\n", encoding="ascii")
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
            repo_root / "examples/restoration-of-grado/m4/test_m4_medical_truth_ration.c",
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
                raise M4VerificationError(f"M4 host compile failed for {src.name}:\n{cp_c.stderr}")
            objs.append(str(obj))
        bin_path = td / "test_m4_medical_truth_ration"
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
            raise M4VerificationError(f"M4 host link failed:\n{cp_l.stderr}")
        cp_r = subprocess.run([str(bin_path)], cwd=repo_root, capture_output=True, text=True, check=False)
        if cp_r.returncode != 0:
            raise M4VerificationError(f"M4 native C suite failed (exit {cp_r.returncode}): {cp_r.stderr or cp_r.stdout}")
        return json.loads(cp_r.stdout.strip())


def _set_perm_flag(buf: bytearray, offset: int, flag: int) -> None:
    bit = flag - 101
    buf[offset + (bit // 8)] |= 1 << (bit % 8)


def _pack_game_save_unit(
    pid: int,
    jid: int,
    level: int,
    max_hp: int,
    items: tuple[int, ...],
    *,
    pow_: int = 28,
    skl: int = 28,
    spd: int = 28,
    def_: int = 24,
    res: int = 20,
    lck: int = 20,
    mov_bonus: int = 0,
    wpn_exp: int = 0xFB,
) -> bytes:
    """Pack a 0x24-byte struct GameSavePackedUnit matching src/bmsave.c."""
    bits = 0
    pos = 0

    def _put(val: int, width: int) -> None:
        nonlocal bits, pos
        bits |= (val & ((1 << width) - 1)) << pos
        pos += width

    _put(jid, 7)
    _put(level, 5)
    _put(0, 7)     # exp
    _put(0x3F, 6)  # xPos (-1)
    _put(0x3F, 6)  # yPos (-1)
    _put(0, 13)    # state flags (deployed, alive)
    _put(max_hp, 6)
    _put(pow_, 5)
    _put(skl, 5)
    _put(spd, 5)
    _put(def_, 5)
    _put(res, 5)
    _put(lck, 5)
    _put(0, 5)     # con_bonus
    _put(mov_bonus, 5)
    for i in range(5):
        _put(items[i] if i < len(items) else 0, 14)
    out = bytearray(0x24)
    out[0:20] = bits.to_bytes(20, "little")
    out[20] = pid
    out[21:29] = bytes([wpn_exp] * 8)
    return bytes(out)


def _build_m4_chapter_sram(
    base_bytes: bytes,
    sram_fixture_mod: Any,
    chapter_idx: int,
    *,
    gold: int = 2000,
    extra_perm_flags: tuple[int, ...] = (),
    roster: Sequence[bytes] | None = None,
    fast_options: bool = True,
) -> bytes:
    """Build a valid WriteGameSave-format slot-0 SRAM image on top of a ROM-stamped epoch-256 base."""
    img = bytearray(base_bytes)
    for slot in (3, 4):  # invalidate SAVE_ID_SUSPEND & SAVE_ID_SUSPEND_ALT
        info_off = 0x64 + slot * 0x10
        img[info_off : info_off + 0x10] = b"\x00" * 0x10
        img[info_off + 6] = 0xFF
    img[0x62] = 0
    img[0x63] = 0
    img[0x60:0x62] = b"\x00\x00"
    img[0x60:0x62] = sram_fixture_mod.sft.checksum16(bytes(img[:0x50])).to_bytes(2, "little")

    game = bytearray(0x0DC8)
    struct.pack_into("<I", game, 0x08, gold)
    game[0x0C] = 0
    game[0x0E] = chapter_idx
    game[0x14] = 0x00
    game[0x18] = 1
    game[0x1B] = 2      # CHAPTER_MODE_EIRIKA
    game[0x20:0x2B] = b"GRADO\x00\x00\x00\x00\x00\x00"
    if fast_options:
        game[0x40] = 0xE0  # PlaySt.config: textSpeed=3 (Max), gameSpeed=1 (Fast)
        game[0x42] = 0x02  # PlaySt.config: animationType=PLAY_ANIMCONF_OFF (Map anim)
    game[0x4A] = 2 << 1 # save_menu_type = 2 (direct chapter StartBattleMap)

    if roster is None:
        packed_roster = [
            _pack_game_save_unit(0x12, 0x3D, 20, 45, ((30 << 8) | 0x14, (3 << 8) | 0x6C)),  # Amelia
            _pack_game_save_unit(0x0D, 0x4A, 20, 35, ((20 << 8) | 0x4C, (15 << 8) | 0x4D)), # Natasha
            _pack_game_save_unit(0x1D, 0x35, 20, 50, ((30 << 8) | 0x19,)),                  # Duessel
            _pack_game_save_unit(0x1F, 0x2B, 20, 38, ((45 << 8) | 0x45,)),                  # Knoll
            _pack_game_save_unit(0x0E, 0x1F, 20, 48, ((30 << 8) | 0x19,)),                  # Cormag
        ]
    else:
        packed_roster = list(roster)
    for i, unit_bytes in enumerate(packed_roster):
        off = 0x4C + i * 0x24
        game[off : off + 0x24] = unit_bytes

    # Consistent #327 prior-chapter history (GUIDE_TRUTH=181 + CH00..CH08 producers/choices, RENAIS=FULL).
    base_perm_flags = (
        181,
        201, 202, 203, 140,
        204, 205, 206, 208, 142,
        209, 192,
        210, 146,
    )
    for fl in base_perm_flags + extra_perm_flags:
        _set_perm_flag(game, 0x0D6C, fl)

    img[0x3FC4 : 0x3FC4 + 0x0DC8] = game
    sram_fixture_mod._write_debug_save_block_info(img, 0, kind=0, offset=0x3FC4, size=0x0DC8)
    return bytes(img)


def _decode_sram_game0(sram_bytes: bytes, label: str) -> dict[str, Any]:
    """Validate SaveBlockInfo[0] checksum32 and decode persisted GameSaveBlock[0] state."""
    if len(sram_bytes) != 0x8000:
        raise M4VerificationError(f"{label}: invalid SRAM size {len(sram_bytes)}")
    magic32, magic16, kind, offset, size, stored_ck = struct.unpack_from("<IHBxHHI", sram_bytes, 0x64)
    if (magic32, magic16, kind, offset, size) != (0x00040624, 0x200A, 0, 0x3FC4, 0x0DC8):
        raise M4VerificationError(
            f"{label}: invalid slot-0 SaveBlockInfo ({magic32:#x}, {magic16:#x}, {kind}, {offset:#x}, {size:#x})"
        )
    game = sram_bytes[0x3FC4 : 0x3FC4 + 0x0DC8]
    words = struct.unpack(f"<{len(game) // 2}H", game)
    ck_add = sum(words) & 0xFFFF
    ck_xor = 0
    for w in words:
        ck_xor ^= w
    computed_ck = ck_add | (ck_xor << 16)
    if computed_ck != stored_ck:
        raise M4VerificationError(
            f"{label}: slot-0 SRAM checksum32 mismatch (stored=0x{stored_ck:08X} != computed=0x{computed_ck:08X})"
        )
    perm_buf = game[0x0D6C : 0x0D6C + 0x19]

    def _perm(flag: int) -> int:
        bit = flag - 101
        return (perm_buf[bit // 8] >> (bit % 8)) & 1

    def _onehot(first: int, bits: int) -> int:
        raw = 0
        for b in range(bits):
            if _perm(first + b):
                raw |= 1 << b
        if raw == 0:
            return 0
        if raw & (raw - 1):
            raise M4VerificationError(f"{label}: corrupt one-hot SRAM field at flag {first}: raw=0x{raw:X}")
        val = 1
        while raw > 1:
            raw >>= 1
            val += 1
        return val

    def _counter(first: int, bits: int) -> int:
        val = 0
        for b in range(bits):
            if _perm(first + b):
                val |= 1 << b
        return val

    return {
        "chapter_index": game[0x0E],
        "gold": struct.unpack_from("<I", game, 0x08)[0],
        "perm": _perm,
        "onehot": _onehot,
        "counter": _counter,
    }


class _InputBuilder:
    """Deterministic frame-input sequence builder for headless libmGBA scenarios."""

    def __init__(self, initial: Sequence[dict[str, Any]] = ()) -> None:
        self.frames: list[dict[str, Any]] = [dict(f) for f in initial]
        self.t: int = (self.frames[-1]["end"] + 10) if self.frames else 0

    def at(self, frame: int) -> "_InputBuilder":
        self.t = max(self.t, frame)
        return self

    def wait(self, duration: int) -> "_InputBuilder":
        self.t += duration
        return self

    def tap(self, key: str, *, hold: int = 4, gap: int = 24) -> "_InputBuilder":
        self.frames.append({"start": self.t, "end": self.t + hold, "keys": [key]})
        self.t += gap
        return self

    def move(self, dx: int, dy: int, *, gap: int = 14) -> "_InputBuilder":
        hk = "RIGHT" if dx > 0 else "LEFT"
        for _ in range(abs(dx)):
            self.tap(hk, hold=3, gap=gap)
        vk = "DOWN" if dy > 0 else "UP"
        for _ in range(abs(dy)):
            self.tap(vk, hold=3, gap=gap)
        return self

    def mark(self) -> int:
        frame = self.t
        self.t += 10
        return frame

    def end_turn_from_empty(self) -> "_InputBuilder":
        return self.tap("A", gap=32).tap("UP", gap=22).tap("A", gap=32)

    def post_chapter_save_slot0(self) -> "_InputBuilder":
        return self.tap("A", gap=100).tap("A", gap=100).tap("LEFT", gap=30).tap("A", gap=120).wait(600)


def _decode_unit_pids(
    probes: dict[str, int],
    array_sym: str,
    count: int,
    char_data_addr: int,
) -> list[int]:
    pids: list[int] = []
    for i in range(count):
        key = f"{array_sym.lower()}+0x{i * 0x48:x}"
        ptr = probes.get(key, 0)
        if ptr >= char_data_addr and (ptr - char_data_addr) % 0x34 == 0:
            pid = ((ptr - char_data_addr) // 0x34) + 1
            if 1 <= pid <= 0xFF:
                pids.append(pid)
    return pids


def _verify_grado_title_vram(probes: dict[str, int], label: str) -> None:
    if probes["0x06005000"] != 0:
        raise M4VerificationError(f"{label}: chapter title VRAM column 0 not blank")
    words = [probes[f"0x{addr:08x}"] for addr in (0x060050D0, 0x06005110, 0x06005150, 0x06005190)]
    if not any(w != 0 for w in words):
        raise M4VerificationError(f"{label}: chapter title VRAM glyphs all zero")
    # GradoChapterTitle_RemapRow exclusively emits 4bpp palette indices in {0, 1, 3, 6}.
    allowed_nibbles = {0, 1, 3, 6}
    for w in words:
        for shift in range(0, 32, 4):
            nib = (w >> shift) & 0xF
            if nib not in allowed_nibbles:
                raise M4VerificationError(
                    f"{label}: chapter title VRAM contained non-Grado nibble {nib} in 0x{w:08X} "
                    f"(indicates stock skirmish/fallback title leak)"
                )


def check_m4_emulator(
    rom_path: Path,
    elf_path: Path,
    *,
    repo_root: Path = REPO_ROOT,
) -> dict[str, Any]:
    """Run end-to-end live ARM7TDMI libmGBA M4 qualification scenarios:
      1. Clean blank-SRAM CH-00 -> CH-01 live boot & progression (stamps epoch-256 SRAM base)
         and verifies ROM gCharacterData localized nameTextId (!= 615, >= 3414) on 0x98/0x9A/0x9C.
      2. CH-09 main + negative control: title VRAM, Prep/Turn-1 rosters, real depot recapture
         (8,2) + Restore staff, Boss Agitator defeat -> CH-10 transition & persisted SRAM
         (MEDNET=STRONG); negative control with Natasha retired via real combat defeat-talk
         weakening persisted MEDNET to WEAK without Game Over.
      3. CH-10 main + negative control: title VRAM, Prep/Turn-1 rosters, real Weiss combat
         withdrawal + post-action AFEV cleanup, START-skip lock + B-block + CHOICE-TRUTH cancel
         then deliberate confirm (FULL) -> CH-11 transition & persisted SRAM; negative control
         with all 3 witnesses lost in combat collapsing directly to SEALED (no 3-way menu).
      4. CH-11 full chain: title VRAM, Prep Save -> Cold-Boot Reload -> Post-Prep Start Battle
         (+1,000G Renais subsidy strictly after Prep, once) -> Cold-Boot Suspend Resume ->
         Krahl defeat, grain wagon Rescue/Canto, blocked-Seize negative control before delivery,
         grain delivery, Seize, START-skip lock + B-block + CHOICE-RATION cancel then deliberate
         confirm (FRONTIER) -> CH-12 transition & persisted SRAM.
      5. CH-12 main + negative control: title VRAM, Prep/Turn-1 Saleh+Ewan join, real Turn-3
         and Turn-6 phantom summon waves under TRUTH=SEALED, Boss NewLyon defeat -> CHAPTER_E_14
         transition & persisted SRAM (CORES=4); negative control under TRUTH=FULL with Knoll
         retired via real combat defeat-talk + Turn-6 summon suppressed (CORES=3).
    """
    playtest_dir = repo_root / "tools/gba-playtest"
    playtest_tests_dir = playtest_dir / "tests"
    for extra in (playtest_dir, playtest_tests_dir):
        if str(extra) not in sys.path:
            sys.path.insert(0, str(extra))
    import gba_playtest  # type: ignore[import-not-found]
    import probe_bindings  # type: ignore[import-not-found]
    import sram_fixture  # type: ignore[import-not-found]

    if not rom_path.is_file() or not elf_path.is_file():
        raise M4VerificationError(f"missing ROM or ELF: {rom_path} / {elf_path}")

    resolver = probe_bindings.ElfSymbolResolver(elf_path)
    required_syms = [
        "gChapterDataTable",
        "gCharacterData",
        "gDefeatTalkList",
        "gBattleTalkList",
        "gGradoCh09Events",
        "gGradoCh10Events",
        "gGradoCh11Events",
        "gGradoCh12Events",
        "GetBattleMapKind",
        "GetChapterTitleWM",
        "GradoCh09_InitOpeningState",
        "GradoCh09_VisitReliefStation",
        "GradoCh09_ResetDepotFlagIfUnretaken",
        "GradoCh10_ApplyTruthChoice",
        "sGradoCh10PendingTruth",
        "GradoCh11_PayPostPrepSubsidy",
        "GradoCh11_CheckGrainDelivered",
        "GradoCh11_CheckConvoyLoss",
        "sGradoCh11PendingRation",
        "GradoCh12_SummonPhantomWave",
        "VendorCommandUsability",
    ]
    resolved_syms: dict[str, str] = {}
    for sym in required_syms:
        addr, _size = resolver(sym)
        if addr == 0:
            raise M4VerificationError(f"required M4 ELF symbol missing or zero: {sym}")
        resolved_syms[sym] = f"0x{addr:08X}"
    char_data_addr, _ = resolver("gCharacterData")

    with tempfile.TemporaryDirectory(prefix="grado-m4-emu-") as td_str:
        td = Path(td_str)
        backend_bin = td / "gba-playtest-backend"
        gba_playtest.build_backend(backend_bin)

        def _run_scen(
            name: str,
            frames: list[dict[str, Any]],
            checkpoints: list[dict[str, Any]],
            *,
            sram_in: Path,
            sram_out: Path | None = None,
        ) -> dict[str, dict[str, int]]:
            sp = td / f"{name}.json"
            sp.write_text(
                json.dumps({"schema_version": 1, "name": name, "frames": frames, "checkpoints": checkpoints}),
                encoding="utf-8",
            )
            scen = gba_playtest.load_scenario(sp, symbol_resolver=resolver)
            cap = gba_playtest.capture(
                rom_path,
                scen,
                sram_image=sram_in,
                sram_output=sram_out,
                backend_path=backend_bin,
                work_dir=td,
            )
            return {
                c["name"]: {pr["address"].lower(): int(pr["value"], 0) for pr in c["probes"]}
                for c in cap["checkpoints"]
            }

        blank_sram = td / "blank.sav"
        blank_sram.write_bytes(b"\xFF" * 0x8000)
        base_sram = td / "base_ch01.sav"

        # 1. Clean blank-SRAM boot -> CH-00 -> CH-01 progression (stamps real epoch-256 SRAM + EN locale).
        m1_ch00_clear = repo_root / "examples/restoration-of-grado/m1/scenarios/grado-m1-ch00-clear-to-ch02-prep.json"
        if not m1_ch00_clear.is_file():
            raise M4VerificationError(f"missing CH-00 clear input template: {m1_ch00_clear}")
        raw_scen = json.loads(m1_ch00_clear.read_text(encoding="utf-8"))
        intro_cp = next(c for c in raw_scen["checkpoints"] if "intro" in c["name"])
        final_cp = raw_scen["checkpoints"][-1]
        m4_scen_doc = dict(raw_scen)
        m4_scen_doc["name"] = "grado-m4-live-boot-progression"
        m4_scen_doc["checkpoints"] = [
            {
                "name": "ch01_intro_grado_title",
                "frame": intro_cp["frame"],
                "framebuffer": True,
                "probes": [
                    {"address": "gPlaySt+0x0E", "size": 1},
                    {"address": "0x0300525C", "size": 4},
                    {"address": "0x06005000", "size": 4},
                    {"address": "0x06005110", "size": 4},
                    {"address": "0x06005190", "size": 4},
                ],
            },
            {
                "name": "ch01_active_and_m4_rom_tables",
                "frame": final_cp["frame"],
                "framebuffer": True,
                "probes": [
                    {"address": "gPlaySt+0x0E", "size": 1},
                    {"address": "gBmMapSize", "size": 4},
                    {"address": "gUnitArrayBlue+0x08", "size": 1},
                    {"address": "gGradoCh09Events", "size": 4},
                    {"address": "gGradoCh10Events", "size": 4},
                    {"address": "gGradoCh11Events", "size": 4},
                    {"address": "gGradoCh12Events", "size": 4},
                    {"address": f"0x{char_data_addr + (0x98 - 1) * 0x34:08X}", "size": 2},
                    {"address": f"0x{char_data_addr + (0x9A - 1) * 0x34:08X}", "size": 2},
                    {"address": f"0x{char_data_addr + (0x9C - 1) * 0x34:08X}", "size": 2},
                ],
            },
        ]
        scen_path = td / "m4_live.json"
        scen_path.write_text(json.dumps(m4_scen_doc), encoding="utf-8")
        scen = gba_playtest.load_scenario(scen_path, symbol_resolver=resolver)
        cap = gba_playtest.capture(
            rom_path, scen, sram_image=blank_sram, sram_output=base_sram, backend_path=backend_bin, work_dir=td
        )
        by_cp = {
            c["name"]: {pr["address"].lower(): int(pr["value"], 0) for pr in c["probes"]}
            for c in cap["checkpoints"]
        }
        intro = by_cp["ch01_intro_grado_title"]
        active = by_cp["ch01_active_and_m4_rom_tables"]
        ch_idx = active["gplayst+0x0e"]
        map_sz = active["gbmmapsize"]
        map_w, map_h = map_sz & 0xFFFF, (map_sz >> 16) & 0xFFFF
        if intro["gplayst+0x0e"] != 1 or ch_idx != 1:
            raise M4VerificationError(f"live boot progression landed on chapter intro={intro['gplayst+0x0e']} active={ch_idx}")
        if intro["0x06005000"] != 0 or intro["0x06005110"] == 0 or intro["0x06005190"] == 0:
            raise M4VerificationError("CH-01 localized title VRAM check failed on M4 primary ROM")
        if (map_w, map_h) != (17, 12):
            raise M4VerificationError(f"CH-01 live map size {(map_w, map_h)} != (17, 12)")
        for ev_key in ("ggradoch09events", "ggradoch10events", "ggradoch11events", "ggradoch12events"):
            ptr = active[ev_key]
            if not (0x08000000 <= ptr < 0x0A000000):
                raise M4VerificationError(f"{ev_key} ROM event pointer invalid: 0x{ptr:08X}")
        live_npc_name_ids: dict[str, int] = {}
        for npc_cid, npc_lbl in ((0x98, "CH09_DOCTOR"), (0x9A, "CH10_WITNESS"), (0x9C, "CH11_WAGON")):
            addr_key = f"0x{char_data_addr + (npc_cid - 1) * 0x34:08x}"
            ntid = active[addr_key]
            if ntid == 615 or ntid < 3414:
                raise M4VerificationError(f"live ROM gCharacterData[0x{npc_cid:02X}] nameTextId={ntid} invalid")
            live_npc_name_ids[npc_lbl] = ntid

        base_bytes = base_sram.read_bytes()
        boot_to_prep_frames = [
            {"start": 90, "end": 95, "keys": ["A"]},
            {"start": 155, "end": 160, "keys": ["START"]},
            {"start": 220, "end": 225, "keys": ["A"]},
            {"start": 285, "end": 290, "keys": ["START"]},
            {"start": 700, "end": 705, "keys": ["A"]},
            {"start": 950, "end": 955, "keys": ["START"]},
            {"start": 1160, "end": 1165, "keys": ["A"]},
            {"start": 1260, "end": 1265, "keys": ["A"]},
            {"start": 1650, "end": 1655, "keys": ["START"]},
            {"start": 1750, "end": 1755, "keys": ["START"]},
            {"start": 1850, "end": 1855, "keys": ["START"]},
        ]
        boot_to_turn1_frames = boot_to_prep_frames + [
            {"start": 2250, "end": 2255, "keys": ["START"]},
        ]
        resume_frames = [
            {"start": 90, "end": 95, "keys": ["A"]},
            {"start": 155, "end": 160, "keys": ["START"]},
            {"start": 220, "end": 225, "keys": ["A"]},
            {"start": 285, "end": 290, "keys": ["START"]},
            {"start": 700, "end": 705, "keys": ["A"]},
            {"start": 950, "end": 955, "keys": ["START"]},
            {"start": 1100, "end": 1105, "keys": ["A"]},
            {"start": 1220, "end": 1225, "keys": ["A"]},
        ]

        title_probes = [
            {"address": "gPlaySt+0x0E", "size": 1},
            {"address": "gBmMapSize", "size": 4},
            {"address": "0x06005000", "size": 4},
            {"address": "0x060050D0", "size": 4},
            {"address": "0x06005110", "size": 4},
            {"address": "0x06005150", "size": 4},
            {"address": "0x06005190", "size": 4},
        ]

        def _roster_probes(blue_n: int, green_n: int, red_n: int) -> list[dict[str, Any]]:
            out: list[dict[str, Any]] = [
                {"address": "gPlaySt+0x0E", "size": 1},
                {"address": "gPlaySt+0x08", "size": 4},
                {"address": "gPlaySt+0x0F", "size": 1},
                {"address": "gPlaySt+0x10", "size": 2},
                {"address": "gPlaySt+0x14", "size": 1},
                {"address": "gBmMapSize", "size": 4},
                {"address": "0x03005254", "size": 4},
                {"address": "0x03005258", "size": 4},
                {"address": "0x0300525C", "size": 4},
                {"address": "0x03005260", "size": 4},
                {"address": "0x03005264", "size": 4},
                {"address": "0x03005270", "size": 4},
            ]
            for i in range(blue_n):
                out.append({"address": f"gUnitArrayBlue+0x{i * 0x48:X}", "size": 4})
                out.append({"address": f"gUnitArrayBlue+0x{i * 0x48 + 0x0C:X}", "size": 4})
            for i in range(green_n):
                out.append({"address": f"gUnitArrayGreen+0x{i * 0x48:X}", "size": 4})
                out.append({"address": f"gUnitArrayGreen+0x{i * 0x48 + 0x0C:X}", "size": 4})
                out.append({"address": f"gUnitArrayGreen+0x{i * 0x48 + 0x12:X}", "size": 2})
            for i in range(red_n):
                out.append({"address": f"gUnitArrayRed+0x{i * 0x48:X}", "size": 4})
            return out

        def _check_entry(
            label: str,
            cps: dict[str, dict[str, int]],
            exp_ch: int,
            exp_size: tuple[int, int],
            exp_blue: tuple[int, ...],
            exp_green: tuple[int, ...],
            exp_red: tuple[int, ...],
        ) -> tuple[list[int], list[int], list[int]]:
            t_cp, p_cp, t1_cp = cps["title"], cps["prep"], cps["turn1"]
            _verify_grado_title_vram(t_cp, label)
            t1_sz = (t1_cp["gbmmapsize"] & 0xFFFF, (t1_cp["gbmmapsize"] >> 16) & 0xFFFF)
            if t_cp["gplayst+0x0e"] != exp_ch or p_cp["gplayst+0x0e"] != exp_ch or t1_cp["gplayst+0x0e"] != exp_ch:
                raise M4VerificationError(
                    f"{label}: chapterIndex drifted ({t_cp['gplayst+0x0e']}, {p_cp['gplayst+0x0e']}, {t1_cp['gplayst+0x0e']})"
                )
            if t1_sz != exp_size:
                raise M4VerificationError(f"{label}: live map size {t1_sz} != {exp_size}")
            if (p_cp["gplayst+0x14"] & 0x10) != 0x10:
                raise M4VerificationError(f"{label}: did not enter EventScr_CommonPrep (st=0x{p_cp['gplayst+0x14']:02X})")
            if t1_cp["gplayst+0x10"] != 1 or (t1_cp["gplayst+0x14"] & 0x10) != 0:
                raise M4VerificationError(
                    f"{label}: did not reach Turn 1 Player Phase (turn={t1_cp['gplayst+0x10']} st=0x{t1_cp['gplayst+0x14']:02X})"
                )
            blue_pids = _decode_unit_pids(t1_cp, "gUnitArrayBlue", 8, char_data_addr)
            green_pids = _decode_unit_pids(t1_cp, "gUnitArrayGreen", 5, char_data_addr)
            red_pids = _decode_unit_pids(t1_cp, "gUnitArrayRed", 5, char_data_addr)
            for req_pid in exp_blue:
                if req_pid not in blue_pids:
                    raise M4VerificationError(f"{label}: missing expected Blue PID 0x{req_pid:02X} in {blue_pids}")
            if sorted(green_pids) != sorted(exp_green):
                raise M4VerificationError(f"{label}: live Green roster {green_pids} != {list(exp_green)}")
            if sorted(red_pids) != sorted(exp_red):
                raise M4VerificationError(f"{label}: live Red roster {red_pids} != {list(exp_red)}")
            return blue_pids, green_pids, red_pids

        # --- Scenario 2A & 2B: CH-09 Main (MEDNET=STRONG) & Natasha-Retire Control (MEDNET=WEAK) ---
        def _run_ch09(natasha_retires: bool) -> dict[str, Any]:
            label = "CH09_NATASHA_RETIRE" if natasha_retires else "CH09"
            nat = (
                _pack_game_save_unit(0x0D, 0x4A, 20, 10, ((20 << 8) | 0x4C,), pow_=1, skl=1, spd=0, def_=0, res=0, lck=0, mov_bonus=10)
                if natasha_retires
                else _pack_game_save_unit(0x0D, 0x4A, 20, 35, ((20 << 8) | 0x4C,))
            )
            roster = [
                _pack_game_save_unit(0x12, 0x3D, 20, 45, ((20 << 8) | 0x1C, (3 << 8) | 0x6C), mov_bonus=10),
                nat,
                _pack_game_save_unit(0x1D, 0x35, 20, 50, ((15 << 8) | 0x1D,), mov_bonus=9),
                _pack_game_save_unit(0x1F, 0x2B, 20, 38, ((45 << 8) | 0x45,)),
                _pack_game_save_unit(0x0E, 0x1F, 20, 48, ((15 << 8) | 0x1D,), mov_bonus=8),
            ]
            sav_in = td / f"{label.lower()}_in.sav"
            sav_out = td / f"{label.lower()}_out.sav"
            sav_in.write_bytes(_build_m4_chapter_sram(base_bytes, sram_fixture, 10, gold=2000, roster=roster))

            inp = _InputBuilder(boot_to_turn1_frames).at(2600)
            # Turn 1: Cormag (11,13) -> (11,3) kills Fighter (11,2)
            inp.move(1, 1).tap("A", gap=28).move(0, -10).tap("A", gap=100).tap("A", gap=28).tap("A", gap=28).tap("A", gap=28).wait(650)
            if not natasha_retires:
                # Duessel (9,13) -> (4,4) kills Brigand (4,2) w/ Spear; Amelia (10,12) -> (18,6) kills Revenant (18,4) w/ Spear (2-range!)
                inp.move(-2, 10).tap("A", gap=28).move(-5, -9).tap("A", gap=120).tap("A", gap=28).tap("A", gap=28).tap("A", gap=28).wait(650)
                inp.move(6, 8).tap("A", gap=28).move(8, -6).tap("A", gap=120).tap("A", gap=28).tap("A", gap=28).tap("A", gap=28).wait(650)
                inp.move(1, 0).end_turn_from_empty().wait(600)
            else:
                # Amelia (10,12) -> (18,6) kills Revenant (18,4) w/ Spear; weak Natasha (11,12) -> (4,6) falls to Brigand (4,2) on EP1!
                inp.move(-1, 9).tap("A", gap=28).move(8, -6).tap("A", gap=120).tap("A", gap=28).tap("A", gap=28).tap("A", gap=28).wait(650)
                inp.move(-7, 6).tap("A", gap=28).move(-7, -6).tap("A", gap=120).tap("UP", gap=24).tap("A", gap=36)
                inp.move(-1, 0).end_turn_from_empty().wait(320)
                for _ in range(6):
                    inp.tap("A", gap=80)
                inp.wait(700)
            cp_t2 = inp.mark()
            # Turn 2: cursor resets to Amelia (18,6); Cormag (11,3) -> (11,2) Wait -> triggers real EventScr_GradoCh09_RetakeDepot + Restore staff!
            if natasha_retires:
                inp.tap("B", gap=20)
            inp.move(-7, -3).tap("A", gap=28).move(0, -1).tap("A", gap=36).tap("UP", gap=24).tap("A", gap=80)
            inp.tap("START", gap=80).tap("A", gap=80).tap("A", gap=80).wait(200)
            cp_depot = inp.mark()
            if natasha_retires:
                # Duessel (9,13) -> (4,6) kills Brigand (4,5); Amelia (18,6) -> (17,4) kills Boss (17,3) w/ Spear
                inp.move(-2, 11).tap("A", gap=28).move(-5, -7).tap("A", gap=115).tap("A", gap=28).tap("A", gap=28).tap("A", gap=28).wait(650)
                inp.move(14, 0).tap("A", gap=28).move(-1, -2).tap("A", gap=90).tap("A", gap=28).tap("A", gap=28).tap("A", gap=28)
            else:
                # Amelia (18,6) -> (17,4) kills Boss (17,3) w/ Spear
                inp.move(7, 4).tap("A", gap=28).move(-1, -2).tap("A", gap=90).tap("A", gap=28).tap("A", gap=28).tap("A", gap=28)
            inp.wait(100)
            for _ in range(10):
                inp.tap("A", gap=70)
            inp.wait(700)
            for _ in range(5):
                inp.tap("A", gap=70)
            inp.wait(320)
            cp_mnc2 = inp.mark()
            inp.post_chapter_save_slot0()
            cp_saved = inp.mark()

            rp = _roster_probes(8, 5, 5) + [{"address": "gUnitArrayBlue+0x140", "size": 2}]
            cps = _run_scen(
                f"grado-m4-{label.lower()}",
                inp.frames,
                [
                    {"name": "title", "frame": 1520, "framebuffer": False, "probes": title_probes},
                    {"name": "prep", "frame": 2150, "framebuffer": False, "probes": rp},
                    {"name": "turn1", "frame": 2550, "framebuffer": False, "probes": rp},
                    {"name": "turn2", "frame": cp_t2, "framebuffer": False, "probes": rp},
                    {"name": "depot", "frame": cp_depot, "framebuffer": False, "probes": rp},
                    {"name": "mnc2", "frame": cp_mnc2, "framebuffer": False, "probes": rp},
                    {"name": "saved", "frame": cp_saved, "framebuffer": False, "probes": rp},
                ],
                sram_in=sav_in,
                sram_out=sav_out,
            )
            blue_pids, green_pids, red_pids = _check_entry(
                label, cps, 10, (22, 16), (0x12, 0x0D), (0x05, 0x13, 0x98, 0x98), (0x99, 0x99, 0x8B, 0x43)
            )
            t2_cp, dep_cp, sv_cp = cps["turn2"], cps["depot"], cps["saved"]
            if natasha_retires:
                if (t2_cp["0x03005258"] & 0x8000) == 0 or (t2_cp["gunitarrayblue+0x54"] & 0x4) == 0:
                    raise M4VerificationError(f"{label}: Natasha combat defeat-talk did not set RETREAT_NATASHA/US_DEAD")
                if t2_cp["gplayst+0x0e"] != 10 or t2_cp["gplayst+0x10"] != 2:
                    raise M4VerificationError(f"{label}: Natasha retreat disrupted Turn 2 progression")
            if (dep_cp["0x03005270"] & 0x00201400) != 0x00201400 or (dep_cp["gunitarrayblue+0x140"] & 0xFF) != 0x50:
                raise M4VerificationError(
                    f"{label}: depot recapture failed (chf=0x{dep_cp['0x03005270']:08X}, item2=0x{dep_cp['gunitarrayblue+0x140']:04X})"
                )
            if sv_cp["gplayst+0x0e"] != 11:
                raise M4VerificationError(f"{label}: chapter clear did not transition into CH-10 (ch={sv_cp['gplayst+0x0e']})")
            sram_st = _decode_sram_game0(sav_out.read_bytes(), label)
            exp_mednet = 3 if natasha_retires else 1
            if (
                sram_st["chapter_index"] != 11
                or sram_st["perm"](211) != 1
                or sram_st["perm"](180) != (1 if natasha_retires else 0)
                or sram_st["onehot"](195, 3) != exp_mednet
            ):
                raise M4VerificationError(
                    f"{label}: persisted SRAM mismatch (ch={sram_st['chapter_index']}, clear={sram_st['perm'](211)}, "
                    f"nat_ret={sram_st['perm'](180)}, mednet={sram_st['onehot'](195, 3)} != {exp_mednet})"
                )
            return {
                "chapter_index": 10,
                "map_size": [22, 16],
                "depot_recaptured_restore_item": f"0x{dep_cp['gunitarrayblue+0x140']:04X}",
                "natasha_retired_via_combat": natasha_retires,
                "persisted_next_chapter": sram_st["chapter_index"],
                "persisted_ch09_clear": sram_st["perm"](211),
                "persisted_mednet": sram_st["onehot"](195, 3),
                "blue_pids": [f"0x{x:02X}" for x in blue_pids],
                "green_pids": [f"0x{x:02X}" for x in green_pids],
                "red_pids": [f"0x{x:02X}" for x in red_pids],
            }

        # --- Scenario 3A: CH-10 Main (Weiss withdrawal + CHOICE-TRUTH cancel/confirm -> CH-11 SRAM) ---
        def _run_ch10_main() -> dict[str, Any]:
            label = "CH10"
            roster = [
                _pack_game_save_unit(0x12, 0x3D, 20, 45, ((15 << 8) | 0x1D, (3 << 8) | 0x6C), mov_bonus=6),
                _pack_game_save_unit(0x0D, 0x4A, 20, 35, ((20 << 8) | 0x4C,)),
                _pack_game_save_unit(0x1D, 0x35, 20, 50, ((15 << 8) | 0x1D,), mov_bonus=9),
                _pack_game_save_unit(0x1F, 0x2B, 20, 38, ((45 << 8) | 0x45,)),
                _pack_game_save_unit(0x0E, 0x1F, 20, 48, ((15 << 8) | 0x1D,), mov_bonus=8),
            ]
            sav_in = td / "ch10_main_in.sav"
            sav_out = td / "ch10_main_out.sav"
            sav_in.write_bytes(
                _build_m4_chapter_sram(base_bytes, sram_fixture, 11, gold=2000, extra_perm_flags=(211, 195), roster=roster)
            )
            inp = _InputBuilder(boot_to_turn1_frames).at(2600)
            # 1. Amelia (10,7) -> (10,12) defeats Weiss (10,13) -> WeissWithdraw + AFEV CleanupWeiss
            inp.tap("A", gap=28).move(0, 5).tap("A", gap=56).tap("A", gap=28).tap("A", gap=28).tap("A", gap=28)
            for f in (2960, 3040, 3120, 3200, 3280, 3400, 3550, 3700):
                inp.at(f).tap("A", gap=40)
            inp.at(4550)
            cp_weiss = inp.mark()
            # 2. Cormag (8,2) -> (2,11) defeats Myrmidon (2,12); Duessel (11,2) -> (16,11) defeats Shaman (16,12) -> DefeatAll!
            inp.move(-2, -10).tap("A", gap=28).move(-6, 9).tap("A", gap=120).tap("A", gap=28).tap("A", gap=28).tap("A", gap=28).wait(650)
            inp.move(9, -9).tap("A", gap=28).move(5, 9).tap("A", gap=120).tap("A", gap=28).tap("A", gap=28).tap("A", gap=28).wait(680)
            # 3. EventScr_GradoCh10_Ending: START skip protection -> B-block -> SEALED cancel -> FULL confirm!
            inp.tap("START", gap=80).tap("START", gap=80)
            cp_open = inp.mark()
            inp.tap("B", gap=50)
            cp_bblk = inp.mark()
            inp.tap("DOWN", gap=18).tap("DOWN", gap=18).tap("A", gap=80)
            cp_pend = inp.mark()
            inp.tap("A", gap=80).tap("B", gap=80)
            cp_canc = inp.mark()
            inp.tap("A", gap=80).tap("A", gap=80).tap("A", gap=80)
            cp_conf = inp.mark()
            inp.wait(60).tap("A", gap=80).tap("A", gap=80).wait(320)
            cp_mnc2 = inp.mark()
            inp.post_chapter_save_slot0()
            cp_saved = inp.mark()

            rp = _roster_probes(8, 5, 5) + [{"address": "sGradoCh10PendingTruth", "size": 2}]
            cps = _run_scen(
                "grado-m4-ch10-main",
                inp.frames,
                [
                    {"name": "title", "frame": 1520, "framebuffer": False, "probes": title_probes},
                    {"name": "prep", "frame": 2150, "framebuffer": False, "probes": rp},
                    {"name": "turn1", "frame": 2550, "framebuffer": False, "probes": rp},
                    {"name": "after_weiss", "frame": cp_weiss, "framebuffer": False, "probes": rp},
                    {"name": "truth_open", "frame": cp_open, "framebuffer": False, "probes": rp},
                    {"name": "truth_bblk", "frame": cp_bblk, "framebuffer": False, "probes": rp},
                    {"name": "truth_pend", "frame": cp_pend, "framebuffer": False, "probes": rp},
                    {"name": "truth_canc", "frame": cp_canc, "framebuffer": False, "probes": rp},
                    {"name": "truth_conf", "frame": cp_conf, "framebuffer": False, "probes": rp},
                    {"name": "mnc2", "frame": cp_mnc2, "framebuffer": False, "probes": rp},
                    {"name": "saved", "frame": cp_saved, "framebuffer": False, "probes": rp},
                ],
                sram_in=sav_in,
                sram_out=sav_out,
            )
            blue_pids, green_pids, red_pids = _check_entry(
                label, cps, 11, (22, 16), (0x12, 0x1F), (0x9A, 0x9A, 0x9A), (0x9B, 0x9B, 0x53)
            )
            aw = cps["after_weiss"]
            if aw["gunitarrayred+0x90"] != 0 or (aw["0x03005264"] & 0x1000) == 0 or (aw["0x03005270"] & 0x04040000) != 0x04040000:
                raise M4VerificationError(f"{label}: Weiss combat withdrawal / AFEV cleanup failed")
            if (
                cps["truth_open"]["sgradoch10pendingtruth"] != 0
                or ((cps["truth_open"]["0x03005254"] >> 15) & 7) != 0
                or cps["truth_bblk"]["sgradoch10pendingtruth"] != 0
                or cps["truth_pend"]["sgradoch10pendingtruth"] != 3
                or ((cps["truth_pend"]["0x03005254"] >> 15) & 7) != 0
                or cps["truth_canc"]["sgradoch10pendingtruth"] != 0
                or ((cps["truth_canc"]["0x03005254"] >> 15) & 7) != 0
                or ((cps["truth_conf"]["0x03005254"] >> 15) & 7) != 1
            ):
                raise M4VerificationError(f"{label}: CHOICE-TRUTH skip/B-block/cancel/confirm contract failed")
            if cps["saved"]["gplayst+0x0e"] != 12:
                raise M4VerificationError(f"{label}: chapter clear did not transition into CH-11")
            sram_st = _decode_sram_game0(sav_out.read_bytes(), label)
            if (
                sram_st["chapter_index"] != 12
                or sram_st["gold"] != 2500
                or sram_st["perm"](212) != 1
                or sram_st["perm"](273) != 1
                or sram_st["counter"](255, 2) != 3
                or sram_st["onehot"](148, 3) != 1
            ):
                raise M4VerificationError(f"{label}: persisted CH-10 SRAM state mismatch")
            return {
                "chapter_index": 11,
                "map_size": [22, 16],
                "weiss_withdrawn_and_cleaned": True,
                "choice_truth_cancel_then_confirm": "FULL",
                "persisted_next_chapter": sram_st["chapter_index"],
                "persisted_gold": sram_st["gold"],
                "persisted_truth": sram_st["onehot"](148, 3),
                "persisted_witnesses_safe": sram_st["counter"](255, 2),
                "blue_pids": [f"0x{x:02X}" for x in blue_pids],
                "green_pids": [f"0x{x:02X}" for x in green_pids],
                "red_pids": [f"0x{x:02X}" for x in red_pids],
            }

        # --- Scenario 3B: CH-10 Negative Control (All 3 witnesses lost -> forced SEALED, no menu) ---
        def _run_ch10_witness_collapse() -> dict[str, Any]:
            label = "CH10_WITNESS_COLLAPSE"
            roster = [
                _pack_game_save_unit(0x12, 0x3D, 20, 45, ((15 << 8) | 0x1D,), mov_bonus=8),
                _pack_game_save_unit(0x0D, 0x4A, 20, 35, ((20 << 8) | 0x4C,)),
                _pack_game_save_unit(0x1D, 0x35, 20, 50, ((15 << 8) | 0x1D,), mov_bonus=9),
                _pack_game_save_unit(0x1F, 0x2B, 20, 38, ((45 << 8) | 0x45,)),
                _pack_game_save_unit(0x0E, 0x1F, 20, 48, ((15 << 8) | 0x1D,), mov_bonus=8),
            ]
            sav_in = td / "ch10_wit_in.sav"
            sav_out = td / "ch10_wit_out.sav"
            sav_in.write_bytes(
                _build_m4_chapter_sram(base_bytes, sram_fixture, 11, gold=2000, extra_perm_flags=(211, 195), roster=roster)
            )
            inp = _InputBuilder(boot_to_turn1_frames).at(2600)
            inp.tap("A", gap=28).move(0, 5).tap("A", gap=56).tap("A", gap=28).tap("A", gap=28).tap("A", gap=28)
            for f in (2960, 3040, 3120, 3200, 3280, 3400, 3550, 3700):
                inp.at(f).tap("A", gap=40)
            inp.at(4550)
            # End Turn 1, then retreat Amelia (10,12) -> (10,2) on Turn 2 so Assassins kill all 3 Witnesses organically!
            inp.move(-1, 0).end_turn_from_empty().wait(1400)
            inp.tap("A", gap=28).move(0, -10).tap("A", gap=90).tap("UP", gap=24).tap("A", gap=40)
            inp.move(2, 0).end_turn_from_empty().wait(1400)
            inp.move(2, 0).end_turn_from_empty().wait(1400)
            inp.move(2, 0).end_turn_from_empty().wait(1400)
            inp.move(2, 0).end_turn_from_empty().wait(1400)
            cp_0wit = inp.mark()
            # Turn 5: cursor on Amelia (10,2); Duessel (11,2) -> (11,4) kills (10,4), Cormag (8,2) -> (9,5) kills (10,5)
            inp.move(1, 0).tap("A", gap=28).move(0, 2).tap("A", gap=44).tap("A", gap=28).tap("A", gap=28).tap("A", gap=28).wait(650)
            inp.move(-3, -2).tap("A", gap=28).move(1, 3).tap("A", gap=52).tap("A", gap=28).tap("A", gap=28).tap("A", gap=28).wait(650)
            cp_nomenu = inp.mark()
            for _ in range(4):
                inp.tap("A", gap=80)
            inp.wait(320)
            inp.post_chapter_save_slot0()
            cp_saved = inp.mark()

            rp = _roster_probes(5, 3, 3) + [{"address": "sGradoCh10PendingTruth", "size": 2}]
            cps = _run_scen(
                "grado-m4-ch10-witness-collapse",
                inp.frames,
                [
                    {"name": "t3_0wit", "frame": cp_0wit, "framebuffer": False, "probes": rp},
                    {"name": "nomenu", "frame": cp_nomenu, "framebuffer": False, "probes": rp},
                    {"name": "saved", "frame": cp_saved, "framebuffer": False, "probes": rp},
                ],
                sram_in=sav_in,
                sram_out=sav_out,
            )
            if _decode_unit_pids(cps["t3_0wit"], "gUnitArrayGreen", 3, char_data_addr):
                raise M4VerificationError(f"{label}: expected 0 surviving witnesses on Turn 3")
            if cps["nomenu"]["sgradoch10pendingtruth"] != 0 or ((cps["nomenu"]["0x03005254"] >> 15) & 7) != 4:
                raise M4VerificationError(f"{label}: witness-loss ending did not skip menu & force SEALED")
            sram_st = _decode_sram_game0(sav_out.read_bytes(), label)
            if (
                sram_st["chapter_index"] != 12
                or sram_st["perm"](212) != 1
                or sram_st["counter"](255, 2) != 0
                or sram_st["onehot"](148, 3) != 3
            ):
                raise M4VerificationError(f"{label}: persisted witness-collapse SRAM mismatch")
            return {
                "surviving_witnesses": 0,
                "choice_menu_skipped": True,
                "persisted_truth": sram_st["onehot"](148, 3),
                "persisted_next_chapter": sram_st["chapter_index"],
            }

        # --- Scenario 4: CH-11 Full Chain (Prep Save -> Cold Reload -> Post-Prep +1000G Once ->
        #     Cold Suspend/Resume -> Krahl defeat -> Blocked Seize -> Delivery -> CHOICE-RATION -> CH-12 SRAM) ---
        def _run_ch11_chain() -> dict[str, Any]:
            label = "CH11"
            roster = [
                _pack_game_save_unit(0x12, 0x3D, 20, 45, ((15 << 8) | 0x1D,), mov_bonus=10),
                _pack_game_save_unit(0x0D, 0x4A, 20, 35, ((20 << 8) | 0x4C,)),
                _pack_game_save_unit(0x1D, 0x35, 20, 50, ((15 << 8) | 0x1D,), mov_bonus=9),
                _pack_game_save_unit(0x1F, 0x2B, 20, 38, ((45 << 8) | 0x45,)),
                _pack_game_save_unit(0x0E, 0x1F, 20, 48, ((15 << 8) | 0x1D,), mov_bonus=9),
            ]
            ch11_seed = td / "ch11_seed.sav"
            ch11_seed.write_bytes(
                _build_m4_chapter_sram(
                    base_bytes, sram_fixture, 12, gold=2000, extra_perm_flags=(211, 195, 212, 148), roster=roster
                )
            )
            ch11_prep_saved = td / "ch11_prep_saved.sav"
            ch11_prep_save_frames = boot_to_prep_frames + [
                {"start": 2200, "end": 2205, "keys": ["UP"]},
                {"start": 2240, "end": 2245, "keys": ["A"]},
                {"start": 2400, "end": 2405, "keys": ["A"]},
                {"start": 2480, "end": 2485, "keys": ["LEFT"]},
                {"start": 2520, "end": 2525, "keys": ["A"]},
            ]
            rp11 = _roster_probes(8, 3, 4) + [{"address": "sGradoCh11PendingRation", "size": 2}]
            cps_11a = _run_scen(
                "grado-m4-ch11-prep-save",
                ch11_prep_save_frames,
                [
                    {"name": "title", "frame": 1520, "framebuffer": False, "probes": title_probes},
                    {"name": "prep_before_save", "frame": 2150, "framebuffer": False, "probes": rp11},
                    {"name": "prep_after_save", "frame": 2750, "framebuffer": False, "probes": rp11},
                ],
                sram_in=ch11_seed,
                sram_out=ch11_prep_saved,
            )
            _verify_grado_title_vram(cps_11a["title"], label)
            if cps_11a["prep_before_save"]["gplayst+0x08"] != 2000 or cps_11a["prep_after_save"]["gplayst+0x08"] != 2000:
                raise M4VerificationError("CH11: Renais subsidy leaked BEFORE EventScr_CommonPrep returned")
            if (cps_11a["prep_before_save"]["0x03005270"] & 0x00020000) != 0:
                raise M4VerificationError("CH11: EVFLAG_TMP(18) unexpectedly set before Prep exit")
            if ch11_prep_saved.read_bytes() == ch11_seed.read_bytes():
                raise M4VerificationError("CH11: Prep Save did not update SRAM")

            ch11_turn1_sus = td / "ch11_turn1_suspend.sav"
            ch11_reload_frames = boot_to_turn1_frames + [
                {"start": 2500, "end": 2505, "keys": ["START"]},
                {"start": 2700, "end": 2705, "keys": ["START"]},
            ]
            cps_11b = _run_scen(
                "grado-m4-ch11-reload-battle",
                ch11_reload_frames,
                [
                    {"name": "reloaded_prep", "frame": 2150, "framebuffer": False, "probes": rp11},
                    {"name": "turn1", "frame": 2850, "framebuffer": False, "probes": rp11},
                ],
                sram_in=ch11_prep_saved,
                sram_out=ch11_turn1_sus,
            )
            rp_cp, t1_cp = cps_11b["reloaded_prep"], cps_11b["turn1"]
            if rp_cp["gplayst+0x0e"] != 12 or rp_cp["gplayst+0x08"] != 2000 or (rp_cp["gplayst+0x14"] & 0x10) != 0x10:
                raise M4VerificationError(f"CH11: Prep reload invalid (gold={rp_cp['gplayst+0x08']}, st=0x{rp_cp['gplayst+0x14']:02X})")
            t1_sz = (t1_cp["gbmmapsize"] & 0xFFFF, (t1_cp["gbmmapsize"] >> 16) & 0xFFFF)
            if t1_cp["gplayst+0x0e"] != 12 or t1_sz != (26, 17) or t1_cp["gplayst+0x10"] != 1:
                raise M4VerificationError(f"CH11: Turn 1 battle entry invalid (ch={t1_cp['gplayst+0x0e']}, size={t1_sz})")
            if t1_cp["gplayst+0x08"] != 3000 or (t1_cp["0x03005270"] & 0x01020000) != 0x01020000:
                raise M4VerificationError(
                    f"CH11: post-Prep subsidy failed (gold={t1_cp['gplayst+0x08']} != 3000, chflg=0x{t1_cp['0x03005270']:08X})"
                )
            ch11_green = _decode_unit_pids(t1_cp, "gUnitArrayGreen", 3, char_data_addr)
            ch11_red = _decode_unit_pids(t1_cp, "gUnitArrayRed", 4, char_data_addr)
            if sorted(ch11_green) != [0x9C, 0x9C] or sorted(ch11_red) != [0x5A, 0x8B, 0x9D]:
                raise M4VerificationError(f"CH11: live Green/Red roster mismatch (green={ch11_green}, red={ch11_red})")
            wagon0_hp = t1_cp["gunitarraygreen+0x12"]
            if (wagon0_hp & 0xFF, (wagon0_hp >> 8) & 0xFF) != (25, 25):
                raise M4VerificationError(f"CH11: MEDNET=STRONG wagon HP 0x{wagon0_hp:04X} != (25, 25)")

            # Cold-Boot Suspend Resume -> continue directly through Krahl defeat, blocked Seize, delivery,
            # CHOICE-RATION cancel/confirm, and CH-12 transition + persisted SRAM!
            ch11_cleared_sav = td / "ch11_cleared.sav"
            inp = _InputBuilder(resume_frames).at(1650)
            cp_resumed = inp.mark()
            inp.at(1750)
            # 1. Duessel (1,7) -> (12,8) defeats Krahl (14,8) at 2-range w/ Spear
            inp.move(-1, -1, gap=18).tap("A", gap=28).move(11, 1, gap=18).tap("A", gap=115).tap("A", gap=28).tap("A", gap=28).tap("A", gap=28)
            inp.wait(100)
            for _ in range(10):
                inp.tap("A", gap=65)
            inp.wait(600)
            # 2. Amelia (2,8) -> (13,8) Wait; Cormag (1,9) -> (3,8) Rescues Wagon0 (4,8) -> Canto to (14,8) Wait
            inp.move(-10, 0, gap=18).tap("A", gap=28).move(11, 0, gap=18).tap("A", gap=115).tap("UP", gap=24).tap("A", gap=40)
            inp.move(-12, 1, gap=18).tap("A", gap=28).move(2, -1, gap=18).tap("A", gap=44).tap("A", gap=32).tap("A", gap=60)
            inp.move(11, 0, gap=18).tap("A", gap=105).tap("UP", gap=24).tap("A", gap=40)
            inp.move(0, -1, gap=18).end_turn_from_empty().wait(2000)
            # 3. Turn 2 negative control: Amelia (13,8) -> (24,8) Seize BEFORE grain delivery -> BLOCKED!
            inp.tap("A", gap=28).move(11, 0, gap=18).tap("A", gap=115).tap("A", gap=80).tap("START", gap=80).wait(100)
            cp_sz_blk = inp.mark()
            # 4. Cormag carrying Wagon0 flies (14,8) -> (23,8) Wait; dismiss GrainDelivered notice; End Turn 2 -> Turn 3 Amelia Seizes (24,8)!
            inp.move(-10, 0, gap=18).tap("A", gap=28).move(9, 0, gap=18).tap("A", gap=95).tap("UP", gap=24).tap("A", gap=80)
            inp.tap("START", gap=80).tap("A", gap=80).wait(80)
            inp.move(0, -1, gap=18).end_turn_from_empty().wait(700)
            inp.tap("A", gap=28).tap("A", gap=36).tap("A", gap=80).wait(140)
            # 5. EventScr_GradoCh11_Ending: START skip lock -> B-block -> CAPITAL cancel -> FRONTIER confirm!
            inp.tap("START", gap=80).tap("START", gap=80)
            cp_ropen = inp.mark()
            inp.tap("B", gap=50)
            cp_rblk = inp.mark()
            inp.tap("A", gap=80)
            cp_rpend = inp.mark()
            inp.tap("A", gap=80).tap("B", gap=80)
            cp_rcanc = inp.mark()
            inp.tap("DOWN", gap=18).tap("A", gap=80).tap("A", gap=80).tap("A", gap=80)
            cp_rconf = inp.mark()
            inp.wait(60).tap("A", gap=80).tap("A", gap=80).wait(320)
            inp.post_chapter_save_slot0()
            cp_saved = inp.mark()

            cps_11c = _run_scen(
                "grado-m4-ch11-resume-and-clear",
                inp.frames,
                [
                    {"name": "resumed", "frame": cp_resumed, "framebuffer": False, "probes": rp11},
                    {"name": "sz_blk", "frame": cp_sz_blk, "framebuffer": False, "probes": rp11},
                    {"name": "r_open", "frame": cp_ropen, "framebuffer": False, "probes": rp11},
                    {"name": "r_blk", "frame": cp_rblk, "framebuffer": False, "probes": rp11},
                    {"name": "r_pend", "frame": cp_rpend, "framebuffer": False, "probes": rp11},
                    {"name": "r_canc", "frame": cp_rcanc, "framebuffer": False, "probes": rp11},
                    {"name": "r_conf", "frame": cp_rconf, "framebuffer": False, "probes": rp11},
                    {"name": "saved", "frame": cp_saved, "framebuffer": False, "probes": rp11},
                ],
                sram_in=ch11_turn1_sus,
                sram_out=ch11_cleared_sav,
            )
            res11 = cps_11c["resumed"]
            res11_sz = (res11["gbmmapsize"] & 0xFFFF, (res11["gbmmapsize"] >> 16) & 0xFFFF)
            if (
                res11["gplayst+0x0e"] != 12
                or res11_sz != (26, 17)
                or res11["gplayst+0x08"] != 3000
                or res11["gplayst+0x10"] != 1
                or (res11["0x03005270"] & 0x01020000) != 0x01020000
                or res11["gunitarraygreen+0x12"] != 0x1919
            ):
                raise M4VerificationError(f"CH11: Suspend/Resume recovery mismatch: {res11}")
            if cps_11c["sz_blk"]["gplayst+0x0e"] != 12 or (cps_11c["sz_blk"]["0x03005270"] & 0x4) != 0:
                raise M4VerificationError("CH11: Seize unexpectedly succeeded before grain delivery")
            if (
                (cps_11c["r_open"]["0x03005270"] & 0x00200204) != 0x00200204
                or cps_11c["r_open"]["sgradoch11pendingration"] != 0
                or ((cps_11c["r_open"]["0x03005254"] >> 18) & 7) != 0
                or cps_11c["r_blk"]["sgradoch11pendingration"] != 0
                or cps_11c["r_pend"]["sgradoch11pendingration"] != 1
                or ((cps_11c["r_pend"]["0x03005254"] >> 18) & 7) != 0
                or cps_11c["r_canc"]["sgradoch11pendingration"] != 0
                or ((cps_11c["r_canc"]["0x03005254"] >> 18) & 7) != 0
                or ((cps_11c["r_conf"]["0x03005254"] >> 18) & 7) != 2
            ):
                raise M4VerificationError("CH11: CHOICE-RATION skip/B-block/cancel/confirm contract failed")
            if cps_11c["saved"]["gplayst+0x0e"] != 13:
                raise M4VerificationError("CH11: chapter clear did not transition into CH-12")
            sram_st = _decode_sram_game0(ch11_cleared_sav.read_bytes(), label)
            if (
                sram_st["chapter_index"] != 13
                or sram_st["gold"] != 5000
                or sram_st["perm"](213) != 1
                or sram_st["perm"](274) != 1
                or sram_st["onehot"](151, 3) != 2
            ):
                raise M4VerificationError("CH11: persisted SRAM mismatch after chapter clear")
            return {
                "chapter_index": 12,
                "map_size": list(t1_sz),
                "prep_save_reload_gold": rp_cp["gplayst+0x08"],
                "post_prep_turn1_gold": t1_cp["gplayst+0x08"],
                "suspend_resumed_gold": res11["gplayst+0x08"],
                "mednet_strong_wagon_hp": [25, 25],
                "seize_blocked_before_delivery": True,
                "choice_ration_cancel_then_confirm": "FRONTIER",
                "persisted_next_chapter": sram_st["chapter_index"],
                "persisted_gold": sram_st["gold"],
                "persisted_ration": sram_st["onehot"](151, 3),
                "persisted_krahl_dead": sram_st["perm"](274),
                "green_pids": [f"0x{x:02X}" for x in ch11_green],
                "red_pids": [f"0x{x:02X}" for x in ch11_red],
            }

        # --- Scenario 5A & 5B: CH-12 Main (TRUTH=SEALED, T3+T6 summons, CORES=4) &
        #     Negative Control (TRUTH=FULL, Knoll combat retirement, T6 suppressed, CORES=3) ---
        def _run_ch12(retire_knoll: bool) -> dict[str, Any]:
            label = "CH12_CORE_RETIRE" if retire_knoll else "CH12"
            truth_flag = 148 if retire_knoll else 150
            knoll = (
                _pack_game_save_unit(0x1F, 0x2B, 20, 10, ((45 << 8) | 0x45,), pow_=1, skl=1, spd=0, def_=0, res=0, lck=0, mov_bonus=9)
                if retire_knoll
                else _pack_game_save_unit(0x1F, 0x2B, 20, 40, ((45 << 8) | 0x45,))
            )
            roster = [
                _pack_game_save_unit(0x12, 0x3D, 20, 48, ((15 << 8) | 0x1D,), mov_bonus=9),
                _pack_game_save_unit(0x0D, 0x4A, 20, 40, ((20 << 8) | 0x4C,)),
                _pack_game_save_unit(0x1D, 0x35, 20, 52, ((15 << 8) | 0x1D,), mov_bonus=9),
                knoll,
                _pack_game_save_unit(0x0E, 0x1F, 20, 50, ((15 << 8) | 0x1D,), mov_bonus=9),
            ]
            sav_in = td / f"{label.lower()}_in.sav"
            sav_out = td / f"{label.lower()}_out.sav"
            sav_in.write_bytes(
                _build_m4_chapter_sram(
                    base_bytes,
                    sram_fixture,
                    13,
                    gold=3000,
                    extra_perm_flags=(211, 195, 212, truth_flag, 213, 152),
                    roster=roster,
                )
            )
            ch12_boot_to_turn1_frames = boot_to_prep_frames + [
                {"start": 1950, "end": 1955, "keys": ["START"]},
                {"start": 2050, "end": 2055, "keys": ["START"]},
                {"start": 2350, "end": 2355, "keys": ["START"]},
            ]
            inp = _InputBuilder(ch12_boot_to_turn1_frames).at(2600)
            # Turn 1: Duessel (10,15) -> (9,8) defeats Mogall (9,7)
            inp.move(-1, 1).tap("A", gap=28).move(-1, -7).tap("A", gap=90).tap("A", gap=28).tap("A", gap=28).tap("A", gap=28).wait(650)
            if retire_knoll:
                # Weak Knoll (11,15) -> (15,8) Wait -> EP1 Bonewalker (15,7) defeats Knoll via real defeat-talk!
                inp.move(2, 7).tap("A", gap=28).move(4, -7).tap("A", gap=105).tap("UP", gap=24).tap("A", gap=40)
                inp.move(-1, 0).end_turn_from_empty().wait(260)
                for _ in range(3):
                    inp.tap("A", gap=80)
                inp.wait(860)
                cp_t2 = inp.mark()
                # Turn 2: Cormag (12,15) -> (15,8) defeats Bonewalker (16,8)
                inp.move(1, 1).tap("A", gap=28).move(3, -7).tap("A", gap=100).tap("A", gap=28).tap("A", gap=28).tap("A", gap=28).wait(650)
                inp.move(-1, 0).end_turn_from_empty().wait(600)
            else:
                # Cormag (12,15) -> (15,8) defeats Bonewalker (15,7)
                inp.move(3, 7).tap("A", gap=28).move(3, -7).tap("A", gap=100).tap("A", gap=28).tap("A", gap=28).tap("A", gap=28).wait(650)
                inp.move(-1, 0).end_turn_from_empty().wait(500)
                cp_t2 = inp.mark()
                inp.move(0, -1).end_turn_from_empty().wait(500)
            # Turn 3 Red Phase: EventScr_GradoCh12_Turn3 summons 2 live Phantoms!
            inp.move(0, -1).end_turn_from_empty().wait(220)
            cp_t3_live = inp.mark()
            inp.tap("START", gap=80).tap("A", gap=80).wait(800)
            # Turns 4..6 -> Turn 6 Red Phase: EventScr_GradoCh12_Turn6 summons under SEALED, suppressed under FULL!
            for _ in range(3):
                inp.move(0, -1).end_turn_from_empty().wait(1100)
            cp_t7 = inp.mark()
            # Turn 7: Amelia (11,14) -> (12,3) defeats Boss NewLyon (12,2) -> EVFLAG_DEFEAT_BOSS -> AFEV -> Ending!
            inp.tap("A", gap=28).move(1, -11).tap("A", gap=115).tap("A", gap=28).tap("A", gap=28).tap("A", gap=28).wait(100)
            for _ in range(10):
                inp.tap("A", gap=70)
            inp.wait(700)
            for _ in range(6):
                inp.tap("A", gap=70)
            inp.wait(350)
            inp.post_chapter_save_slot0()
            cp_saved = inp.mark()

            rp = _roster_probes(8, 5, 5)
            cps = _run_scen(
                f"grado-m4-{label.lower()}",
                inp.frames,
                [
                    {"name": "title", "frame": 1520, "framebuffer": False, "probes": title_probes},
                    {"name": "prep", "frame": 2150, "framebuffer": False, "probes": rp},
                    {"name": "turn1", "frame": 2550, "framebuffer": False, "probes": rp},
                    {"name": "turn2", "frame": cp_t2, "framebuffer": False, "probes": rp},
                    {"name": "t3_summon", "frame": cp_t3_live, "framebuffer": False, "probes": rp},
                    {"name": "t7_post_s6", "frame": cp_t7, "framebuffer": False, "probes": rp},
                    {"name": "saved", "frame": cp_saved, "framebuffer": False, "probes": rp},
                ],
                sram_in=sav_in,
                sram_out=sav_out,
            )
            blue_pids, green_pids, red_pids = _check_entry(
                label, cps, 13, (24, 17), (0x12, 0x1F, 0x17, 0x18), (), (0x9E, 0x9E, 0x57)
            )
            if (cps["turn1"]["0x03005270"] & 0x40) == 0:
                raise M4VerificationError(f"{label}: GRADO_FLAG_CH12_EWAN not set on Saleh/Ewan join")
            if retire_knoll:
                if (cps["turn2"]["0x03005258"] & 0x1000) == 0 or cps["turn2"]["gplayst+0x0e"] != 13:
                    raise M4VerificationError(f"{label}: Knoll combat defeat-talk did not set RETREAT_KNOLL cleanly")
            t3_reds = _decode_unit_pids(cps["t3_summon"], "gUnitArrayRed", 5, char_data_addr)
            if len(t3_reds) != 3 or (cps["t3_summon"]["0x03005270"] & 0x00200100) != 0x00200100:
                raise M4VerificationError(
                    f"{label}: Turn-3 phantom summon failed (reds={t3_reds}, chf=0x{cps['t3_summon']['0x03005270']:08X})"
                )
            t6_flag_set = (cps["t7_post_s6"]["0x03005270"] & 0x00400000) != 0
            if retire_knoll and t6_flag_set:
                raise M4VerificationError(f"{label}: Turn-6 summon was NOT suppressed under TRUTH=FULL")
            if (not retire_knoll) and (not t6_flag_set):
                raise M4VerificationError(f"{label}: Turn-6 summon did NOT fire under TRUTH=SEALED")
            if cps["saved"]["gplayst+0x0e"] != 14:
                raise M4VerificationError(f"{label}: CH-12 clear did not transition into CHAPTER_E_14 (14)")
            sram_st = _decode_sram_game0(sav_out.read_bytes(), label)
            exp_cores = 3 if retire_knoll else 4
            if (
                sram_st["chapter_index"] != 14
                or sram_st["perm"](214) != 1
                or sram_st["perm"](275) != 1
                or sram_st["perm"](276) != 1
                or sram_st["perm"](177) != (1 if retire_knoll else 0)
                or sram_st["counter"](257, 3) != exp_cores
            ):
                raise M4VerificationError(
                    f"{label}: persisted CH-12 SRAM mismatch (cores={sram_st['counter'](257, 3)} != {exp_cores})"
                )
            return {
                "chapter_index": 13,
                "map_size": [24, 17],
                "turn3_live_summoned_reds": len(t3_reds),
                "turn6_summon_fired": t6_flag_set,
                "knoll_retired_via_combat": retire_knoll,
                "persisted_next_chapter": sram_st["chapter_index"],
                "persisted_ch12_clear": sram_st["perm"](214),
                "persisted_denial_cores": sram_st["counter"](257, 3),
                "blue_pids": [f"0x{x:02X}" for x in blue_pids],
                "green_pids": [f"0x{x:02X}" for x in green_pids],
                "red_pids": [f"0x{x:02X}" for x in red_pids],
            }

        with concurrent.futures.ThreadPoolExecutor(max_workers=7) as pool:
            futs = {
                "CH09": pool.submit(_run_ch09, False),
                "CH09_NATASHA_RETIRE": pool.submit(_run_ch09, True),
                "CH10": pool.submit(_run_ch10_main),
                "CH10_WITNESS_COLLAPSE": pool.submit(_run_ch10_witness_collapse),
                "CH11": pool.submit(_run_ch11_chain),
                "CH12": pool.submit(_run_ch12, False),
                "CH12_CORE_RETIRE": pool.submit(_run_ch12, True),
            }
            m4_chapters_report = {k: fut.result() for k, fut in futs.items()}

        return {
            "status": "ok",
            "live_chapter_index": ch_idx,
            "live_map_size": [map_w, map_h],
            "ch00_clear_word": f"0x{intro['0x0300525c']:08X}",
            "m4_elf_symbols_verified": len(resolved_syms),
            "live_m4_npc_name_text_ids": live_npc_name_ids,
            "m4_live_chapters": m4_chapters_report,
            "m4_event_group_rom_ptrs": {
                k: f"0x{active[k]:08X}"
                for k in ("ggradoch09events", "ggradoch10events", "ggradoch11events", "ggradoch12events")
            },
        }


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Restoration of Grado M4 (#332) crisis-arc verifier")
    sub = parser.add_subparsers(dest="cmd", required=True)
    for c in ("check-maps", "check-portraits", "check-roster", "check-native", "check-all"):
        sub.add_parser(c)
    p_emu = sub.add_parser("check-m4-emulator")
    p_emu.add_argument("--rom", type=Path, required=True)
    p_emu.add_argument("--elf", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        if args.cmd == "check-maps": res = check_maps()
        elif args.cmd == "check-portraits": res = check_portraits()
        elif args.cmd == "check-roster": res = check_roster()
        elif args.cmd == "check-native": res = check_native()
        elif args.cmd == "check-m4-emulator": res = check_m4_emulator(args.rom, args.elf)
        else:
            res = {"maps": check_maps(), "portraits": check_portraits(), "roster": check_roster(), "native": check_native()}
    except M4VerificationError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(res, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
