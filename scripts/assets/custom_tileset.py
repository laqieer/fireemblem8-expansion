#!/usr/bin/env python3
"""End-to-end deterministic GBA FE8 brand-new custom map tileset pipeline (issue #709).

Authors and validates a complete FE8 2D map tileset from source pixel-art sheets
(including Copilot CLI `image_generation` artwork) and a declarative
`fe8.custom-tileset.v1` JSON specification:

- Multi-bank GBA RGB555 palette quantization (5 daylight banks 0..4 + 5 fog banks 5..9 = 160 colors JASC-PAL)
- 8x8 4bpp subtile slicing with deterministic H/V/HV flip deduplication & tile-budget enforcement (<= 1024 tiles)
- 256px-wide gbagfx-compatible ObjectType*.png (L-mode grayscale `(15 - idx) * 17`)
- Exact 1024-metatile TileConfiguration*.S (TSA TL/TR/BL/BR + 1024-byte TERRAIN_* table)
- Tiled `.tsx` metadata + 16x16 metatile atlas preview PNG + `.mar` & `tmx-safe-v1` `.tmx` sample map export
- Declarative `map_rules.json` for `scripts/assets/map_lint.py`
- Pixel-accurate daylight & fog-of-war GBA map PNG rendering (Wiki-compatible)

CLI modes:
- `build`      : generate all tileset assets, ruleset, Tiled preview, and sample maps
- `check`      : verify committed outputs match the declarative spec deterministically
- `validate`   : validate spec and hardware constraints without writing files
- `render-map` : render a daylight or fog-of-war GBA PNG preview of a `.mar`/`.tmx` map
"""

from __future__ import annotations

import argparse
import io
import json
import os
from pathlib import Path
import re
import struct
import sys
from typing import Any, Sequence
import xml.etree.ElementTree as ElementTree
from xml.sax.saxutils import quoteattr

from PIL import Image

from scripts.assets import tmx as tmx_adapter


SCHEMA_ID = "fe8.custom-tileset.v1"
REPO_ROOT = Path(__file__).resolve().parents[2]
TERRAINS_INC = REPO_ROOT / "graphics/map/terrains.inc"

METATILE_COUNT = 1024
DAYLIGHT_BANK_COUNT = 5
TOTAL_BANK_COUNT = 10
COLORS_PER_BANK = 16
TOTAL_PALETTE_COLORS = TOTAL_BANK_COUNT * COLORS_PER_BANK  # 160 colors = 320 bytes .gbapal
MAX_HARDWARE_TILES = 1024
SINGLE_BANK_TILES = 512
MAX_MAP_BUFFER_BYTES = 0x800  # gBmMapBuffer in src/bmmap.c: 2048 bytes (InitBaseTilesBmMap reads 2B header + 2*W*(H+1) <= 2048)
MIN_MAP_WIDTH = 15  # GBA 240px viewport = 15 16x16 metatiles (RenderBmMap / RenderBmMapOnBg2 in src/bmmap.c)
MIN_MAP_HEIGHT = 10  # GBA 160px viewport = 10 16x16 metatiles (InitBaseTilesBmMap + RenderBmMap unconditionally read 10 rows)
MAX_MAP_POOL_BYTES = 0x7B8  # MAP_POOL_SIZE in src/bmmap.c: BmMapInit needs (H + 4) * (W + 6) bytes per pool
MAX_BASE_TILES_POOL_BYTES = 2 * MAX_MAP_POOL_BYTES  # u16 sBmBaseTilesPool[0x7B8]: InitBaseTilesBmMap needs (H + 1) * (4 + 2*W) bytes
MAP_ANIM_START_TILE = 0x100  # BMapVSync_UpdateMapImgAnimations in src/bmio.c always writes to subtile 0x100
TERRAIN_MAX_CAPACITY = 0x50
TERRAIN_SENTINEL_NAMES = frozenset({"TERRAIN_COUNT", "TERRAIN_MAX"})
DEFAULT_TRANSPARENT_RGB = (152, 168, 144)  # RGB555-aligned FE8 backdrop tone


def expand_rgb555_for_display(rgb: tuple[int, int, int]) -> tuple[int, int, int]:
    """Expand RGB555-snapped 8-bit channels to native GBA PPU 8-bit display RGB ((ch5 << 3) | (ch5 >> 2))."""
    r5, g5, b5 = rgb[0] >> 3, rgb[1] >> 3, rgb[2] >> 3
    return ((r5 << 3) | (r5 >> 2), (g5 << 3) | (g5 >> 2), (b5 << 3) | (b5 >> 2))


class CustomTilesetError(ValueError):
    """Raised when a custom tileset spec or generated output violates FE8 GBA hardware constraints."""


