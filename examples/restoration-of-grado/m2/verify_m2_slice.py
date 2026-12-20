#!/usr/bin/env python3
"""M2 early-campaign verifier for Restoration of Grado (#330 / TC-GRADO-M2-001).

Exercises real M2 (CH-01 / CH-03 / CH-04) contracts without mocks:
  1. Real map terrain & coordinate walkability on committed CH01.mar (17x12),
     CH03.mar (17x13), and CH04.mar (18x13) decoded through TileConfiguration1,
     plus zero committed .bin artifacts under graphics/map/layout/grado/.
  2. Strict 4-bit indexed PNG + tRNS index-0 transparency + PLTE == .pal +
     assets/manifest.json ownership check for all 6 new M2 authored original
     portrait packages (Reva=9, Rein=15, Garr=50, Hagen=51, Kahn=52, Baldric=56).
  3. Deterministic characters.json roster & portrait/attribute binding check.
  4. Native C gameplay suite compiling and linking the real M2 providers and
     event hooks (ch00..ch04_events.c, native_flags.c, bmdifficulty.c, bmmenu.c,
     chapterdata.c, chapter_title.c, data_battlequotes.c, data_event_trigger.c,
     bmsave.c, bmsave-lib.c, and #327 state) covering TEST-CH01-MAIN,
     TEST-CH03-MAIN, TEST-CH04-MAIN, TEST-RETREAT-ALL, and TEST-SOFTLOCK.
  5. Live ARM7TDMI libmGBA target-ROM verification proving zero-SRAM-patch
     organic CH-00 -> CH-01 progression (Grado CH-01 title VRAM + CH01 17x12 map
     + zero skirmish trap) and live CH-01 / CH-03 / CH-04 chapter title & map
     integrity on the built 32 MiB release ROM.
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
import zlib
from pathlib import Path
from typing import Any, Sequence

REPO_ROOT = Path(__file__).resolve().parents[3]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))


class M2VerificationError(RuntimeError):
    """Raised when any Restoration of Grado M2 acceptance criterion fails."""


M2_PORTRAIT_SPECS: dict[str, tuple[int, str, str]] = {
    "reva": (9, "CHARACTER_ROSS", "UI-NAME-CHAR-REVA"),
    "rein": (15, "CHARACTER_INNES", "UI-NAME-CHAR-REIN"),
    "garr": (50, "CHARACTER_BONE", "UI-NAME-BOSS-CH01-GARR"),
    "hagen": (51, "CHARACTER_BAZBA", "UI-NAME-BOSS-CH04-HAGEN"),
    "kahn": (52, "CHARACTER_SAAR", "UI-NAME-NPC-CH03-KAHN"),
    "baldric": (56, "CHARACTER_TIRADO", "UI-NAME-CHAR-BALDRIC"),
}


def _load_terrain_constants(repo_root: Path) -> dict[str, int]:
    src = (repo_root / "include/constants/terrains.h").read_text(encoding="utf-8")
    out: dict[str, int] = {}
    for m in re.finditer(r"\b(TERRAIN_[A-Z0-9_]+)\s*=\s*(0x[0-9a-fA-F]+|\d+)", src):
        out[m.group(1)] = int(m.group(2), 0)
    return out


def _load_tileconfig1_terrains(repo_root: Path) -> bytes:
    src_s = repo_root / "graphics/map/TileConfiguration1.S"
    if not src_s.is_file():
        raise M2VerificationError(f"missing {src_s}")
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
        raise M2VerificationError(f"{src_s} yielded {len(values)} terrain entries (expected 1024)")
    return bytes(values)


def _decode_mar(mar_path: Path, json_path: Path, exp_w: int, exp_h: int) -> list[list[int]]:
    meta = json.loads(json_path.read_text(encoding="utf-8"))
    if meta.get("width") != exp_w or meta.get("height") != exp_h:
        raise M2VerificationError(
            f"{json_path.name}: expected {exp_w}x{exp_h}, got {meta.get('width')}x{meta.get('height')}"
        )
    raw = mar_path.read_bytes()
    if len(raw) != exp_w * exp_h * 2:
        raise M2VerificationError(
            f"{mar_path.name}: expected {exp_w * exp_h * 2} bytes, got {len(raw)}"
        )
    grid: list[list[int]] = []
    for y in range(exp_h):
        row = []
        for x in range(exp_w):
            # scripts/mar_to_map.py shifts each MAR u16 right by 3; metatile index is in bits [11:2].
            v = struct.unpack_from("<H", raw, (y * exp_w + x) * 2)[0] >> 3
            row.append((v >> 2) & 0x3FF)
        grid.append(row)
    return grid


def _extract_unit_coords(c_source: str) -> list[tuple[str, int, int]]:
    """Extract all (array_name, xPosition, yPosition) from struct UnitDefinition initializers
    and runtime-populated UnitDefinition wave assignments, independent of field order or radix."""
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
                            raise M2VerificationError(
                                f"{cur_arr}: UnitDefinition entry missing xPosition or yPosition"
                            )
                        out.append((cur_arr, int(xm.group(1), 0), int(ym.group(1), 0)))
                    entry_start = None
            idx += 1

    # Also capture procedural UnitDefinition wave assignments (e.g. wave[n].xPosition = ...; wave[n].yPosition = ...;).
    dyn_re = re.compile(
        r"(\w+)\s*\[\s*[^\]]+\s*\]\.xPosition\s*=\s*(-?(?:0[xX][0-9a-fA-F]+|\d+))\s*;\s*"
        r"\1\s*\[\s*[^\]]+\s*\]\.yPosition\s*=\s*(-?(?:0[xX][0-9a-fA-F]+|\d+))\s*;"
    )
    for m_dyn in dyn_re.finditer(stripped):
        out.append((f"{m_dyn.group(1)}[dynamic]", int(m_dyn.group(2), 0), int(m_dyn.group(3), 0)))
    return out


def check_maps(repo_root: Path = REPO_ROOT) -> dict[str, Any]:
    """Verify CH01 (17x12), CH03 (17x13), CH04 (18x13) maps, every real UnitDefinition spawn,
    interactive landmarks, and infantry BFS reachability against TileConfiguration1."""
    terrains = _load_terrain_constants(repo_root)
    tc1 = _load_tileconfig1_terrains(repo_root)
    impassable = {
        terrains[k]
        for k in (
            "TERRAIN_NONE",
            "TERRAIN_THICKET",
            "TERRAIN_MOUNTAIN",
            "TERRAIN_PEAK",
            "TERRAIN_FENCE_REGULAR",
            "TERRAIN_WALL_REGULAR",
            "TERRAIN_WALL_DAMAGED",
            "TERRAIN_DOOR",
            "TERRAIN_ROOF",
            "TERRAIN_CLIFF",
            "TERRAIN_SEA",
            "TERRAIN_LAKE",
            "TERRAIN_FENCE_32",
            "TERRAIN_BRACE",
            "TERRAIN_MAST",
        )
    }

    layout_dir = repo_root / "graphics/map/layout/grado"
    stray_bins: list[str] = []
    if (repo_root / ".git").exists():
        cp_git = subprocess.run(
            ["git", "ls-files", "graphics/map/layout/grado/*.bin"],
            cwd=repo_root,
            capture_output=True,
            text=True,
            check=False,
        )
        stray_bins = [ln.strip() for ln in cp_git.stdout.splitlines() if ln.strip()]
        if stray_bins:
            raise M2VerificationError(f"forbidden committed .bin map artifact(s): {stray_bins}")

    def _bfs_reachable(w: int, h: int, grid: list[list[int]], start: tuple[int, int]) -> set[tuple[int, int]]:
        sx, sy = start
        if not (0 <= sx < w and 0 <= sy < h) or tc1[grid[sy][sx]] in impassable:
            return set()
        seen = {(sx, sy)}
        q = [(sx, sy)]
        while q:
            cx, cy = q.pop(0)
            for nx, ny in ((cx - 1, cy), (cx + 1, cy), (cx, cy - 1), (cx, cy + 1)):
                if 0 <= nx < w and 0 <= ny < h and (nx, ny) not in seen:
                    if tc1[grid[ny][nx]] not in impassable:
                        seen.add((nx, ny))
                        q.append((nx, ny))
        return seen

    def _validate_chapter(
        label: str, w: int, h: int, grid: list[list[int]], src_path: Path
    ) -> dict[str, Any]:
        coords = _extract_unit_coords(src_path.read_text(encoding="utf-8"))
        if not coords:
            raise M2VerificationError(f"{label}: no UnitDefinition coordinates found in {src_path}")
        by_arr: dict[str, list[tuple[int, int]]] = {}
        for arr_name, x, y in coords:
            if not (0 <= x < w and 0 <= y < h):
                raise M2VerificationError(f"{label} {arr_name}: out-of-bounds spawn ({x},{y}) for {w}x{h}")
            tid = tc1[grid[y][x]]
            if tid in impassable:
                raise M2VerificationError(
                    f"{label} {arr_name}: spawn ({x},{y}) lands on impassable terrain 0x{tid:02X}"
                )
            by_arr.setdefault(arr_name, []).append((x, y))
        for arr_name, pts in by_arr.items():
            if not arr_name.endswith("[dynamic]") and len(pts) != len(set(pts)):
                raise M2VerificationError(f"{label} {arr_name}: duplicate unit coordinates in {pts}")
        return {"width": w, "height": h, "unit_definitions_checked": len(coords), "arrays": len(by_arr)}

    src_dir = repo_root / "examples/restoration-of-grado/src"

    # CH-01 (17x12): validate every real spawn + villages (5,4)/(11,7) + reachability from Amelia (2,2).
    ch01 = _decode_mar(layout_dir / "CH01.mar", layout_dir / "CH01.json", 17, 12)
    r01 = _validate_chapter("CH01", 17, 12, ch01, src_dir / "ch01_events.c")
    for x, y, label in [(5, 4, "V1"), (11, 7, "V2")]:
        tid = tc1[ch01[y][x]]
        if tid not in (terrains["TERRAIN_VILLAGE_REGULAR"], terrains["TERRAIN_VILLAGE_CLOSED"], terrains["TERRAIN_HOUSE"]):
            raise M2VerificationError(f"CH01 {label} ({x},{y}) terrain=0x{tid:02X} is not village/house")
    ch01_reach = _bfs_reachable(17, 12, ch01, (2, 2))
    for lbl, pt in (("V1", (5, 4)), ("V2", (11, 7)), ("Boss Garr", (15, 4))):
        if pt not in ch01_reach:
            raise M2VerificationError(f"CH01 Amelia (2,2) cannot traverse to {lbl} {pt}")

    # CH-03 (17x13): validate every real spawn + Banner (8,2) + reachability from Amelia (7,10).
    ch03 = _decode_mar(layout_dir / "CH03.mar", layout_dir / "CH03.json", 17, 13)
    r03 = _validate_chapter("CH03", 17, 13, ch03, src_dir / "ch03_events.c")
    if tc1[ch03[2][8]] in impassable:
        raise M2VerificationError(f"CH03 Banner (8,2) sits on impassable terrain 0x{tc1[ch03[2][8]]:02X}")
    ch03_reach = _bfs_reachable(17, 13, ch03, (7, 10))
    for lbl, pt in (("Banner", (8, 2)), ("Kahn", (3, 2)), ("Baldric", (8, 1))):
        if pt not in ch03_reach:
            raise M2VerificationError(f"CH03 Amelia (7,10) cannot traverse to {lbl} {pt}")

    # CH-04 (18x13): validate every real spawn + Escape (0,3..5), Village (9,5), House (5,10), Chest (14,3).
    ch04 = _decode_mar(layout_dir / "CH04.mar", layout_dir / "CH04.json", 18, 13)
    r04 = _validate_chapter("CH04", 18, 13, ch04, src_dir / "ch04_events.c")
    for y in (3, 4, 5):
        if tc1[ch04[y][0]] in impassable:
            raise M2VerificationError(f"CH04 escape tile (0,{y}) is impassable")
    if tc1[ch04[5][9]] != terrains["TERRAIN_VILLAGE_REGULAR"]:
        raise M2VerificationError(f"CH04 Village (9,5) terrain=0x{tc1[ch04[5][9]]:02X} != TERRAIN_VILLAGE_REGULAR")
    if tc1[ch04[10][5]] != terrains["TERRAIN_HOUSE"]:
        raise M2VerificationError(f"CH04 House (5,10) terrain=0x{tc1[ch04[10][5]]:02X} != TERRAIN_HOUSE")
    if tc1[ch04[3][14]] != terrains["TERRAIN_CHEST_FULL"]:
        raise M2VerificationError(f"CH04 Chest (14,3) terrain=0x{tc1[ch04[3][14]]:02X} != TERRAIN_CHEST_FULL")
    ch04_reach = _bfs_reachable(18, 13, ch04, (2, 4))
    for lbl, pt in (
        ("Escape (0,3)", (0, 3)),
        ("Escape (0,4)", (0, 4)),
        ("Escape (0,5)", (0, 5)),
        ("Village", (9, 5)),
        ("House", (5, 10)),
        ("Chest", (14, 3)),
        ("Rein", (13, 8)),
        ("Boss Hagen", (9, 1)),
    ):
        if pt not in ch04_reach:
            raise M2VerificationError(f"CH04 Amelia (2,4) cannot traverse to {lbl} {pt}")

    return {
        "ch01": {**r01, "villages": [[5, 4], [11, 7]]},
        "ch03": {**r03, "banner": [8, 2]},
        "ch04": {**r04, "escape_tiles": [[0, 3], [0, 4], [0, 5]]},
        "stray_bins": stray_bins,
    }


def _parse_png_chunks(data: bytes) -> dict[bytes, bytes]:
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        raise M2VerificationError("invalid PNG signature")
    pos = 8
    chunks: dict[bytes, bytes] = {}
    idat_parts: list[bytes] = []
    while pos + 12 <= len(data):
        length = struct.unpack_from(">I", data, pos)[0]
        if pos + 12 + length > len(data):
            raise M2VerificationError("truncated PNG chunk")
        ctype = data[pos + 4 : pos + 8]
        cdata = data[pos + 8 : pos + 8 + length]
        if ctype == b"IDAT":
            idat_parts.append(cdata)
        else:
            chunks[ctype] = cdata
        pos += 12 + length
    if idat_parts:
        chunks[b"IDAT"] = b"".join(idat_parts)
    return chunks


def _paeth_predictor(a: int, b: int, c: int) -> int:
    p = a + b - c
    pa = abs(p - a)
    pb = abs(p - b)
    pc = abs(p - c)
    if pa <= pb and pa <= pc:
        return a
    if pb <= pc:
        return b
    return c


def _decode_4bit_indexed_png(chunks: Mapping[bytes, bytes], width: int, height: int) -> bytes:
    """Decode a non-interlaced 4-bit indexed PNG into 1-byte-per-pixel palette indices (stdlib only)."""
    ihdr = chunks.get(b"IHDR", b"")
    if len(ihdr) != 13:
        raise M2VerificationError("malformed IHDR")
    w, h, bit_depth, color_type, compression, filter_method, interlace = struct.unpack_from(
        ">IIBBBBB", ihdr, 0
    )
    if (w, h, bit_depth, color_type, compression, filter_method, interlace) != (
        width, height, 4, 3, 0, 0, 0
    ):
        raise M2VerificationError(
            f"expected non-interlaced {width}x{height} 4-bit indexed PNG, got "
            f"{w}x{h} bd={bit_depth} ct={color_type} comp={compression} filt={filter_method} ilace={interlace}"
        )
    idat = chunks.get(b"IDAT", b"")
    if not idat:
        raise M2VerificationError("missing PNG IDAT payload")
    raw = zlib.decompress(idat)
    row_bytes = (width + 1) // 2
    stride = 1 + row_bytes
    if len(raw) != height * stride:
        raise M2VerificationError(
            f"decompressed PNG size {len(raw)} != expected {height * stride}"
        )
    prev = bytearray(row_bytes)
    pixels = bytearray(width * height)
    for y in range(height):
        row_off = y * stride
        ftype = raw[row_off]
        cur = bytearray(row_bytes)
        for i in range(row_bytes):
            val = raw[row_off + 1 + i]
            left = cur[i - 1] if i > 0 else 0
            up = prev[i]
            up_left = prev[i - 1] if i > 0 else 0
            if ftype == 0:
                cur[i] = val
            elif ftype == 1:
                cur[i] = (val + left) & 0xFF
            elif ftype == 2:
                cur[i] = (val + up) & 0xFF
            elif ftype == 3:
                cur[i] = (val + ((left + up) >> 1)) & 0xFF
            elif ftype == 4:
                cur[i] = (val + _paeth_predictor(left, up, up_left)) & 0xFF
            else:
                raise M2VerificationError(f"unsupported PNG scanline filter type {ftype}")
        out_off = y * width
        for i, packed in enumerate(cur):
            x = i * 2
            pixels[out_off + x] = (packed >> 4) & 0x0F
            if x + 1 < width:
                pixels[out_off + x + 1] = packed & 0x0F
        prev = cur
    return bytes(pixels)


def _crop_indexed_bytes(pixels: bytes, width: int, x0: int, y0: int, x1: int, y1: int) -> bytes:
    return b"".join(pixels[y * width + x0 : y * width + x1] for y in range(y0, y1))


def check_portraits(repo_root: Path = REPO_ROOT) -> dict[str, Any]:
    """Verify all 6 new M2 authored portrait PNGs (4-bit indexed, tRNS, PLTE==.pal,
    1-based FE8 anchor/frame alignment, and unstored outer-column bounds) & manifest entries."""
    manifest = json.loads(
        (repo_root / "examples/restoration-of-grado/assets/manifest.json").read_text(encoding="utf-8")
    )
    manifest_ids = {rec["id"] for rec in manifest.get("assets", [])}

    verified: dict[str, int] = {}
    for slug, (pid, _char_id, _msg_id) in M2_PORTRAIT_SPECS.items():
        pdir = repo_root / "graphics/portraits/grado" / slug
        png_path = pdir / f"{slug}.png"
        pal_path = pdir / f"{slug}.pal"
        meta_path = pdir / "metadata.json"
        if not png_path.is_file() or not pal_path.is_file() or not meta_path.is_file():
            raise M2VerificationError(f"missing portrait asset files under {pdir}")
        chunks = _parse_png_chunks(png_path.read_bytes())
        ihdr = chunks.get(b"IHDR", b"")
        if len(ihdr) != 13:
            raise M2VerificationError(f"{png_path}: malformed IHDR")
        w, h, bit_depth, color_type = struct.unpack_from(">IIBB", ihdr, 0)
        if (w, h, bit_depth, color_type) != (128, 112, 4, 3):
            raise M2VerificationError(
                f"{png_path}: expected 128x112 4-bit indexed PNG, got {w}x{h} bd={bit_depth} ct={color_type}"
            )
        plte = chunks.get(b"PLTE", b"")
        if len(plte) != 48:
            raise M2VerificationError(f"{png_path}: expected 48-byte 16-color PLTE, got {len(plte)}")
        trns = chunks.get(b"tRNS", b"")
        if not trns or trns[0] != 0:
            raise M2VerificationError(f"{png_path}: missing tRNS index-0 transparency")
        # Verify JASC-PAL matches PLTE byte-for-byte.
        pal_lines = [ln.strip() for ln in pal_path.read_text(encoding="ascii").splitlines() if ln.strip()]
        if pal_lines[:3] != ["JASC-PAL", "0100", "16"] or len(pal_lines) != 19:
            raise M2VerificationError(f"{pal_path}: invalid JASC-PAL 16-color format")
        for idx in range(16):
            r, g, b = (int(tok) for tok in pal_lines[3 + idx].split())
            pr, pg, pb = plte[idx * 3 : idx * 3 + 3]
            if (r, g, b) != (pr, pg, pb):
                raise M2VerificationError(f"{png_path}: PLTE[{idx}] {(pr,pg,pb)} != .pal {(r,g,b)}")

        # Verify metadata anchors and FE8 frame alignment (v1: 80x72 1-based; v2: 96x80 direct).
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        if meta.get("portraitId") != pid:
            raise M2VerificationError(f"{meta_path}: expected portraitId {pid}, got {meta.get('portraitId')}")
        if meta.get("blinkKind") != "FACE_BLINK_NORMAL":
            raise M2VerificationError(f"{meta_path}: unexpected blinkKind {meta.get('blinkKind')!r}")
        if meta.get("alias") != {"mode": "generated", "components": {}}:
            raise M2VerificationError(f"{meta_path}: unexpected alias {meta.get('alias')!r}")
        ex, ey = meta["anchors"]["eyes"]
        mx, my = meta["anchors"]["mouth"]
        frames = meta.get("frames", {})
        is_v2 = (frames.get("main") == [0, 0, 96, 80])
        if is_v2:
            if not (2 <= ex <= 6 and 2 <= mx <= 6 and 0 <= ey <= 7 and 0 <= my <= 7):
                raise M2VerificationError(f"{meta_path}: out-of-range v2 anchors eyes={[ex, ey]} mouth={[mx, my]}")
        else:
            if not (1 <= ex <= 7 and 1 <= mx <= 7 and 0 <= ey <= 7 and 0 <= my <= 7):
                raise M2VerificationError(f"{meta_path}: out-of-range anchors eyes={[ex, ey]} mouth={[mx, my]}")
        if my - ey < 2:
            raise M2VerificationError(
                f"{meta_path}: blink and mouth 32x16 frames overlap (eyes={[ex, ey]}, mouth={[mx, my]})"
            )

        pixels = _decode_4bit_indexed_png(chunks, 128, 112)
        ax_e = ex * 8 if is_v2 else (ex - 1) * 8
        ax_m = mx * 8 if is_v2 else (mx - 1) * 8
        main_eye = _crop_indexed_bytes(pixels, 128, ax_e, ey * 8, ax_e + 32, ey * 8 + 16)
        main_mouth = _crop_indexed_bytes(pixels, 128, ax_m, my * 8, ax_m + 32, my * 8 + 16)
        if is_v2:
            eye_open = _crop_indexed_bytes(pixels, 128, 96, 48, 128, 64)
            eye_closed = _crop_indexed_bytes(pixels, 128, 96, 64, 128, 80)
            mouth_closed = _crop_indexed_bytes(pixels, 128, 0, 80, 32, 96)
            mouth_open = _crop_indexed_bytes(pixels, 128, 32, 80, 64, 96)
            minimug = _crop_indexed_bytes(pixels, 128, 96, 16, 128, 48)
        else:
            eye_open = _crop_indexed_bytes(pixels, 128, 0, 72, 32, 88)
            eye_closed = _crop_indexed_bytes(pixels, 128, 32, 72, 64, 88)
            mouth_closed = _crop_indexed_bytes(pixels, 128, 64, 72, 96, 88)
            mouth_open = _crop_indexed_bytes(pixels, 128, 96, 72, 128, 88)
            minimug = _crop_indexed_bytes(pixels, 128, 80, 0, 112, 32)

        if mouth_closed != main_mouth:
            raise M2VerificationError(
                f"{png_path}: mouthClosed patch differs from main-face crop at anchor "
                f"({ax_m}, {my * 8}) for mouth={[mx, my]}"
            )
        if mouth_open == mouth_closed:
            raise M2VerificationError(f"{png_path}: mouthOpen patch must differ from mouthClosed")
        if eye_open == main_eye:
            raise M2VerificationError(f"{png_path}: eyeOpen (half-blink) patch must differ from main eye crop")
        if eye_closed == main_eye:
            raise M2VerificationError(f"{png_path}: eyeClosed (full-blink) patch must differ from main eye crop")
        if eye_open == eye_closed:
            raise M2VerificationError(f"{png_path}: eyeOpen and eyeClosed patches must be distinct")
        for label, eye_patch in (("eyeOpen", eye_open), ("eyeClosed", eye_closed)):
            diff_px = sum(a != b for a, b in zip(main_eye, eye_patch))
            border_diff = sum(
                1
                for py in range(16)
                for px in range(32)
                if (py in (0, 15) or px in (0, 31))
                and main_eye[py * 32 + px] != eye_patch[py * 32 + px]
            )
            if diff_px > 128 or border_diff > 8:
                raise M2VerificationError(
                    f"{png_path}: {label} patch misaligned against main eye crop at "
                    f"({ax_e}, {ey * 8}) for eyes={[ex, ey]} (diff={diff_px}/512, border_diff={border_diff})"
                )
        if not any(px != 0 for px in minimug):
            raise M2VerificationError(f"{png_path}: minimug frame is empty")
        if is_v2:
            for y in range(48):
                if any(_crop_indexed_bytes(pixels, 128, 0, y, 16, y + 1)):
                    raise M2VerificationError(f"{png_path}: non-zero pixels in unstored left strip x=0..15, y={y}")
                if any(_crop_indexed_bytes(pixels, 128, 80, y, 96, y + 1)):
                    raise M2VerificationError(f"{png_path}: non-zero pixels in unstored right strip x=80..95, y={y}")
            if any(_crop_indexed_bytes(pixels, 128, 72, 0, 80, 8)):
                raise M2VerificationError(f"{png_path}: tile (9,0) must be blank for shared TSA 0x07")
            if not any(_crop_indexed_bytes(pixels, 128, 0, 79, 96, 80)):
                raise M2VerificationError(f"{png_path}: bottom row y=79 must be non-empty (flush baseline)")
        else:
            for y in range(48):
                if any(_crop_indexed_bytes(pixels, 128, 0, y, 8, y + 1)):
                    raise M2VerificationError(f"{png_path}: non-zero pixels in unstored left strip x=0..7, y={y}")
                if any(_crop_indexed_bytes(pixels, 128, 72, y, 80, y + 1)):
                    raise M2VerificationError(f"{png_path}: non-zero pixels in unstored right strip x=72..79, y={y}")
            if any(_crop_indexed_bytes(pixels, 128, 64, 0, 72, 8)):
                raise M2VerificationError(f"{png_path}: tile (8,0) must be blank for shared TSA 0x07")

        rec_id = f"GRADO_{slug.upper()}_PORTRAIT"
        if rec_id not in manifest_ids:
            raise M2VerificationError(f"manifest.json missing asset record {rec_id}")
        verified[slug] = pid

    return {"m2_portraits_verified": verified, "manifest_asset_count": len(manifest_ids)}


def _extract_unit_specs(c_source: str) -> list[tuple[str, str, str, list[str]]]:
    """Extract (array_name, charIndex, classIndex, items[]) from struct UnitDefinition initializers."""
    stripped = re.sub(r"/\*.*?\*/", " ", c_source, flags=re.DOTALL)
    stripped = re.sub(r"//[^\n]*", " ", stripped)
    out: list[tuple[str, str, str, list[str]]] = []
    arr_re = re.compile(r"struct\s+UnitDefinition\s+(\w+)\s*\[\s*\]\s*=\s*\{")
    char_re = re.compile(r"\.charIndex\s*=\s*([A-Z0-9_]+|0[xX][0-9a-fA-F]+|\d+)")
    cls_re = re.compile(r"\.classIndex\s*=\s*([A-Z0-9_]+)")
    items_re = re.compile(r"\.items\s*=\s*\{([^}]*)\}")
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
                    cm = char_re.search(entry_body)
                    clm = cls_re.search(entry_body)
                    if cm is not None and clm is not None:
                        im = items_re.search(entry_body)
                        items = (
                            [tok.strip() for tok in im.group(1).split(",") if tok.strip() and tok.strip() != "0"]
                            if im is not None
                            else []
                        )
                        out.append((cur_arr, cm.group(1), clm.group(1), items))
                    entry_start = None
            idx += 1
    return out


def check_roster(repo_root: Path = REPO_ROOT) -> dict[str, Any]:
    """Verify characters.json matches build_grado_characters.py, has zero inherited supports,
    aligns defaultClass/baseRanks/loadout with CH-01/03/04 UnitDefinitions, and computes exact
    effective stats (class_base + personal_base) including Hagen and all 4 CH-04 civilians."""
    spec = importlib.util.spec_from_file_location(
        "build_grado_characters",
        repo_root / "examples/restoration-of-grado/data/build_grado_characters.py",
    )
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    expected = mod.build_characters_document(repo_root)
    committed = json.loads(
        (repo_root / "examples/restoration-of-grado/data/characters.json").read_text(encoding="utf-8")
    )
    if committed != expected:
        raise M2VerificationError(
            "examples/restoration-of-grado/data/characters.json drifted from build_grado_characters.py"
        )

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
        raise M2VerificationError(
            f"Grado characters.json has unexpected supportData on: {remaining_supports[:8]}"
        )

    by_id = {row["character"]: row for row in committed["characters"] if "character" in row}
    for slug, (pid, char_id, _msg) in M2_PORTRAIT_SPECS.items():
        if by_id[char_id]["portrait"] != pid:
            raise M2VerificationError(f"{char_id} ({slug}): expected portrait {pid}, got {by_id[char_id]['portrait']}")
    rein_attrs = set(by_id["CHARACTER_INNES"].get("attributes", []))
    if not {"CA_THIEF", "CA_STEAL"}.issubset(rein_attrs):
        raise M2VerificationError(f"Rein missing CA_THIEF/CA_STEAL attributes: {rein_attrs}")

    remapped_m2_descs = (
        "CHARACTER_INNES",
        "CHARACTER_BONE",
        "CHARACTER_BAZBA",
        "CHARACTER_SAAR",
        "CHARACTER_TIRADO",
        "CHARACTER_KLIMT",
        "CHARACTER_DARA",
        "CHARACTER_ISMAIRE",
        "CHARACTER_HAYDEN",
    )
    for cid in remapped_m2_descs:
        desc_id = int(by_id[cid].get("descTextId", 0))
        if desc_id < 3414:
            raise M2VerificationError(f"{cid} retained stock descTextId {desc_id} (< 3414)")

    # Verify effective stats (actual spawned class_base + personal_base) and weapon/class alignment
    # directly against src/data/classes.json, src/data/items.json, and ch01/03/04_events.c (4936799965, 4936800044).
    classes_doc = json.loads((repo_root / "src/data/classes.json").read_text(encoding="utf-8"))
    cls_by_name = {row["class"]: row for row in classes_doc["classes"]}
    items_doc = json.loads((repo_root / "src/data/items.json").read_text(encoding="utf-8"))
    item_by_name = {row["item"]: row for row in items_doc["items"] if "item" in row}

    def _effective_stats(char_key: str, deployed_class: str) -> dict[str, int]:
        crow = by_id[char_key]
        pbase = crow.get("base", {})
        cbase = cls_by_name[deployed_class].get("base", {})
        eff = {
            st: int(cbase.get(st, 0)) + int(pbase.get(st, 0))
            for st in ("hp", "pow", "skl", "spd", "def", "res", "con")
        }
        eff["lck"] = int(pbase.get("lck", 0))
        return eff

    grado_to_char = {
        "GRADO_CHAR_REVA": "CHARACTER_ROSS",
        "GRADO_CHAR_CORMAG": "CHARACTER_CORMAG",
        "GRADO_CHAR_REIN": "CHARACTER_INNES",
        "GRADO_CHAR_BOSS_CH01_GARR": "CHARACTER_BONE",
        "GRADO_CHAR_BALDRIC": "CHARACTER_TIRADO",
        "GRADO_CHAR_NPC_CH03_KAHN": "CHARACTER_SAAR",
        "GRADO_CHAR_BOSS_CH04_HAGEN": "CHARACTER_BAZBA",
        "GRADO_CHAR_CH04_CIV_01": "CHARACTER_KLIMT",
        "GRADO_CHAR_CH04_CIV_02": "CHARACTER_DARA",
        "GRADO_CHAR_CH04_CIV_03": "CHARACTER_ISMAIRE",
        "GRADO_CHAR_CH04_CIV_04": "CHARACTER_HAYDEN",
    }
    expected_effective: dict[str, tuple[str, dict[str, int]]] = {
        "CHARACTER_ROSS": (
            "CLASS_ARCHER_F",
            {"hp": 20, "pow": 6, "skl": 6, "spd": 6, "lck": 4, "def": 3, "res": 1, "con": 7},
        ),
        "CHARACTER_CORMAG": (
            "CLASS_WYVERN_RIDER",
            {"hp": 30, "pow": 14, "skl": 9, "spd": 10, "lck": 4, "def": 12, "res": 2, "con": 11},
        ),
        "CHARACTER_INNES": (
            "CLASS_THIEF",
            {"hp": 19, "pow": 5, "skl": 3, "spd": 10, "lck": 3, "def": 3, "res": 1, "con": 7},
        ),
        "CHARACTER_BONE": (
            "CLASS_BRIGAND",
            {"hp": 32, "pow": 11, "skl": 6, "spd": 6, "lck": 2, "def": 5, "res": 0, "con": 14},
        ),
        "CHARACTER_TIRADO": (
            "CLASS_WYVERN_RIDER",
            {"hp": 35, "pow": 14, "skl": 10, "spd": 9, "lck": 4, "def": 13, "res": 3, "con": 12},
        ),
        "CHARACTER_SAAR": (
            "CLASS_WYVERN_RIDER",
            {"hp": 28, "pow": 11, "skl": 8, "spd": 8, "lck": 3, "def": 10, "res": 2, "con": 11},
        ),
        "CHARACTER_BAZBA": (
            "CLASS_FIGHTER",
            {"hp": 36, "pow": 12, "skl": 7, "spd": 7, "lck": 3, "def": 5, "res": 1, "con": 15},
        ),
        "CHARACTER_KLIMT": (
            "CLASS_CIVILIAN_F2",
            {"hp": 16, "pow": 0, "skl": 0, "spd": 4, "lck": 5, "def": 1, "res": 1, "con": 5},
        ),
        "CHARACTER_DARA": (
            "CLASS_CIVILIAN_M2",
            {"hp": 16, "pow": 0, "skl": 0, "spd": 4, "lck": 5, "def": 1, "res": 1, "con": 5},
        ),
        "CHARACTER_ISMAIRE": (
            "CLASS_CIVILIAN_F2",
            {"hp": 16, "pow": 0, "skl": 0, "spd": 4, "lck": 5, "def": 1, "res": 1, "con": 5},
        ),
        "CHARACTER_HAYDEN": (
            "CLASS_CIVILIAN_M2",
            {"hp": 16, "pow": 0, "skl": 0, "spd": 4, "lck": 5, "def": 1, "res": 1, "con": 5},
        ),
    }

    src_dir = repo_root / "examples/restoration-of-grado/src"
    seen_spawned: set[str] = set()
    for fname in ("ch01_events.c", "ch03_events.c", "ch04_events.c"):
        for arr_name, grado_sym, spawned_cls, items in _extract_unit_specs(
            (src_dir / fname).read_text(encoding="utf-8")
        ):
            char_key = grado_to_char.get(grado_sym)
            if char_key is None:
                continue
            seen_spawned.add(char_key)
            exp_cls, exp_stats = expected_effective[char_key]
            crow = by_id[char_key]
            if crow.get("defaultClass") != exp_cls or spawned_cls != exp_cls:
                raise M2VerificationError(
                    f"{fname}:{arr_name} {char_key} class mismatch: "
                    f"defaultClass={crow.get('defaultClass')!r}, spawned={spawned_cls!r}, expected={exp_cls!r}"
                )
            actual_eff = _effective_stats(char_key, spawned_cls)
            if actual_eff != exp_stats:
                raise M2VerificationError(
                    f"{fname}:{arr_name} {char_key} ({spawned_cls}) effective stats {actual_eff} != {exp_stats}"
                )
            # Every weapon item equipped by the character must match an authorized rank on character or class.
            allowed_wtypes = set(crow.get("baseRanks", {}).keys()) | set(
                cls_by_name[spawned_cls].get("baseRanks", {}).keys()
            )
            for item_name in items:
                irow = item_by_name.get(item_name)
                if irow and "IA_WEAPON" in irow.get("attributes", []):
                    wtype = irow.get("weaponType")
                    if wtype not in allowed_wtypes:
                        raise M2VerificationError(
                            f"{fname}:{arr_name} {char_key} ({spawned_cls}) carries {item_name} "
                            f"({wtype}) without weapon rank in {sorted(allowed_wtypes)}"
                        )

    missing_spawned = sorted(set(expected_effective) - seen_spawned)
    if missing_spawned:
        raise M2VerificationError(f"M2 chapter sources missing UnitDefinitions for: {missing_spawned}")

    # Verify CH-04 rescue eligibility: Rein (unmounted male Thief, Con=7 -> Aid=6) can rescue ALL 4 civilians (Con=5).
    rein_con = _effective_stats("CHARACTER_INNES", "CLASS_THIEF")["con"]
    rein_aid = rein_con - 1
    if rein_aid != 6:
        raise M2VerificationError(f"Rein Aid {rein_aid} != expected 6 (Con={rein_con})")
    civ_cons: dict[str, int] = {}
    for civ_key, exp_cls in (
        ("CHARACTER_KLIMT", "CLASS_CIVILIAN_F2"),
        ("CHARACTER_DARA", "CLASS_CIVILIAN_M2"),
        ("CHARACTER_ISMAIRE", "CLASS_CIVILIAN_F2"),
        ("CHARACTER_HAYDEN", "CLASS_CIVILIAN_M2"),
    ):
        civ_con = _effective_stats(civ_key, exp_cls)["con"]
        if civ_con != 5 or civ_con > rein_aid:
            raise M2VerificationError(
                f"{civ_key} ({exp_cls}) effective Con={civ_con} violates Con==5 <= Rein Aid ({rein_aid})"
            )
        civ_cons[civ_key] = civ_con

    return {
        "character_count": len(committed["characters"]),
        "inherited_supports_cleared": True,
        "rein_attributes": sorted(rein_attrs),
        "rein_aid": rein_aid,
        "civilian_effective_con": civ_cons,
        "hagen_effective_stats": _effective_stats("CHARACTER_BAZBA", "CLASS_FIGHTER"),
        "m2_desc_ids_verified": len(remapped_m2_descs),
    }


def check_native(repo_root: Path = REPO_ROOT) -> dict[str, Any]:
    """Compile and run test_m2_early_campaign.c against all real M1+M2 C providers and bmsave.c."""
    cc = shutil.which("gcc") or shutil.which("cc")
    if not cc:
        raise M2VerificationError("host C compiler not found")

    with tempfile.TemporaryDirectory(prefix="grado-m2-native-") as td_str:
        td = Path(td_str)
        gen_inc = td / "gen_text/include"
        (gen_inc / "constants").mkdir(parents=True, exist_ok=True)
        cp_txt = subprocess.run(
            [
                sys.executable,
                str(repo_root / "scripts/texttools/textprocess.py"),
                str(repo_root / "examples/restoration-of-grado/text/release_texts.txt"),
                str(repo_root / "examples/restoration-of-grado/text/textdefs.txt"),
                str(td / "gen_text/msg_data.c"),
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
            raise M2VerificationError(f"textprocess failed: {cp_txt.stdout}\n{cp_txt.stderr}")

        # Generate real data_characters.c from Grado characters.json and real gClassData[]
        # from src/data/classes.json so test_m2_early_campaign.c exercises exact production
        # class_base + personal_base stats, Con, Aid, Rescue eligibility, and weapon ranks.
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
            raise M2VerificationError(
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
                raise M2VerificationError(
                    f"generated_data supports failed: {cp_sup.stdout}\n{cp_sup.stderr}"
                )

        cp_movecost = subprocess.run(
            [
                sys.executable,
                "-m",
                "scripts.generated_data",
                "generate",
                "--table",
                "movecost",
                "--source",
                str(repo_root / "src/data/movecost.json"),
                "--out-dir",
                str(gen_data),
                "--inventory",
                str(gen_data / "movecost_inventory.md"),
                "--no-roundtrip",
            ],
            cwd=repo_root,
            capture_output=True,
            text=True,
            check=False,
        )
        if cp_movecost.returncode != 0:
            raise M2VerificationError(
                f"generated_data movecost failed: {cp_movecost.stdout}\n{cp_movecost.stderr}"
            )

        classes_doc = json.loads((repo_root / "src/data/classes.json").read_text(encoding="utf-8"))
        cls_lines = [
            '#include "global.h"',
            '#include "bmitem.h"',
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
            ranks = row.get("baseRanks") or {}
            rank_init = ", ".join(f"[{k}] = {v}" for k, v in ranks.items())
            rank_part = f".baseRanks = {{ {rank_init} }}, " if rank_init else ""
            mov = row.get("movCostTable") or [None, None, None]
            mov_init = ", ".join(m if m else "NULL" for m in mov)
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
                f"{rank_part}.pMovCostTable = {{ {mov_init} }}, .attributes = {attrs} }},"
            )
        cls_lines.append("};")
        gen_classes_c = gen_data / "test_classes.c"
        gen_classes_c.write_text("\n".join(cls_lines) + "\n", encoding="ascii")

        fallback_inc = td / "fallback_inc"
        (fallback_inc / "src/data").mkdir(parents=True, exist_ok=True)
        (fallback_inc / "src/data/chapter_settings.h").write_text(
            "struct ROMChapterData CONST_DATA gChapterDataTable[0x50] = {\n"
            "    [0] = { .chapTitleId = 0 },\n"
            "    [1] = { .chapTitleId = 1 },\n"
            "    [2] = { .chapTitleId = 2 },\n"
            "    [3] = { .chapTitleId = 3 },\n"
            "    [4] = { .chapTitleId = 4 },\n"
            "};\n",
            encoding="ascii",
        )
        tc1_bytes = _load_tileconfig1_terrains(repo_root)
        (fallback_inc / "tileconfig1_terrains.h").write_text(
            "static const u8 sRealTileConfig1Terrains[1024] = {\n"
            + ", ".join(str(b) for b in tc1_bytes)
            + "\n};\n",
            encoding="ascii",
        )
        ch03_raw = (repo_root / "graphics/map/layout/grado/CH03.mar").read_bytes()
        ch03_rows = []
        for y in range(13):
            vals = [
                f"0x{(struct.unpack_from('<H', ch03_raw, (y * 17 + x) * 2)[0] >> 3):04X}u"
                for x in range(17)
            ]
            ch03_rows.append("    { " + ", ".join(vals) + " },")
        (fallback_inc / "ch03_map_tiles.h").write_text(
            "static const u16 sRealCh03BaseTiles[13][17] = {\n"
            + "\n".join(ch03_rows)
            + "\n};\n",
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
            "#undef UNIT_CHAR_ID\n"
            "#define UNIT_CHAR_ID(aUnit) (((aUnit) != NULL && (aUnit)->pCharacterData != NULL) ? (aUnit)->pCharacterData->number : 0)\n"
            '#include "src/bmsave.c"\n',
            encoding="ascii",
        )

        # On 64-bit host, EventListScr is 64-bit while upstream eventinfo.c EvCheck05 uses 32-bit
        # struct fields; rename only the definition of GetAvailableTileEventCommand so intra-TU calls
        # from IsThereClosedChestAt/StartAvailableChestTileEvent route through --wrap=GetAvailableTileEventCommand.
        eventinfo_host = td / "eventinfo_host.c"
        eventinfo_src = (repo_root / "src/eventinfo.c").read_text(encoding="utf-8")
        eventinfo_patched, n_rep = re.subn(
            r"\bint\s+GetAvailableTileEventCommand\s*\(\s*s8\s+x\s*,\s*s8\s+y\s*\)\s*\{",
            "int GradoHostUnused_GetAvailableTileEventCommand(s8 x, s8 y) {",
            eventinfo_src,
            count=1,
        )
        if n_rep != 1:
            raise M2VerificationError("failed to patch host eventinfo wrapper")
        eventinfo_host.write_text(eventinfo_patched, encoding="utf-8")
        native_flags_host = td / "native_flags_host.c"
        native_flags_src = (repo_root / "examples/restoration-of-grado/src/native_flags.c").read_text(encoding="utf-8")
        native_flags_patched = native_flags_src.replace(
            '#include "../../../src/eventinfo.c"',
            f'#include "{eventinfo_host}"',
        ).replace(
            '#include "../include/',
            f'#include "{repo_root / "examples/restoration-of-grado/include"}/',
        )
        native_flags_host.write_text(native_flags_patched, encoding="utf-8")

        # Allow -fdata-sections to split PopupScr_CpPerform_0 from gProcScr_CpPerform on host.
        cp_perform_host = td / "cp_perform_host.c"
        cp_perform_src = (repo_root / "examples/restoration-of-grado/providers/cp_perform.c").read_text(encoding="utf-8")
        cp_perform_host.write_text(
            cp_perform_src.replace(
                '#include "global.h"',
                '#include "global.h"\n#undef CONST_DATA\n#define CONST_DATA',
                1,
            )
            .replace(
                '#include "../../../src/cp_perform.c"',
                f'#include "{repo_root / "src/cp_perform.c"}"',
            )
            .replace(
                '#include "../include/',
                f'#include "{repo_root / "examples/restoration-of-grado/include"}/',
            ),
            encoding="utf-8",
        )

        sources = [
            ("harness", repo_root / "examples/restoration-of-grado/m2/test_m2_early_campaign.c"),
            ("data_characters", gen_data / "data_characters.c"),
            *(
                [("data_supports", gen_data / "data_supports.c")]
                if (gen_data / "data_supports.c").is_file()
                else []
            ),
            ("test_classes", gen_classes_c),
            ("data_movecost", gen_data / "data_movecost.c"),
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
            ("bmtrick", repo_root / "src/bmtrick.c"),
            ("native_flags", native_flags_host),
            ("bmdifficulty", repo_root / "examples/restoration-of-grado/providers/bmdifficulty.c"),
            ("bmmenu", repo_root / "examples/restoration-of-grado/providers/bmmenu.c"),
            ("cp_data", repo_root / "examples/restoration-of-grado/providers/cp_data.c"),
            ("cp_perform", cp_perform_host),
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
                raise M2VerificationError(f"M2 host compile failed for {label}:\n{cp_c.stdout}\n{cp_c.stderr}")
            objs.append(obj)

        bin_path = td / "test_m2_early_campaign"
        cp_l = subprocess.run(
            common
            + [str(o) for o in objs]
            + [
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
            raise M2VerificationError(f"M2 host link failed:\n{cp_l.stdout}\n{cp_l.stderr}")

        cp_r = subprocess.run([str(bin_path)], cwd=repo_root, capture_output=True, text=True, check=False)
        if cp_r.returncode != 0:
            raise M2VerificationError(
                f"M2 native C suite failed (exit {cp_r.returncode}): {cp_r.stderr.strip() or cp_r.stdout.strip()}"
            )
        return json.loads(cp_r.stdout.strip())


def _run_m2_scenario(
    gba_playtest: Any,
    rom_path: Path,
    resolver: Any,
    base_dir: Path,
    name: str,
    *,
    sram_in: Path,
    sram_out: Path | None = None,
) -> dict[str, dict[str, int]]:
    sp = base_dir / f"scenarios/{name}.json"
    fp = base_dir / f"fingerprints/{name}.json"
    scen = gba_playtest.load_scenario(sp, symbol_resolver=resolver)
    expected = json.loads(fp.read_text(encoding="utf-8"))
    actual = gba_playtest.capture(rom_path, scen, sram_image=sram_in, sram_output=sram_out)
    diffs = gba_playtest.compare_fingerprints(expected, actual, policy="behavior")
    if diffs:
        raise M2VerificationError(f"M2 target-ROM scenario {name} mismatch: {'; '.join(diffs[:5])}")
    return {
        c["name"]: {pr["address"].lower(): int(pr["value"], 0) for pr in c["probes"]}
        for c in actual["checkpoints"]
    }


GRADO_TITLE_TEXT_TILES = 24
GRADO_TITLE_VRAM_COLS = 32
GRADO_TITLE_COL_OFFSET = 1
GRADO_TITLE_VRAM_BASE = 0x06005000
GRADO_TITLE_VRAM_WORDS = GRADO_TITLE_VRAM_COLS * 2 * 8
GRADO_TITLE_REMAP_LUT = (0, 3, 1, 6)
GRADO_TITLE_ALLOWED_PALETTE_INDICES = frozenset(GRADO_TITLE_REMAP_LUT)
GRADO_TITLE_FOREGROUND_PALETTE_INDICES = frozenset((1, 3, 6))


def _load_system_glyphs(repo_root: Path) -> list[tuple[int, list[int]] | None]:
    src = (repo_root / "src/data/fonts/glyphs_1.h").read_text(encoding="utf-8")
    glyphs: dict[str, tuple[int, list[int]]] = {}
    for m in re.finditer(r"struct\s+Glyph\s+(\w+)\s*=\s*\{(.*?)\n\};", src, re.DOTALL):
        name, body = m.group(1), m.group(2)
        wm = re.search(r"\.width\s*=\s*(\d+)", body)
        bm_m = re.search(r"\.bitmap\s*=\s*\{([^}]*)\}", body, re.DOTALL)
        if wm is None or bm_m is None:
            raise M2VerificationError(f"malformed struct Glyph {name} in src/data/fonts/glyphs_1.h")
        bitmap = [int(tok, 0) for tok in re.findall(r"0x[0-9a-fA-F]+|\d+", bm_m.group(1))]
        if len(bitmap) != 16:
            raise M2VerificationError(f"glyph {name} has {len(bitmap)} bitmap rows (expected 16)")
        glyphs[name] = (int(wm.group(1), 0), bitmap)

    arr_m = re.search(r"struct\s+Glyph\s*\*\s*TextGlyphs_System\s*\[\s*\]\s*=\s*\{(.*?)\};", src, re.DOTALL)
    if arr_m is None:
        raise M2VerificationError("missing TextGlyphs_System table in src/data/fonts/glyphs_1.h")
    table: list[tuple[int, list[int]] | None] = []
    for tok in re.findall(r"NULL|&\w+", arr_m.group(1)):
        if tok == "NULL":
            table.append(None)
        else:
            sym = tok[1:]
            if sym not in glyphs:
                raise M2VerificationError(f"TextGlyphs_System references unknown glyph {sym}")
            table.append(glyphs[sym])
    if len(table) < 0x80:
        raise M2VerificationError(f"TextGlyphs_System too short ({len(table)} entries)")
    return table


def _remap_chapter_title_row(src_row: int) -> int:
    """Mirror providers/chapter_title.c::GradoChapterTitle_RemapRow exactly."""
    out = 0
    for px in range(8):
        nib = (src_row >> (px * 4)) & 0xF
        mapped = GRADO_TITLE_REMAP_LUT[nib] if nib < 4 else 0
        out |= mapped << (px * 4)
    return out


def render_expected_chapter_title_vram(title_id: int, repo_root: Path = REPO_ROOT) -> list[int]:
    """Compute the exact 64-tile (512 u32 words) VRAM buffer emitted by
    providers/chapter_title.c::GradoChapterTitle_RenderToBuffer for title_id in 0..4 (en)."""
    if not (0 <= title_id <= 4):
        raise M2VerificationError(f"unsupported Grado chapter titleId {title_id} (expected 0..4)")
    catalog = json.loads(
        (repo_root / "examples/restoration-of-grado/text/catalog.en.json").read_text(encoding="utf-8")
    )
    seg_id = f"UI-TITLE-CH-0{title_id}"
    raw_text = catalog.get("strings", {}).get(seg_id)
    if not isinstance(raw_text, str):
        raise M2VerificationError(f"missing {seg_id} in catalog.en.json")
    text = raw_text[:-3] if raw_text.endswith("[X]") else raw_text
    if "[" in text or "]" in text:
        raise M2VerificationError(f"unexpected control tag in {seg_id}: {raw_text!r}")

    table = _load_system_glyphs(repo_root)
    total_width = 0
    for ch in text:
        code = ord(ch)
        if code >= len(table) or table[code] is None:
            raise M2VerificationError(f"{seg_id}: missing TextGlyphs_System entry for {ch!r}")
        total_width += table[code][0]  # type: ignore[index]

    max_px = GRADO_TITLE_TEXT_TILES * 8
    if total_width > max_px:
        raise M2VerificationError(f"{seg_id}: width {total_width}px exceeds {max_px}px")
    x = (max_px - total_width) // 2

    # 2-row interleaved scratch matching InitText(&titleText, 24) + DrawGlyphRam(gFontgrp_3).
    scratch = [0] * ((GRADO_TITLE_TEXT_TILES + 2) * 16)
    for ch in text:
        glyph = table[ord(ch)]
        assert glyph is not None
        gw, bitmap = glyph
        col = x // 8
        subx = x & 7
        for row in range(16):
            ref = bitmap[row] << (subx * 2)
            for chunk in range(3):
                word2 = (ref >> (chunk * 16)) & 0xFFFF
                word4 = 0
                for px in range(8):
                    word4 |= ((word2 >> (px * 2)) & 0x3) << (px * 4)
                idx = (col + chunk) * 16 + row
                if idx < len(scratch):
                    scratch[idx] |= word4
        x += gw

    dst = [0] * GRADO_TITLE_VRAM_WORDS
    for col in range(GRADO_TITLE_TEXT_TILES):
        src_base = col * 16
        dst_top = (GRADO_TITLE_COL_OFFSET + col) * 8
        dst_bot = (GRADO_TITLE_VRAM_COLS + GRADO_TITLE_COL_OFFSET + col) * 8
        for row in range(8):
            dst[dst_top + row] = _remap_chapter_title_row(scratch[src_base + row])
            dst[dst_bot + row] = _remap_chapter_title_row(scratch[src_base + 8 + row])
    return dst


def verify_chapter_title_vram_probes(
    label: str,
    probes: dict[str, int],
    *,
    title_id: int,
    fg_addrs: Sequence[int],
    base_addr: int = GRADO_TITLE_VRAM_BASE,
    repo_root: Path = REPO_ROOT,
) -> list[str]:
    """Assert that every captured chapter-title VRAM word uses strictly the
    GradoChapterTitle_RemapRow palette set {0, 1, 3, 6}, that every foreground
    probe contains at least one non-zero foreground nibble {1, 3, 6}, that column 0
    is blank, and that every probed word matches exact rendered output."""
    if not fg_addrs:
        raise M2VerificationError(f"{label}: fg_addrs must be non-empty")
    norm_probes = {k.lower(): v for k, v in probes.items()}
    expected = render_expected_chapter_title_vram(title_id, repo_root)
    base_key = f"0x{base_addr:08x}"
    if base_key not in norm_probes:
        raise M2VerificationError(f"{label}: missing column-0 blank tile probe {base_key}")
    if norm_probes[base_key] != 0 or expected[0] != 0:
        raise M2VerificationError(
            f"{label}: column-0 tile {base_key} = 0x{norm_probes[base_key]:08X} (expected 0x00000000)"
        )

    vram_end = base_addr + GRADO_TITLE_VRAM_WORDS * 4
    checked_addrs: list[int] = []
    for addr in fg_addrs:
        if not (base_addr < addr < vram_end) or (addr - base_addr) % 4 != 0:
            raise M2VerificationError(f"{label}: invalid foreground VRAM probe address 0x{addr:08X}")
        key = f"0x{addr:08x}"
        if key not in norm_probes:
            raise M2VerificationError(f"{label}: missing foreground VRAM probe {key}")
        checked_addrs.append(addr)

    # Also validate every other probe inside the 64-tile title VRAM window so no
    # out-of-palette or mismatched probe can go unchecked.
    fg_set = set(checked_addrs)
    all_window_addrs: set[int] = set(checked_addrs)
    for key in norm_probes:
        if re.fullmatch(r"0x[0-9a-f]{8}", key):
            addr = int(key, 16)
            if base_addr <= addr < vram_end:
                if (addr - base_addr) % 4 != 0:
                    raise M2VerificationError(f"{label}: unaligned chapter-title VRAM probe {key}")
                all_window_addrs.add(addr)

    for addr in sorted(all_window_addrs):
        val = norm_probes[f"0x{addr:08x}"]
        nibbles = [(val >> (px * 4)) & 0xF for px in range(8)]
        bad_nibbles = sorted({n for n in nibbles if n not in GRADO_TITLE_ALLOWED_PALETTE_INDICES})
        if bad_nibbles:
            raise M2VerificationError(
                f"{label}: VRAM 0x{addr:08X} = 0x{val:08X} contains palette index(es) {bad_nibbles} "
                f"outside GradoChapterTitle_RemapRow output set {{0, 1, 3, 6}}"
            )
        if addr in fg_set and not any(n in GRADO_TITLE_FOREGROUND_PALETTE_INDICES for n in nibbles):
            raise M2VerificationError(
                f"{label}: foreground VRAM 0x{addr:08X} = 0x{val:08X} has no foreground nibble in {{1, 3, 6}}"
            )
        exp_word = expected[(addr - base_addr) // 4]
        if val != exp_word:
            raise M2VerificationError(
                f"{label}: VRAM 0x{addr:08X} = 0x{val:08X} != expected GradoChapterTitle_RenderToBuffer "
                f"output 0x{exp_word:08X} for titleId={title_id}"
            )

    return [f"0x{norm_probes[f'0x{addr:08x}']:08X}" for addr in fg_addrs]


def check_m2_emulator(
    rom_path: Path,
    elf_path: Path,
    *,
    repo_root: Path = REPO_ROOT,
) -> dict[str, Any]:
    """Run complete zero-SRAM-patch ARM7TDMI libmGBA campaign progression from blank SRAM:
      1. CH-00 -> CH-01 Intro localized title VRAM + 17x12 map + Village 2 Reva recruitment +
         CH-01 Rout -> CH-02 Prep Save;
      2. CH-02 Drus defeat + Seize (14,1) -> CH-03 Intro localized title VRAM + 17x13 map -> CH-03 Prep Save;
      3. CH-03 Cormag Command Banner capture (8,2) -> Faction Switch (WYVERN_KEPT=3) +
         Baldric withdrawal (BALDRIC_GONE=1) -> Target Suspend -> Cold-boot Resume -> CH-03 Rout (+1500G) ->
         CH-04 Intro localized title VRAM + 18x13 map -> CH-04 Prep Save;
      4. CH-04 non-Amelia blue escapes + autonomous Green AI_B_0C civilian western escape via
         gGreenAiEscapePoints[CHAPTER_L_4] & AiEscapeAction (GRADO_FACT_CIV_01=1) ->
         Target Suspend -> Cold-boot Resume -> Amelia Escape -> CH-05 (GRADO_CHAPTER_CH05 == 5, CH00..CH04 cleared!).
    """
    playtest_dir = repo_root / "tools/gba-playtest"
    if str(playtest_dir) not in sys.path:
        sys.path.insert(0, str(playtest_dir))
    import gba_playtest  # type: ignore[import-not-found]
    import probe_bindings  # type: ignore[import-not-found]

    if not rom_path.is_file() or not elf_path.is_file():
        raise M2VerificationError(f"missing ROM or ELF: {rom_path} / {elf_path}")

    resolver = probe_bindings.ElfSymbolResolver(elf_path)
    m1_dir = repo_root / "examples/restoration-of-grado/m1"
    m2_dir = repo_root / "examples/restoration-of-grado/m2"

    with tempfile.TemporaryDirectory(prefix="grado-m2-emu-") as td_str:
        td = Path(td_str)
        blank_sram = td / "blank.sav"
        blank_sram.write_bytes(b"\xFF" * 0x8000)

        # 1. Blank SRAM -> CH-00 -> CH-01 (Reva + Rout) -> CH-02 Prep Save
        ch02_prep_sav = td / "ch02_prep.sav"
        cp_01 = _run_m2_scenario(
            gba_playtest, rom_path, resolver, m1_dir,
            "grado-m1-ch00-clear-to-ch02-prep", sram_in=blank_sram, sram_out=ch02_prep_sav,
        )
        ch01_intro = cp_01["ch01_intro_grado_title"]
        ch01_reva = cp_01["ch01_reva_recruited"]
        ch01_map_w = ch01_intro["gbmmapsize"] & 0xFFFF
        ch01_map_h = (ch01_intro["gbmmapsize"] >> 16) & 0xFFFF
        if (
            ch01_intro["gplayst+0x0e"] != 1
            or (ch01_map_w, ch01_map_h) != (17, 12)
            or ch01_reva["gplayst+0x08"] != 500
            or ch01_reva["gunitarrayblue+0xe0"] != 2
        ):
            raise M2VerificationError("CH-01 live 17x12 map / Reva recruitment check failed")
        ch01_title_vram = verify_chapter_title_vram_probes(
            "CH-01 intro title",
            ch01_intro,
            title_id=1,
            fg_addrs=(0x06005110, 0x0600519C),
            repo_root=repo_root,
        )

        # 2. CH-02 Seize -> CH-03 Intro VRAM -> CH-03 Prep Save
        ch02_sus_sav = td / "ch02_sus.sav"
        _run_m2_scenario(
            gba_playtest, rom_path, resolver, m1_dir,
            "grado-m1-ch02-seize-ending-suspend", sram_in=ch02_prep_sav, sram_out=ch02_sus_sav,
        )
        ch03_prep_sav = td / "ch03_prep.sav"
        cp_02 = _run_m2_scenario(
            gba_playtest, rom_path, resolver, m1_dir,
            "grado-m1-ch02-seize-ending-resume", sram_in=ch02_sus_sav, sram_out=ch03_prep_sav,
        )
        ch03_intro = cp_02["ch03_intro_grado_title"]
        if ch03_intro["gplayst+0x0e"] != 3 or (ch03_intro["0x0300525c"] & 0x70) != 0x70:
            raise M2VerificationError("CH-03 live chapter index / clear flags check failed")
        ch03_title_vram = verify_chapter_title_vram_probes(
            "CH-03 intro title",
            ch03_intro,
            title_id=3,
            fg_addrs=(0x06005110, 0x06005130, 0x0600519C),
            repo_root=repo_root,
        )

        # 3. CH-03 Banner Capture -> Faction Switch + Baldric Withdrawal -> Suspend -> Resume -> CH-04 Prep Save
        ch03_sus_sav = td / "ch03_sus.sav"
        cp_03s = _run_m2_scenario(
            gba_playtest, rom_path, resolver, m2_dir,
            "grado-m2-ch03-play-suspend", sram_in=ch03_prep_sav, sram_out=ch03_sus_sav,
        )
        c3_t1 = cp_03s["ch03_turn1_active"]
        c3_ban = cp_03s["ch03_banner_faction_baldric_withdrawn"]
        if (
            c3_t1["gbmmapsize"] != ((13 << 16) | 17)
            or ((c3_ban["0x0300525a"] >> 1) & 3) != 3  # WYVERN_KEPT == 3
            or (c3_ban["0x03005266"] & 0x10) != 0x10   # CH03_OMEN == 1
            or (c3_ban["0x03005267"] & 0x40) != 0x40   # BALDRIC_GONE == 1
        ):
            raise M2VerificationError("CH-03 live Banner capture / Faction Switch / Baldric withdrawal failed")

        ch04_prep_sav = td / "ch04_prep.sav"
        cp_03r = _run_m2_scenario(
            gba_playtest, rom_path, resolver, m2_dir,
            "grado-m2-ch03-resume-to-ch04-prep", sram_in=ch03_sus_sav, sram_out=ch04_prep_sav,
        )
        c3_res = cp_03r["ch03_resumed"]
        ch04_intro = cp_03r["ch04_intro_grado_title"]
        if (
            c3_res["gplayst+0x0e"] != 3
            or ((c3_res["0x0300525a"] >> 1) & 3) != 3
            or (c3_res["0x03005267"] & 0x40) != 0x40
            or ch04_intro["gplayst+0x0e"] != 4
            or ch04_intro["gplayst+0x08"] != 3500
            or (ch04_intro["0x0300525c"] & 0xF0) != 0xF0
        ):
            raise M2VerificationError("CH-03 Resume / Clear -> CH-04 Intro state check failed")
        ch04_title_vram = verify_chapter_title_vram_probes(
            "CH-04 intro title",
            ch04_intro,
            title_id=4,
            fg_addrs=(0x06005110, 0x06005150),
            repo_root=repo_root,
        )

        # 4. CH-04 Live Green AI_B_0C Civilian Escape -> Suspend -> Resume -> Amelia Escape -> CH-05!
        ch04_sus_sav = td / "ch04_sus.sav"
        cp_04s = _run_m2_scenario(
            gba_playtest, rom_path, resolver, m2_dir,
            "grado-m2-ch04-play-suspend", sram_in=ch04_prep_sav, sram_out=ch04_sus_sav,
        )
        c4_t1 = cp_04s["ch04_turn1_active"]
        c4_esc = cp_04s["ch04_after_green_ai_escape"]
        if (
            c4_t1["gbmmapsize"] != ((13 << 16) | 18)
            or (c4_esc["0x0300525a"] & 0x08) != 0x08   # GRADO_FACT_CIV_01 == 1 via native AiEscapeAction!
            or (c4_esc["gunitarrayblue+0x54"] & 0x00010001) != 0x00010001  # US_BIT16 | US_HIDDEN preserved!
        ):
            raise M2VerificationError("CH-04 live Green AI escape or blue escape tile clearing failed")

        cp_04r = _run_m2_scenario(
            gba_playtest, rom_path, resolver, m2_dir,
            "grado-m2-ch04-resume-to-ch05", sram_in=ch04_sus_sav,
        )
        c4_res = cp_04r["ch04_resumed"]
        c4_clr = cp_04r["ch04_cleared_to_ch05"]
        if (
            c4_res["gplayst+0x0e"] != 4
            or (c4_res["0x0300525a"] & 0x08) != 0x08
            or c4_clr["gplayst+0x0e"] != 5             # GRADO_CHAPTER_CH05 == 5!
            or (c4_clr["0x0300525c"] & 0x01F0) != 0x01F0  # CH-00..CH-04 ALL CLEARED!
            or (c4_clr["0x03005267"] & 0x40) != 0x40
        ):
            raise M2VerificationError("CH-04 Resume -> Escape Victory -> CH-05 check failed")

        return {
            "status": "ok",
            "live_chain": "blank_sram -> CH-00 -> CH-01 -> CH-02 -> CH-03 -> CH-04 -> CH-05",
            "ch01": {
                "map_size": [ch01_map_w, ch01_map_h],
                "title_vram": ch01_title_vram,
                "reva_level": ch01_reva["gunitarrayblue+0xe0"],
            },
            "ch03": {
                "map_size": [17, 13],
                "title_vram": ch03_title_vram,
                "wyvern_kept": (c3_ban["0x0300525a"] >> 1) & 3,
                "baldric_gone": 1,
                "suspend_resume_verified": True,
            },
            "ch04": {
                "map_size": [18, 13],
                "title_vram": ch04_title_vram,
                "green_ai_civ01_evacuated": 1,
                "suspend_resume_verified": True,
                "next_chapter_index": c4_clr["gplayst+0x0e"],
                "all_five_clear_mask": f"0x{c4_clr['0x0300525c']:04X}",
            },
        }


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Restoration of Grado M2 (#330) early-campaign verifier")
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("check-maps")
    sub.add_parser("check-portraits")
    sub.add_parser("check-roster")
    sub.add_parser("check-native")
    sub.add_parser("check-all")
    p_emu = sub.add_parser("check-m2-emulator")
    p_emu.add_argument("--rom", type=Path, required=True)
    p_emu.add_argument("--elf", type=Path, required=True)

    args = parser.parse_args(argv)
    try:
        if args.cmd == "check-maps":
            res = check_maps()
        elif args.cmd == "check-portraits":
            res = check_portraits()
        elif args.cmd == "check-roster":
            res = check_roster()
        elif args.cmd == "check-native":
            res = check_native()
        elif args.cmd == "check-m2-emulator":
            res = check_m2_emulator(args.rom, args.elf)
        else:
            res = {
                "maps": check_maps(),
                "portraits": check_portraits(),
                "roster": check_roster(),
                "native": check_native(),
            }
    except M2VerificationError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    print(json.dumps(res, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