def _require_int(value: Any, field: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise CustomTilesetError(f"{field} must be an integer, got {value!r}")
    return value


def snap_rgb555(rgb: tuple[int, int, int]) -> tuple[int, int, int]:
    """Quantize an 8-bit RGB triple to GBA 5-bit-per-channel precision matching gbagfx."""
    r, g, b = rgb
    if not (0 <= r <= 255 and 0 <= g <= 255 and 0 <= b <= 255):
        raise CustomTilesetError(f"RGB color {rgb} out of 0..255 range")
    return ((r >> 3) << 3, (g >> 3) << 3, (b >> 3) << 3)


def derive_fog_color(
    rgb: tuple[int, int, int],
    scale: tuple[float, float, float] = (0.58, 0.60, 0.68),
) -> tuple[int, int, int]:
    """Derive an FE8-style cool-darkened fog-of-war RGB555 color from a daylight color."""
    r = max(0, min(248, int(round(rgb[0] * scale[0]))))
    g = max(0, min(248, int(round(rgb[1] * scale[1]))))
    b = max(0, min(248, int(round(rgb[2] * scale[2]))))
    return snap_rgb555((r, g, b))


def _perceptual_rgb_dist2(c1: tuple[int, int, int], c2: tuple[int, int, int]) -> float:
    r1, g1, b1 = c1
    r2, g2, b2 = c2
    rmean = 0.5 * (r1 + r2)
    dr = r1 - r2
    dg = g1 - g2
    db = b1 - b2
    return (2.0 + rmean / 256.0) * dr * dr + 4.0 * dg * dg + (2.0 + (255.0 - rmean) / 256.0) * db * db


def load_terrain_symbols(terrains_inc: Path = TERRAINS_INC) -> dict[str, int]:
    if not terrains_inc.is_file():
        raise CustomTilesetError(f"missing terrain include file: {terrains_inc}")
    out: dict[str, int] = {}
    for raw_line in terrains_inc.read_text(encoding="utf-8").splitlines():
        line = raw_line.split("@", 1)[0].strip()
        m = re.match(r"^\.equ\s+(TERRAIN_[A-Z0-9_]+)\s*,\s*(0x[0-9A-Fa-f]+|\d+)$", line)
        if m:
            sym = m.group(1)
            val = int(m.group(2), 0)
            if sym in TERRAIN_SENTINEL_NAMES:
                continue
            if 0 <= val < TERRAIN_MAX_CAPACITY:
                out[sym] = val
    if not out:
        raise CustomTilesetError(f"no TERRAIN_* constants found in {terrains_inc}")
    return out


def _resample_mode(name: str) -> Image.Resampling:
    mapping = {
        "nearest": Image.Resampling.NEAREST,
        "box": Image.Resampling.BOX,
        "bilinear": Image.Resampling.BILINEAR,
        "lanczos": Image.Resampling.LANCZOS,
    }
    if name not in mapping:
        raise CustomTilesetError(f"unsupported resample mode {name!r}; expected one of {sorted(mapping)}")
    return mapping[name]


def _load_metatile_rgba_16x16(
    src_path: Path,
    crop: Sequence[int] | None,
    resample: str,
) -> Image.Image:
    if not src_path.is_file():
        raise CustomTilesetError(f"missing metatile source image: {src_path}")
    with Image.open(src_path) as im:
        rgba = im.convert("RGBA")
    if crop is not None:
        if len(crop) != 4:
            raise CustomTilesetError(f"crop must have 4 integers [x0, y0, x1, y1], got {crop!r}")
        x0, y0, x1, y1 = (_require_int(v, f"crop[{i}]") for i, v in enumerate(crop))
        if not (0 <= x0 < x1 <= rgba.width and 0 <= y0 < y1 <= rgba.height):
            raise CustomTilesetError(f"crop {(x0, y0, x1, y1)} out of bounds for {rgba.width}x{rgba.height}")
        rgba = rgba.crop((x0, y0, x1, y1))
    if rgba.size != (16, 16):
        rgba = rgba.resize((16, 16), _resample_mode(resample))
    return rgba


def _median_cut_15(pixels: list[tuple[int, int, int]]) -> list[tuple[int, int, int]]:
    """Deterministic median-cut quantization producing up to 15 unique GBA RGB555 opaque colors."""
    if not pixels:
        return [snap_rgb555((0, 0, 0))] * 15
    snapped = [snap_rgb555(p) for p in pixels]
    unique_sorted = sorted(set(snapped))
    if len(unique_sorted) <= 15:
        padded = list(unique_sorted)
        while len(padded) < 15:
            padded.append(padded[-1])
        return padded

    buckets: list[list[tuple[int, int, int]]] = [snapped]
    while len(buckets) < 15:
        # Deterministically pick the splittable bucket with largest channel spread (tie-break by size, index)
        best_i = -1
        best_key = (-1, -1, -1)
        best_axis = 0
        for i, b in enumerate(buckets):
            if len(b) < 2:
                continue
            ranges = [
                max(c[ch] for c in b) - min(c[ch] for c in b)
                for ch in range(3)
            ]
            max_range = max(ranges)
            if max_range == 0:
                continue
            axis = ranges.index(max_range)
            key = (max_range, len(b), -i)
            if key > best_key:
                best_key = key
                best_i = i
                best_axis = axis
        if best_i < 0:
            break
        bucket = sorted(buckets.pop(best_i), key=lambda c: (c[best_axis], c[0], c[1], c[2]))
        mid = len(bucket) // 2
        buckets.append(bucket[:mid])
        buckets.append(bucket[mid:])

    centroids: list[tuple[int, int, int]] = []
    for b in buckets:
        n = len(b)
        avg = (
            sum(c[0] for c in b) // n,
            sum(c[1] for c in b) // n,
            sum(c[2] for c in b) // n,
        )
        centroids.append(snap_rgb555(avg))

    # Deduplicate and sort deterministically by luminance then RGB
    dedup = sorted(set(centroids), key=lambda c: (c[0] * 299 + c[1] * 587 + c[2] * 114, c))
    # Fill any remaining slots with farthest distinct snapped colors from the input
    if len(dedup) < 15:
        for cand in unique_sorted:
            if cand not in dedup:
                dedup.append(cand)
                if len(dedup) == 15:
                    break
    while len(dedup) < 15:
        dedup.append(dedup[-1])
    return dedup[:15]


def _quantize_16x16_to_bank(
    rgba: Image.Image,
    bank: Sequence[tuple[int, int, int]],
    *,
    opaque_only: bool = True,
) -> list[list[int]]:
    # Always reserve palette index 0 for GBA transparency; opaque pixels search indices 1..15.
    px = rgba.load()
    grid: list[list[int]] = []
    for y in range(16):
        row: list[int] = []
        for x in range(16):
            r, g, b, a = px[x, y]
            if a < 128 and not opaque_only:
                row.append(0)
                continue
            best_idx = 1
            best_d = _perceptual_rgb_dist2((r, g, b), bank[1])
            for idx in range(2, COLORS_PER_BANK):
                d = _perceptual_rgb_dist2((r, g, b), bank[idx])
                if d < best_d:
                    best_d = d
                    best_idx = idx
            row.append(best_idx)
        grid.append(row)
    return grid


def _subtile_key(block: list[list[int]]) -> bytes:
    return bytes(v for row in block for v in row)


def _hflip(block: list[list[int]]) -> list[list[int]]:
    return [list(reversed(row)) for row in block]


def _vflip(block: list[list[int]]) -> list[list[int]]:
    return [list(row) for row in reversed(block)]


def format_jasc_palette(banks: Sequence[Sequence[tuple[int, int, int]]]) -> str:
    if len(banks) != TOTAL_BANK_COUNT:
        raise CustomTilesetError(f"GBA FE8 map palette requires exactly {TOTAL_BANK_COUNT} banks, got {len(banks)}")
    lines = ["JASC-PAL", "0100", str(TOTAL_PALETTE_COLORS)]
    for b_idx, bank in enumerate(banks):
        if len(bank) != COLORS_PER_BANK:
            raise CustomTilesetError(f"palette bank {b_idx} requires {COLORS_PER_BANK} colors, got {len(bank)}")
        for rgb in bank:
            r, g, b = snap_rgb555(rgb)
            lines.append(f"{r} {g} {b}")
    # tools/gbagfx strictly requires CRLF line endings for JASC-PAL .pal files.
    return "\r\n".join(lines) + "\r\n"


def parse_jasc_palette(pal_text: str) -> list[list[tuple[int, int, int]]]:
    lines = [ln.strip() for ln in pal_text.splitlines() if ln.strip()]
    if len(lines) < 3 or lines[0] != "JASC-PAL":
        raise CustomTilesetError("expected JASC-PAL header")
    count = int(lines[2])
    if count != TOTAL_PALETTE_COLORS:
        raise CustomTilesetError(f"expected {TOTAL_PALETTE_COLORS} palette colors, got {count}")
    if len(lines) < 3 + count:
        raise CustomTilesetError(f"truncated palette: expected {count} entries, got {len(lines) - 3}")
    banks: list[list[tuple[int, int, int]]] = []
    for b in range(TOTAL_BANK_COUNT):
        bank: list[tuple[int, int, int]] = []
        for c in range(COLORS_PER_BANK):
            parts = lines[3 + b * COLORS_PER_BANK + c].split()
            if len(parts) != 3:
                raise CustomTilesetError(f"malformed RGB entry at {b * 16 + c}")
            r, g, b_ch = (int(v) for v in parts)
            if not (0 <= r <= 255 and 0 <= g <= 255 and 0 <= b_ch <= 255):
                raise CustomTilesetError(f"RGB out of 0..255 at {b * 16 + c}")
            bank.append((r, g, b_ch))
        banks.append(bank)
    return banks


def encode_object_type_png(tiles: Sequence[list[list[int]]], *, min_rows: int = 8) -> bytes:
    """Pack up to 1024 8x8 4bpp tiles into a 256px-wide gbagfx grayscale L-mode PNG."""
    n_tiles = len(tiles)
    if n_tiles > MAX_HARDWARE_TILES:
        raise CustomTilesetError(f"tileset uses {n_tiles} 8x8 tiles, exceeding GBA max {MAX_HARDWARE_TILES}")
    tile_rows = max(min_rows, (n_tiles + 31) // 32)
    h = tile_rows * 8
    w = 256
    buf = bytearray([255] * (w * h))  # index 0 -> gray 255
    for tid, block in enumerate(tiles):
        tx = (tid % 32) * 8
        ty = (tid // 32) * 8
        for ry in range(8):
            base = (ty + ry) * w + tx
            for rx in range(8):
                idx = block[ry][rx]
                if not 0 <= idx <= 15:
                    raise CustomTilesetError(f"tile {tid} pixel ({rx},{ry}) index {idx} out of 0..15")
                buf[base + rx] = (15 - idx) * 17
    im = Image.frombytes("L", (w, h), bytes(buf))
    out = io.BytesIO()
    im.save(out, format="PNG", optimize=False)
    return out.getvalue()


def format_tile_config_asm(
    quads: Sequence[tuple[int, int, int, int]],
    terrains: Sequence[str],
    *,
    banner: str = "",
) -> str:
    if len(quads) != METATILE_COUNT or len(terrains) != METATILE_COUNT:
        raise CustomTilesetError(
            f"TileConfiguration requires exactly {METATILE_COUNT} metatiles & terrains"
        )
    lines = ['\t.include "graphics/map/tile_config.inc"', "", "\t.section .rodata", ""]
    if banner:
        lines.append(f"@ {banner}")
    lines.append("@ 1024 metatiles (tile-graphics configuration): TL, TR, BL, BR corner tiles")
    for tl, tr, bl, br in quads:
        lines.append(f"\tmetatile 0x{tl:04X}, 0x{tr:04X}, 0x{bl:04X}, 0x{br:04X}")
    lines.append("")
    lines.append("@ 1024 terrain-type entries (1 byte per metatile)")
    for i in range(0, METATILE_COUNT, 4):
        chunk = terrains[i : i + 4]
        lines.append(f"\t.byte {', '.join(chunk)}")
    return "\n".join(lines) + "\n"


def _validate_map_dimensions(w: int, h: int, *, context: str = "map") -> None:
    if not (1 <= w <= 255 and 1 <= h <= 255):
        raise CustomTilesetError(f"{context} dimensions {w}x{h} outside FE8 u8 1..255 bounds")
    if w < MIN_MAP_WIDTH or h < MIN_MAP_HEIGHT:
        raise CustomTilesetError(
            f"{context} dimensions {w}x{h} smaller than GBA {MIN_MAP_WIDTH}x{MIN_MAP_HEIGHT} viewport "
            f"(RenderBmMap / InitBaseTilesBmMap require >= {MIN_MAP_WIDTH}x{MIN_MAP_HEIGHT})"
        )
    # InitBaseTilesBmMap() increments gBmMapSize.y++ and reads W*(H+1) halfwords from gBmMapBuffer + 1
    # before zeroing the final bottom row, so total source read spans 2 + 2 * W * (H + 1) bytes.
    source_read_bytes = 2 + 2 * w * (h + 1)
    if source_read_bytes > MAX_MAP_BUFFER_BYTES:
        raise CustomTilesetError(
            f"{context} dimensions {w}x{h} cause InitBaseTilesBmMap to read {source_read_bytes} bytes, "
            f"exceeding gBmMapBuffer limit of {MAX_MAP_BUFFER_BYTES} bytes (require W*(H+1) <= 1023)"
        )
    runtime_pool_bytes = (h + 4) * (w + 6)
    if runtime_pool_bytes > MAX_MAP_POOL_BYTES:
        raise CustomTilesetError(
            f"{context} dimensions {w}x{h} require {runtime_pool_bytes} bytes in BmMapInit, "
            f"exceeding sBmMap*Pool limit of {MAX_MAP_POOL_BYTES} bytes (0x7B8)"
        )
    base_tiles_pool_bytes = (h + 1) * (4 + 2 * w)
    if base_tiles_pool_bytes > MAX_BASE_TILES_POOL_BYTES:
        raise CustomTilesetError(
            f"{context} dimensions {w}x{h} require {base_tiles_pool_bytes} bytes in InitBaseTilesBmMap, "
            f"exceeding sBmBaseTilesPool limit of {MAX_BASE_TILES_POOL_BYTES} bytes"
        )


def encode_mar_bytes(grid: Sequence[Sequence[int]]) -> bytes:
    """Encode a 2D metatile ID grid (0..1023) to FE8 `.mar` (`u16` `metatile << 5`)."""
    if not grid or not grid[0]:
        raise CustomTilesetError("map grid must be non-empty")
    h = len(grid)
    w = len(grid[0])
    _validate_map_dimensions(w, h, context=".mar map")
    out = bytearray()
    for y, row in enumerate(grid):
        if len(row) != w:
            raise CustomTilesetError(f"map grid row {y} length {len(row)} != {w}")
        for x, mt in enumerate(row):
            if not (0 <= mt < METATILE_COUNT):
                raise CustomTilesetError(f"map cell ({x},{y}) metatile {mt} out of 0..1023")
            out.extend(struct.pack("<H", mt << 5))
    return bytes(out)


def encode_tmx_safe_v1(grid: Sequence[Sequence[int]]) -> str:
    """Encode a 2D metatile ID grid to strict `tmx-safe-v1` XML (`GID = (metatile << 2) + 1`)."""
    if not grid or not grid[0]:
        raise CustomTilesetError("map grid must be non-empty")
    h = len(grid)
    w = len(grid[0])
    _validate_map_dimensions(w, h, context="tmx-safe-v1 map")
    csv_rows = []
    for y, row in enumerate(grid):
        if len(row) != w:
            raise CustomTilesetError(f"map grid row {y} length {len(row)} != {w}")
        gids = []
        for x, mt in enumerate(row):
            if not (0 <= mt < METATILE_COUNT):
                raise CustomTilesetError(f"map cell ({x},{y}) metatile {mt} out of 0..1023")
            gids.append(str((mt << 2) + 1))
        suffix = "," if y + 1 < h else ""
        csv_rows.append(",".join(gids) + suffix)
    csv_body = "\n".join(csv_rows)
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        f'<map version="1.10" tiledversion="1.10.2" orientation="orthogonal" renderorder="right-down" '
        f'width="{w}" height="{h}" tilewidth="16" tileheight="16" infinite="0">\n'
        ' <tileset firstgid="1" name="fe8-metatiles-16px-4096" tilewidth="16" tileheight="16" tilecount="4096" columns="64"/>\n'
        f' <layer id="1" name="Main" width="{w}" height="{h}">\n'
        '  <data encoding="csv">\n'
        f'{csv_body}\n'
        '  </data>\n'
        ' </layer>\n'
        '</map>\n'
    )


def render_tileset_atlas_png(
    tiles: Sequence[list[list[int]]],
    banks: Sequence[Sequence[tuple[int, int, int]]],
    quads: Sequence[tuple[int, int, int, int]],
    active_metatiles: Sequence[int],
    *,
    columns: int = 8,
    fog: bool = False,
    backdrop_rgb: tuple[int, int, int] = (0, 0, 0),
) -> bytes:
    """Render a 16x16-per-tile preview atlas using native GBA RGB555 expansion and transparent index-0 backdrop."""
    count = max(1, len(active_metatiles))
    cols = min(columns, count)
    rows = (count + cols - 1) // cols
    expanded_banks = [[expand_rgb555_for_display(c) for c in bank] for bank in banks]
    im = Image.new("RGB", (cols * 16, rows * 16), backdrop_rgb)
    px = im.load()
    offsets = ((0, 0), (8, 0), (0, 8), (8, 8))
    for i, mt_id in enumerate(active_metatiles):
        mx = (i % cols) * 16
        my = (i // cols) * 16
        for entry, (ox, oy) in zip(quads[mt_id], offsets):
            tid = entry & 0x3FF
            hflip = bool(entry & 0x400)
            vflip = bool(entry & 0x800)
            pbank = ((entry >> 12) & 0xF) + (5 if fog else 0)
            pal = expanded_banks[pbank]
            block = tiles[tid] if tid < len(tiles) else [[0] * 8 for _ in range(8)]
            for ry in range(8):
                sy = (7 - ry) if vflip else ry
                for rx in range(8):
                    sx = (7 - rx) if hflip else rx
                    cidx = block[sy][sx]
                    px[mx + ox + rx, my + oy + ry] = backdrop_rgb if cidx == 0 else pal[cidx]
    out = io.BytesIO()
    im.save(out, format="PNG", optimize=False)
    return out.getvalue()


def format_tiled_tsx(
    tileset_name: str,
    atlas_rel_path: str,
    active_metatiles: Sequence[int],
    metatile_names: dict[int, str],
    terrains: Sequence[str],
    *,
    columns: int = 8,
) -> str:
    count = max(1, len(active_metatiles))
    cols = min(columns, count)
    rows = (count + cols - 1) // cols
    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        f'<tileset version="1.10" tiledversion="1.10.2" name={quoteattr(tileset_name)} '
        f'tilewidth="16" tileheight="16" tilecount="{count}" columns="{cols}">',
        f' <image source={quoteattr(atlas_rel_path)} width="{cols * 16}" height="{rows * 16}"/>',
    ]
    for idx, mt_id in enumerate(active_metatiles):
        name = metatile_names.get(mt_id, f"mt_{mt_id}")
        terr = terrains[mt_id]
        lines.extend([
            f' <tile id="{idx}">',
            '  <properties>',
            f'   <property name="fe8_metatile_id" type="int" value="{mt_id}"/>',
            f'   <property name="fe8_tmx_gid" type="int" value="{(mt_id << 2) + 1}"/>',
            f'   <property name="fe8_name" value={quoteattr(name)}/>',
            f'   <property name="fe8_terrain" value={quoteattr(terr)}/>',
            '  </properties>',
            ' </tile>',
        ])
    lines.append("</tileset>")
    tsx_text = "\n".join(lines) + "\n"
    try:
        ElementTree.fromstring(tsx_text)
    except ElementTree.ParseError as exc:
        raise CustomTilesetError(f"generated TSX XML is malformed: {exc}") from exc
    return tsx_text


def _load_tsx_metatile_map(tsx_path: Path) -> tuple[str, dict[int, int]]:
    """Parse a generated custom-tileset `.tsx` and return (tileset_name, {local_tile_id: fe8_metatile_id})."""
    if not tsx_path.is_file():
        raise CustomTilesetError(f"missing TSX tileset file: {tsx_path}")
    raw = tsx_path.read_bytes()
    if b"<!" in raw:
        raise CustomTilesetError(f"{tsx_path}: XML DTD/entity declarations are unsupported")
    try:
        root = ElementTree.fromstring(raw.decode("utf-8"))
    except (UnicodeDecodeError, ElementTree.ParseError) as exc:
        raise CustomTilesetError(f"{tsx_path}: malformed TSX XML: {exc}") from exc
    if root.tag != "tileset":
        raise CustomTilesetError(f"{tsx_path}: root element must be <tileset>")
    ts_name = root.attrib.get("name", "")
    mapping: dict[int, int] = {}
    for tile_el in root.findall("./tile"):
        local_id = int(tile_el.attrib["id"])
        mt_id: int | None = None
        for prop in tile_el.findall("./properties/property"):
            if prop.attrib.get("name") == "fe8_metatile_id":
                mt_id = int(prop.attrib["value"])
                break
        if mt_id is None or not (1 <= mt_id < METATILE_COUNT):
            raise CustomTilesetError(f"{tsx_path}: tile id={local_id} missing valid fe8_metatile_id property")
        mapping[local_id] = mt_id
    if not mapping:
        raise CustomTilesetError(f"{tsx_path}: TSX defines no FE8 tile mappings")
    return ts_name, mapping


def import_authored_tmx(
    tsx_path: Path,
    authored_tmx_path: Path,
    *,
    tmx_out: Path | None = None,
    mar_out: Path | None = None,
) -> dict[str, Any]:
    """Convert a Tiled-authored `.tmx` referencing a generated `.tsx` into canonical `tmx-safe-v1` (and optional `.mar`).

    Tiled writes compact local GIDs (`firstgid + tile.id`) for external `.tsx` palettes rather than FE8's
    `(metatile_id << 2) + 1` encoding. This converter remaps every cell strictly through the `.tsx`'s
    `fe8_metatile_id` properties, validates FE8 viewport/pool dimensions, rejects flip flags or unmapped IDs,
    and emits canonical `tmx-safe-v1` verified by `scripts/assets/tmx.py:parse_tmx`.
    """
    ts_name, local_to_mt = _load_tsx_metatile_map(tsx_path)
    if not authored_tmx_path.is_file():
        raise CustomTilesetError(f"missing authored TMX file: {authored_tmx_path}")
    raw = authored_tmx_path.read_bytes()
    if b"<!" in raw:
        raise CustomTilesetError(f"{authored_tmx_path}: XML DTD/entity declarations are unsupported")
    try:
        root = ElementTree.fromstring(raw.decode("utf-8"))
    except (UnicodeDecodeError, ElementTree.ParseError) as exc:
        raise CustomTilesetError(f"{authored_tmx_path}: malformed TMX XML: {exc}") from exc
    if root.tag != "map":
        raise CustomTilesetError(f"{authored_tmx_path}: root element must be <map>")
    if root.attrib.get("orientation") != "orthogonal":
        raise CustomTilesetError(
            f"{authored_tmx_path}: unsupported map orientation {root.attrib.get('orientation')!r} (expected 'orthogonal')"
        )
    if root.attrib.get("renderorder", "right-down") != "right-down":
        raise CustomTilesetError(
            f"{authored_tmx_path}: unsupported renderorder {root.attrib.get('renderorder')!r} (expected 'right-down')"
        )
    if root.attrib.get("tilewidth") != "16" or root.attrib.get("tileheight") != "16":
        raise CustomTilesetError(
            f"{authored_tmx_path}: unsupported tile dimensions "
            f"{root.attrib.get('tilewidth')!r}x{root.attrib.get('tileheight')!r} (expected 16x16)"
        )
    if root.attrib.get("infinite", "0") != "0":
        raise CustomTilesetError(f"{authored_tmx_path}: infinite TMX maps are unsupported")
    for child in list(root):
        if child.tag not in {"tileset", "layer"}:
            raise CustomTilesetError(
                f"{authored_tmx_path}: unsupported <map> child <{child.tag}> "
                "(only a single <tileset> and single flat <layer> are supported)"
            )
    if len(root.findall(".//layer")) != 1:
        raise CustomTilesetError(f"{authored_tmx_path}: expected exactly 1 tile <layer>")

    w = int(root.attrib["width"])
    h = int(root.attrib["height"])
    _validate_map_dimensions(w, h, context=f"authored TMX {authored_tmx_path}")

    tilesets = root.findall("./tileset")
    if len(tilesets) != 1:
        raise CustomTilesetError(f"{authored_tmx_path}: expected exactly 1 <tileset>, got {len(tilesets)}")
    ts_el = tilesets[0]
    firstgid = int(ts_el.attrib.get("firstgid", "0"))
    if firstgid <= 0:
        raise CustomTilesetError(f"{authored_tmx_path}: invalid tileset firstgid {firstgid!r}")
    src_attr = ts_el.attrib.get("source")
    if not src_attr:
        raise CustomTilesetError(f"{authored_tmx_path}: authored TMX must reference external TSX source")
    resolved_src = (authored_tmx_path.parent / src_attr).resolve()
    if resolved_src != tsx_path.resolve():
        raise CustomTilesetError(
            f"{authored_tmx_path}: tileset source {src_attr!r} resolves to {resolved_src}, expected {tsx_path.resolve()}"
        )

    layers = root.findall("./layer")
    if len(layers) != 1:
        raise CustomTilesetError(f"{authored_tmx_path}: expected exactly 1 <layer>, got {len(layers)}")
    layer_el = layers[0]
    layer_w = int(layer_el.attrib.get("width", "-1"))
    layer_h = int(layer_el.attrib.get("height", "-1"))
    if layer_w != w or layer_h != h:
        raise CustomTilesetError(
            f"{authored_tmx_path}: layer dimensions {layer_w}x{layer_h} do not match map dimensions {w}x{h}"
        )
    for pos_attr in ("x", "y", "offsetx", "offsety"):
        if pos_attr in layer_el.attrib:
            try:
                pos_val = float(layer_el.attrib[pos_attr])
            except ValueError as exc:
                raise CustomTilesetError(
                    f"{authored_tmx_path}: invalid layer {pos_attr}={layer_el.attrib[pos_attr]!r}"
                ) from exc
            if pos_val != 0.0:
                raise CustomTilesetError(
                    f"{authored_tmx_path}: nonzero layer {pos_attr}={layer_el.attrib[pos_attr]!r} is unsupported"
                )
    data_el = layer_el.find("./data")
    if data_el is None or data_el.attrib.get("encoding") != "csv" or data_el.text is None or list(data_el):
        raise CustomTilesetError(f"{authored_tmx_path}: layer must use flat CSV <data encoding=\"csv\">")

    tokens = [tok.strip() for tok in data_el.text.strip().split(",") if tok.strip() != ""]
    if len(tokens) != w * h:
        raise CustomTilesetError(f"{authored_tmx_path}: expected {w * h} CSV cells, got {len(tokens)}")

    grid: list[list[int]] = []
    for y in range(h):
        row: list[int] = []
        for x in range(w):
            gid = int(tokens[y * w + x])
            if gid & 0xE0000000:
                raise CustomTilesetError(
                    f"{authored_tmx_path}: cell ({x},{y}) GID 0x{gid:08X} uses unsupported Tiled flip/rotate flags"
                )
            if gid == 0:
                raise CustomTilesetError(f"{authored_tmx_path}: cell ({x},{y}) is empty (GID 0)")
            local_id = gid - firstgid
            if local_id not in local_to_mt:
                raise CustomTilesetError(
                    f"{authored_tmx_path}: cell ({x},{y}) GID {gid} (local tile {local_id}) not in {tsx_path.name}"
                )
            row.append(local_to_mt[local_id])
        grid.append(row)

    safe_tmx_text = encode_tmx_safe_v1(grid)
    mar_bytes = encode_mar_bytes(grid)
    written: list[str] = []
    if tmx_out is not None:
        tmx_out.parent.mkdir(parents=True, exist_ok=True)
        tmx_out.write_text(safe_tmx_text, encoding="utf-8")
        tmx_adapter.parse_tmx(str(tmx_out))
        written.append(str(tmx_out))
    if mar_out is not None:
        mar_out.parent.mkdir(parents=True, exist_ok=True)
        mar_out.write_bytes(mar_bytes)
        mar_out.with_suffix(".json").write_text(json.dumps({"width": w, "height": h}, indent=2) + "\n", encoding="utf-8")
        written.extend([str(mar_out), str(mar_out.with_suffix(".json"))])
    return {
        "tileset": ts_name,
        "width": w,
        "height": h,
        "cells": w * h,
        "written": written,
    }


def render_gba_map_png(
    object_type_png: Path,
    palette_pal: Path,
    tile_config_asm: Path,
    grid: Sequence[Sequence[int]],
    *,
    fog: bool = False,
    scale: int = 3,
    backdrop_rgb: tuple[int, int, int] = (0, 0, 0),
) -> Image.Image:
    """Render a pixel-accurate GBA map image matching native RGB555 expansion and transparent index-0 backdrop."""
    raw_banks = parse_jasc_palette(palette_pal.read_text(encoding="utf-8"))
    banks = [[expand_rgb555_for_display(c) for c in bank] for bank in raw_banks]
    with Image.open(object_type_png) as im:
        if im.mode not in ("L", "P"):
            raise CustomTilesetError(f"{object_type_png}: expected L or P mode PNG, got {im.mode}")
        w_img, h_img = im.size
        raw = im.tobytes()
        mode = im.mode
    tiles: list[list[list[int]]] = []
    for ty in range(0, h_img, 8):
        for tx in range(0, w_img, 8):
            block = []
            for ry in range(8):
                base = (ty + ry) * w_img + tx
                row = [
                    (raw[base + rx] & 0x0F) if mode == "P" else (15 - (raw[base + rx] & 0x0F))
                    for rx in range(8)
                ]
                block.append(row)
            tiles.append(block)

    tc_text = tile_config_asm.read_text(encoding="utf-8")
    quads = [
        tuple(int(tok.strip(), 0) for tok in m.group(1).split(","))
        for m in re.finditer(r"\bmetatile\s+([^\n]+)", tc_text)
    ]
    if len(quads) != METATILE_COUNT:
        raise CustomTilesetError(f"{tile_config_asm}: expected {METATILE_COUNT} metatiles, got {len(quads)}")

    mh = len(grid)
    mw = len(grid[0])
    out = Image.new("RGB", (mw * 16, mh * 16), backdrop_rgb)
    px = out.load()
    offsets = ((0, 0), (8, 0), (0, 8), (8, 8))
    for gy, row in enumerate(grid):
        for gx, mt_id in enumerate(row):
            for entry, (ox, oy) in zip(quads[mt_id], offsets):
                tid = entry & 0x3FF
                hflip = bool(entry & 0x400)
                vflip = bool(entry & 0x800)
                pbank = ((entry >> 12) & 0xF) + (5 if fog else 0)
                pal = banks[pbank]
                block = tiles[tid] if tid < len(tiles) else [[0] * 8 for _ in range(8)]
                for ry in range(8):
                    sy = (7 - ry) if vflip else ry
                    for rx in range(8):
                        sx = (7 - rx) if hflip else rx
                        cidx = block[sy][sx]
                        px[gx * 16 + ox + rx, gy * 16 + oy + ry] = backdrop_rgb if cidx == 0 else pal[cidx]
    if scale > 1:
        out = out.resize((mw * 16 * scale, mh * 16 * scale), Image.Resampling.NEAREST)
    return out


def load_tileset_spec(spec_path: Path) -> dict[str, Any]:
    data = json.loads(spec_path.read_text(encoding="utf-8"))
    if data.get("$schema") != SCHEMA_ID:
        raise CustomTilesetError(f"{spec_path}: expected $schema {SCHEMA_ID!r}, got {data.get('$schema')!r}")
    for key in ("name", "tileset_id", "outputs", "metatiles"):
        if key not in data:
            raise CustomTilesetError(f"{spec_path}: missing required key {key!r}")
    if not isinstance(data["name"], str) or not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]*", data["name"]):
        raise CustomTilesetError(f"{spec_path}: name must be an identifier, got {data['name']!r}")
    ts_id = data["tileset_id"]
    if isinstance(ts_id, bool) or not isinstance(ts_id, int) or ts_id <= 0:
        raise CustomTilesetError(f"{spec_path}: tileset_id must be a positive integer, got {ts_id!r}")
    if not isinstance(data["metatiles"], list) or not data["metatiles"]:
        raise CustomTilesetError(f"{spec_path}: metatiles must be a non-empty list")
    return data


def compile_custom_tileset(
    spec_path: Path,
    *,
    repo_root: Path = REPO_ROOT,
    terrains_inc: Path | None = None,
) -> tuple[dict[Path, bytes], dict[str, Any]]:
    """Compile a `fe8.custom-tileset.v1` spec in memory into deterministic output files + summary."""
    spec = load_tileset_spec(spec_path)
    t_inc = terrains_inc if terrains_inc is not None else (repo_root / "graphics/map/terrains.inc")
    terrain_syms = load_terrain_symbols(t_inc)

    max_tiles = _require_int(spec.get("max_tiles", SINGLE_BANK_TILES), "max_tiles")
    if not (1 <= max_tiles <= MAX_HARDWARE_TILES):
        raise CustomTilesetError(f"max_tiles {max_tiles} must be in 1..{MAX_HARDWARE_TILES}")

    # Validate optional chapter asset registration slots
    slots = spec.get("asset_slots", {})
    if slots:
        seen_slot_ids: set[int] = set()
        for role in ("obj1_id", "obj2_id", "palette_id", "tile_config_id", "obj_anim_id", "palette_anim_id", "main_layer_id"):
            if role not in slots or slots[role] is None:
                continue
            sid = _require_int(slots[role], f"asset_slots.{role}")
            if sid != 0 and not (236 <= sid <= 255):
                raise CustomTilesetError(
                    f"asset_slots.{role} must be 0 (unused) or in reserved custom range 236..255, got {sid!r}"
                )
            if sid != 0:
                if sid in seen_slot_ids:
                    raise CustomTilesetError(f"duplicate chapter asset slot {sid} in asset_slots")
                seen_slot_ids.add(sid)

    # Validate optional reserved animation VRAM tile window
    reserved_anim_tiles: set[int] = set()
    anim_cfg = spec.get("tile_animations")
    if anim_cfg is not None:
        start_tile = _require_int(anim_cfg.get("start_tile", MAP_ANIM_START_TILE), "tile_animations.start_tile")
        tile_count = _require_int(anim_cfg.get("tile_count", 0), "tile_animations.tile_count")
        if tile_count < 0 or start_tile < 1 or start_tile + tile_count > max_tiles:
            raise CustomTilesetError(
                f"tile_animations window [{start_tile}..{start_tile + tile_count - 1}] invalid for max_tiles={max_tiles}"
            )
        if tile_count > 0 and start_tile != MAP_ANIM_START_TILE:
            raise CustomTilesetError(
                f"nonempty tile_animations window must start at 0x{MAP_ANIM_START_TILE:X} "
                f"(matching BMapVSync_UpdateMapImgAnimations in src/bmio.c), got 0x{start_tile:X}"
            )
        reserved_anim_tiles.update(range(start_tile, start_tile + tile_count))

    raw_transparent = spec.get("transparent_rgb", DEFAULT_TRANSPARENT_RGB)
    if not isinstance(raw_transparent, (list, tuple)) or len(raw_transparent) != 3:
        raise CustomTilesetError(f"transparent_rgb must contain 3 ints [r, g, b], got {raw_transparent!r}")
    transparent_rgb = snap_rgb555(
        tuple(_require_int(v, f"transparent_rgb[{i}]") for i, v in enumerate(raw_transparent))  # type: ignore[arg-type]
    )
    fog_scale_raw = spec.get("fog_scale", [0.58, 0.60, 0.68])
    if len(fog_scale_raw) != 3:
        raise CustomTilesetError("fog_scale must contain 3 floats [r, g, b]")
    fog_scale = (float(fog_scale_raw[0]), float(fog_scale_raw[1]), float(fog_scale_raw[2]))

    # Load and validate every declared metatile
    metatile_entries: list[dict[str, Any]] = []
    seen_mt_ids: set[int] = set()
    bank_pixels: dict[int, list[tuple[int, int, int]]] = {b: [] for b in range(DAYLIGHT_BANK_COUNT)}

    for raw_mt in spec["metatiles"]:
        mt_id = _require_int(raw_mt["metatile_id"], "metatile_id")
        mt_name = str(raw_mt["name"])
        pal_bank = _require_int(raw_mt["palette_bank"], f"{mt_name}: palette_bank")
        terrain = str(raw_mt["terrain"])
        resample = str(raw_mt.get("resample", "box"))
        opaque_only = raw_mt.get("opaque_only", True)
        if not isinstance(opaque_only, bool):
            raise CustomTilesetError(f"{mt_name}: opaque_only must be a boolean, got {opaque_only!r}")
        crop = raw_mt.get("crop")
        src_path = repo_root / str(raw_mt["source_image"])

        if not (1 <= mt_id < METATILE_COUNT):
            raise CustomTilesetError(f"{mt_name}: metatile_id {mt_id} must be in 1..1023 (0 is reserved blank)")
        if mt_id in seen_mt_ids:
            raise CustomTilesetError(f"{mt_name}: duplicate metatile_id {mt_id}")
        seen_mt_ids.add(mt_id)
        if not (0 <= pal_bank < DAYLIGHT_BANK_COUNT):
            raise CustomTilesetError(
                f"{mt_name}: palette_bank {pal_bank} must be in 0..{DAYLIGHT_BANK_COUNT - 1} (banks 5..9 are fog-of-war)"
            )
        if terrain not in terrain_syms:
            raise CustomTilesetError(f"{mt_name}: unknown terrain symbol {terrain!r}")

        rgba = _load_metatile_rgba_16x16(src_path, crop, resample)
        px = rgba.load()
        for y in range(16):
            for x in range(16):
                r, g, b, a = px[x, y]
                if a >= 128 or opaque_only:
                    bank_pixels[pal_bank].append((r, g, b))

        metatile_entries.append({
            "metatile_id": mt_id,
            "name": mt_name,
            "palette_bank": pal_bank,
            "terrain": terrain,
            "opaque_only": opaque_only,
            "rgba": rgba,
        })

    # Build 5 daylight palette banks (0..4) + 5 fog-of-war banks (5..9)
    explicit_banks = spec.get("explicit_palette_banks", {})
    daylight_banks: list[list[tuple[int, int, int]]] = []
    for b in range(DAYLIGHT_BANK_COUNT):
        b_key = str(b)
        if b_key in explicit_banks:
            raw_bank = explicit_banks[b_key]
            if not isinstance(raw_bank, list) or len(raw_bank) != COLORS_PER_BANK:
                raise CustomTilesetError(
                    f"explicit_palette_banks['{b_key}'] must have exactly {COLORS_PER_BANK} [r,g,b] entries"
                )
            daylight_banks.append([
                snap_rgb555((
                    _require_int(c[0], f"explicit_palette_banks['{b_key}'][{idx}][0]"),
                    _require_int(c[1], f"explicit_palette_banks['{b_key}'][{idx}][1]"),
                    _require_int(c[2], f"explicit_palette_banks['{b_key}'][{idx}][2]"),
                ))
                for idx, c in enumerate(raw_bank)
            ])
        else:
            colors15 = _median_cut_15(bank_pixels[b])
            daylight_banks.append([transparent_rgb, *colors15])

    explicit_fog = spec.get("explicit_fog_banks", {})
    fog_banks: list[list[tuple[int, int, int]]] = []
    for b in range(DAYLIGHT_BANK_COUNT):
        b_key = str(b)
        if b_key in explicit_fog:
            raw_bank = explicit_fog[b_key]
            if not isinstance(raw_bank, list) or len(raw_bank) != COLORS_PER_BANK:
                raise CustomTilesetError(
                    f"explicit_fog_banks['{b_key}'] must have exactly {COLORS_PER_BANK} [r,g,b] entries"
                )
            fog_banks.append([
                snap_rgb555((
                    _require_int(c[0], f"explicit_fog_banks['{b_key}'][{idx}][0]"),
                    _require_int(c[1], f"explicit_fog_banks['{b_key}'][{idx}][1]"),
                    _require_int(c[2], f"explicit_fog_banks['{b_key}'][{idx}][2]"),
                ))
                for idx, c in enumerate(raw_bank)
            ])
        else:
            fog_banks.append([derive_fog_color(c, fog_scale) for c in daylight_banks[b]])

    all_banks = daylight_banks + fog_banks
    pal_text = format_jasc_palette(all_banks)

    # Slice metatiles into 8x8 4bpp subtiles with deterministic H/V/HV flip deduplication
    tiles: list[list[list[int]]] = [[[0] * 8 for _ in range(8)]]  # tile 0 = blank sentinel
    tile_index_map: dict[bytes, tuple[int, int]] = {}  # key -> (tile_id, flip_bits)

    def _register_tile(tid: int, block: list[list[int]]) -> None:
        variants = (
            (block, 0x0000),
            (_hflip(block), 0x0400),
            (_vflip(block), 0x0800),
            (_vflip(_hflip(block)), 0x0C00),
        )
        for vblock, fbits in variants:
            k = _subtile_key(vblock)
            if k not in tile_index_map:
                tile_index_map[k] = (tid, fbits)

    _register_tile(0, tiles[0])

    def _alloc_subtile(block: list[list[int]]) -> tuple[int, int]:
        k = _subtile_key(block)
        if k in tile_index_map:
            return tile_index_map[k]
        while len(tiles) in reserved_anim_tiles:
            tiles.append([[0] * 8 for _ in range(8)])
        tid = len(tiles)
        if tid >= max_tiles:
            raise CustomTilesetError(
                f"tileset exceeded max_tiles={max_tiles} during subtile packing (attempted tile {tid})"
            )
        tiles.append(block)
        _register_tile(tid, block)
        return (tid, 0x0000)

    quads: list[tuple[int, int, int, int]] = [(0x0000, 0x0000, 0x0000, 0x0000)] * METATILE_COUNT
    terrains: list[str] = ["TERRAIN_NONE"] * METATILE_COUNT
    metatile_names: dict[int, str] = {}
    default_by_terrain: dict[str, int] = {}
    dedup_hits = 0
    total_subtiles = 0

    for entry in sorted(metatile_entries, key=lambda e: e["metatile_id"]):
        mt_id = entry["metatile_id"]
        pal_bank = entry["palette_bank"]
        terrain = entry["terrain"]
        idx16 = _quantize_16x16_to_bank(
            entry["rgba"], daylight_banks[pal_bank], opaque_only=entry["opaque_only"]
        )
        subtiles = (
            [row[0:8] for row in idx16[0:8]],    # TL
            [row[8:16] for row in idx16[0:8]],   # TR
            [row[0:8] for row in idx16[8:16]],   # BL
            [row[8:16] for row in idx16[8:16]],  # BR
        )
        tsa_entries: list[int] = []
        for sub in subtiles:
            total_subtiles += 1
            if _subtile_key(sub) in tile_index_map:
                dedup_hits += 1
            tid, flip_bits = _alloc_subtile(sub)
            tsa_entries.append((pal_bank << 12) | flip_bits | tid)
        quads[mt_id] = tuple(tsa_entries)  # type: ignore[assignment]
        terrains[mt_id] = terrain
        metatile_names[mt_id] = entry["name"]
        default_by_terrain.setdefault(terrain, mt_id)

    active_mts = sorted(seen_mt_ids)
    outputs_cfg = spec["outputs"]
    files: dict[Path, bytes] = {}

    obj_png_rel = str(outputs_cfg["object_type_png"])
    pal_rel = str(outputs_cfg["palette_pal"])
    tc_asm_rel = str(outputs_cfg["tile_config_asm"])

    files[repo_root / obj_png_rel] = encode_object_type_png(tiles)
    files[repo_root / pal_rel] = pal_text.encode("utf-8")
    files[repo_root / tc_asm_rel] = format_tile_config_asm(
        quads, terrains, banner=f"Generated by scripts/assets/custom_tileset.py ({spec['name']})"
    ).encode("utf-8")

    # Emit declarative map_rules.json for scripts/assets/map_lint.py
    if "map_rules_json" in outputs_cfg:
        rules_rel = str(outputs_cfg["map_rules_json"])
        ts_key = str(spec["tileset_id"])
        rules_doc = {
            "version": 1,
            "description": f"Generated map_lint ruleset for custom tileset {spec['name']} (issue #709).",
            "tilesets": {
                ts_key: {
                    "name": spec["name"],
                    "object_type_png": obj_png_rel,
                    "tile_config_asm": tc_asm_rel,
                    "palette_pal": pal_rel,
                    "anim_png": None,
                    "open_ground_groups": spec.get("open_ground_groups", {}),
                    "default_by_terrain": default_by_terrain,
                }
            },
            "rules": [
                {
                    "id": "valid-metatile-and-allowed-palette",
                    "kind": "allowed_metatiles",
                    "enabled": True,
                    "severity": "error",
                    "autofix": True,
                    "description": "Reject TERRAIN_NONE and out-of-range metatiles in custom tileset maps.",
                },
                {
                    "id": "no-unscripted-damaged-walls",
                    "kind": "forbid_terrain",
                    "enabled": True,
                    "severity": "warning",
                    "autofix": False,
                    "forbidden_terrains": ["TERRAIN_WALL_DAMAGED"],
                    "replace_with_terrain": "TERRAIN_WALL_REGULAR",
                    "description": "Warn on damaged walls unless explicitly scripted with chapter obstacle HP.",
                },
            ],
        }
        files[repo_root / rules_rel] = (json.dumps(rules_doc, indent=2) + "\n").encode("utf-8")

    # Emit Tiled .tsx + preview atlas PNG
    if "tiled_atlas_png" in outputs_cfg:
        atlas_rel = str(outputs_cfg["tiled_atlas_png"])
        atlas_cols = _require_int(spec.get("tiled_atlas_columns", 8), "tiled_atlas_columns")
        if atlas_cols <= 0:
            raise CustomTilesetError(f"tiled_atlas_columns must be positive, got {atlas_cols}")
        files[repo_root / atlas_rel] = render_tileset_atlas_png(
            tiles, all_banks, quads, active_mts, columns=atlas_cols, fog=False
        )
        if "tiled_tsx" in outputs_cfg:
            tsx_rel = str(outputs_cfg["tiled_tsx"])
            tsx_path = repo_root / tsx_rel
            atlas_path = repo_root / atlas_rel
            atlas_source_rel = Path(os.path.relpath(atlas_path, tsx_path.parent)).as_posix()
            files[tsx_path] = format_tiled_tsx(
                spec["name"], atlas_source_rel, active_mts, metatile_names, terrains, columns=atlas_cols
            ).encode("utf-8")

    # Emit optional sample .mar & tmx-safe-v1 .tmx maps
    sample_summaries: list[dict[str, Any]] = []
    for sm in spec.get("sample_maps", []):
        sm_name = str(sm["name"])
        grid = [
            [_require_int(c, f"sample_map {sm_name} cell ({x},{y})") for x, c in enumerate(row)]
            for y, row in enumerate(sm["grid"])
        ]
        h = len(grid)
        w = len(grid[0]) if h else 0
        sm_w = _require_int(sm["width"], f"sample_map {sm_name}.width")
        sm_h = _require_int(sm["height"], f"sample_map {sm_name}.height")
        if w != sm_w or h != sm_h:
            raise CustomTilesetError(f"sample_map {sm_name}: grid {w}x{h} != declared {sm_w}x{sm_h}")
        _validate_map_dimensions(w, h, context=f"sample_map {sm_name}")
        for y, row in enumerate(grid):
            for x, mt_id in enumerate(row):
                if mt_id not in seen_mt_ids:
                    raise CustomTilesetError(
                        f"sample_map {sm_name} ({x},{y}) uses undeclared metatile {mt_id}"
                    )
        if "mar_output" in sm:
            mar_path = repo_root / str(sm["mar_output"])
            files[mar_path] = encode_mar_bytes(grid)
            files[mar_path.with_suffix(".json")] = (
                json.dumps({"width": w, "height": h}, indent=2) + "\n"
            ).encode("utf-8")
        if "tmx_output" in sm:
            tmx_text = encode_tmx_safe_v1(grid)
            files[repo_root / str(sm["tmx_output"])] = tmx_text.encode("utf-8")
        sample_summaries.append({"name": sm_name, "width": w, "height": h})

    summary = {
        "schema": SCHEMA_ID,
        "name": spec["name"],
        "tileset_id": spec["tileset_id"],
        "active_metatiles": len(active_mts),
        "unique_8x8_tiles": len(tiles),
        "max_tiles": max_tiles,
        "subtiles_processed": total_subtiles,
        "subtile_dedup_hits": dedup_hits,
        "palette_colors": TOTAL_PALETTE_COLORS,
        "sample_maps": sample_summaries,
        "outputs": sorted(str(p.relative_to(repo_root)) for p in files),
    }
    return files, summary


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    for cmd in ("build", "check", "validate"):
        p = sub.add_parser(cmd)
        p.add_argument("--spec", type=Path, required=True, help="fe8.custom-tileset.v1 JSON spec path")
        p.add_argument("--repo-root", type=Path, default=REPO_ROOT)

    p_ren = sub.add_parser("render-map")
    p_ren.add_argument("--spec", type=Path, required=True)
    p_ren.add_argument("--map", type=Path, required=True, help=".mar or .tmx map path")
    p_ren.add_argument("--width", type=int, default=None, help="required for .mar inputs")
    p_ren.add_argument("--height", type=int, default=None, help="required for .mar inputs")
    p_ren.add_argument("--fog", action="store_true", help="render with fog-of-war palette banks 5..9")
    p_ren.add_argument("--scale", type=int, default=3)
    p_ren.add_argument("--output", type=Path, required=True)
    p_ren.add_argument("--repo-root", type=Path, default=REPO_ROOT)

    p_imp = sub.add_parser("import-tmx", help="Convert Tiled-authored TSX-backed .tmx into canonical tmx-safe-v1/.mar")
    p_imp.add_argument("--tsx", type=Path, required=True)
    p_imp.add_argument("--input", type=Path, required=True)
    p_imp.add_argument("--tmx-out", type=Path, default=None)
    p_imp.add_argument("--mar-out", type=Path, default=None)

    args = parser.parse_args(argv)
    try:
        if args.command == "validate":
            _, summary = compile_custom_tileset(args.spec, repo_root=args.repo_root)
            print(json.dumps({"ok": True, **summary}, indent=2))
        elif args.command == "build":
            files, summary = compile_custom_tileset(args.spec, repo_root=args.repo_root)
            for path, payload in files.items():
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(payload)
                if path.suffix == ".tmx":
                    tmx_adapter.parse_tmx(str(path))
                elif path.suffix == ".tsx":
                    ElementTree.fromstring(path.read_text(encoding="utf-8"))
            print(json.dumps({"ok": True, **summary}, indent=2))
        elif args.command == "check":
            files, summary = compile_custom_tileset(args.spec, repo_root=args.repo_root)
            for path, expected in files.items():
                if not path.is_file():
                    raise CustomTilesetError(f"missing generated file: {path}")
                if path.suffix == ".png":
                    with Image.open(path) as im_a, Image.open(io.BytesIO(expected)) as im_e:
                        if im_a.mode != im_e.mode or im_a.size != im_e.size or im_a.tobytes() != im_e.tobytes():
                            raise CustomTilesetError(f"PNG pixel drift in {path}")
                else:
                    if path.read_bytes() != expected:
                        raise CustomTilesetError(f"generated file drift in {path}")
                if path.suffix == ".tmx":
                    tmx_adapter.parse_tmx(str(path))
                elif path.suffix == ".tsx":
                    ElementTree.fromstring(path.read_text(encoding="utf-8"))
            print(json.dumps({"ok": True, **summary}, indent=2))
        elif args.command == "import-tmx":
            if args.tmx_out is None and args.mar_out is None:
                raise CustomTilesetError("import-tmx requires at least one of --tmx-out or --mar-out")
            summary = import_authored_tmx(
                args.tsx, args.input, tmx_out=args.tmx_out, mar_out=args.mar_out
            )
            print(json.dumps({"ok": True, **summary}, indent=2))
        else:
            spec = load_tileset_spec(args.spec)
            outs = spec["outputs"]
            map_path: Path = args.map
            if map_path.suffix == ".tmx":
                w, h, raw_vals = tmx_adapter.parse_tmx(str(map_path))
                grid = []
                for y in range(h):
                    row: list[int] = []
                    for x in range(w):
                        raw_val = raw_vals[y * w + x]
                        if (raw_val & 3) != 0:
                            raise CustomTilesetError(
                                f"{map_path}: cell ({x},{y}) GID {raw_val + 1} is not aligned to a 4-subtile metatile boundary"
                            )
                        mt_id = raw_val >> 2
                        if not (0 <= mt_id < METATILE_COUNT):
                            raise CustomTilesetError(
                                f"{map_path}: cell ({x},{y}) metatile {mt_id} out of 0..{METATILE_COUNT - 1}"
                            )
                        row.append(mt_id)
                    grid.append(row)
            elif map_path.suffix == ".mar":
                if not args.width or not args.height:
                    raise CustomTilesetError("--width and --height are required for .mar inputs")
                raw = map_path.read_bytes()
                if len(raw) != 2 * args.width * args.height:
                    raise CustomTilesetError(f"{map_path}: byte length {len(raw)} != {2 * args.width * args.height}")
                grid = []
                for y in range(args.height):
                    row = []
                    for x in range(args.width):
                        word = struct.unpack_from("<H", raw, 2 * (y * args.width + x))[0]
                        if (word & 0x1F) != 0:
                            raise CustomTilesetError(
                                f"{map_path}: cell ({x},{y}) halfword 0x{word:04X} has non-zero low 5 alignment bits"
                            )
                        mt_id = word >> 5
                        if not (0 <= mt_id < METATILE_COUNT):
                            raise CustomTilesetError(
                                f"{map_path}: cell ({x},{y}) metatile {mt_id} out of 0..{METATILE_COUNT - 1}"
                            )
                        row.append(mt_id)
                    grid.append(row)
            else:
                raise CustomTilesetError(f"unsupported map format {map_path.suffix!r}")
            im = render_gba_map_png(
                args.repo_root / outs["object_type_png"],
                args.repo_root / outs["palette_pal"],
                args.repo_root / outs["tile_config_asm"],
                grid,
                fog=args.fog,
                scale=args.scale,
            )
            args.output.parent.mkdir(parents=True, exist_ok=True)
            im.save(args.output, format="PNG")
            print(f"Rendered {args.output} ({im.width}x{im.height})")
    except (CustomTilesetError, tmx_adapter.TmxError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
