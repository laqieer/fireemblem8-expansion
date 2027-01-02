#!/usr/bin/env python3
"""Deterministic GBA FE8 custom map-tile quantization and tileset-extension CLI (issue #708).

Quantizes RGBA / GPT-Image-generated 16x16 map prop artwork cleanly onto an
existing FE8 tileset's JASC-PAL 16-color daylight palette bank (0..4), packs
the four 8x8 4bpp subtiles into unused tile slots of `ObjectType*.png`
(gbagfx grayscale encoding `(15 - idx) * 17`), and patches the corresponding
`metatile` TSA entries and `.byte TERRAIN_*` lookup in `TileConfiguration*.S`.

CLI modes:
- `apply`          : quantize and insert custom metatiles into target ObjectType/TileConfiguration
- `check`          : verify committed ObjectType/TileConfiguration match the spec byte-for-byte
- `render-preview` : render zoomed daylight/fog visual preview sheets across target palettes
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
import io
import json
from pathlib import Path
import re
import sys
from typing import Any, Sequence

from PIL import Image


SCHEMA_ID = "fe8.custom-tiles.v1"
REPO_ROOT = Path(__file__).resolve().parents[2]
TERRAINS_INC = REPO_ROOT / "graphics/map/terrains.inc"

METATILE_COUNT = 1024
MAX_TSA_TILES = 1024  # GBA BG tilemap entry carries a 10-bit tile index (0..0x3FF)
TERRAIN_MAX_CAPACITY = 0x50  # 80-byte gWorkingTerrainMoveCosts slot (0x00..0x4F)
TERRAIN_SENTINEL_NAMES = frozenset({"TERRAIN_COUNT", "TERRAIN_MAX"})
PALETTE_BANK_COUNT = 10
DAYLIGHT_BANK_MAX = 4
COLORS_PER_BANK = 16


class CustomTileError(ValueError):
    """Raised when a custom-tile spec or target tileset violates GBA FE8 invariants."""


def _require_int(value: Any, field: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise CustomTileError(f"{field} must be an integer, got {value!r}")
    return value


@dataclass(frozen=True)
class CustomMetatileSpec:
    name: str
    metatile_id: int
    tile_slots: tuple[int, int, int, int]
    palette_bank: int
    terrain: str
    source_image: str
    crop: tuple[int, int, int, int] | None = None
    resample: str = "box"
    opaque_only: bool = True
    background_metatile: int | None = None


def load_terrain_symbols(terrains_inc: Path = TERRAINS_INC) -> dict[str, int]:
    """Parse usable `.equ TERRAIN_*, <value>` symbols (0x00..0x4F) from `graphics/map/terrains.inc`,
    excluding non-terrain capacity sentinels (`TERRAIN_COUNT`, `TERRAIN_MAX`)."""
    if not terrains_inc.is_file():
        raise CustomTileError(f"missing terrain include file: {terrains_inc}")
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
        raise CustomTileError(f"no TERRAIN_* symbols found in {terrains_inc}")
    return out


def load_jasc_palette(pal_path: Path) -> list[list[tuple[int, int, int]]]:
    """Parse a 160-color FE8 JASC-PAL map palette into 10 banks of 16 RGB tuples."""
    lines = [ln.strip() for ln in pal_path.read_text(encoding="utf-8").splitlines() if ln.strip()]
    if len(lines) < 3 or lines[0] != "JASC-PAL":
        raise CustomTileError(f"{pal_path}: expected JASC-PAL header")
    count = int(lines[2])
    if count != PALETTE_BANK_COUNT * COLORS_PER_BANK:
        raise CustomTileError(
            f"{pal_path}: expected {PALETTE_BANK_COUNT * COLORS_PER_BANK} colors, got {count}"
        )
    if len(lines) < 3 + count:
        raise CustomTileError(f"{pal_path}: truncated palette entries ({len(lines) - 3} < {count})")
    banks: list[list[tuple[int, int, int]]] = []
    for bank_idx in range(PALETTE_BANK_COUNT):
        bank: list[tuple[int, int, int]] = []
        for c_idx in range(COLORS_PER_BANK):
            parts = lines[3 + bank_idx * COLORS_PER_BANK + c_idx].split()
            if len(parts) != 3:
                raise CustomTileError(f"{pal_path}: malformed RGB entry at index {bank_idx * 16 + c_idx}")
            r, g, b = (int(v) for v in parts)
            if not (0 <= r <= 255 and 0 <= g <= 255 and 0 <= b <= 255):
                raise CustomTileError(f"{pal_path}: RGB out of 0..255 at index {bank_idx * 16 + c_idx}")
            bank.append((r, g, b))
        banks.append(bank)
    return banks


def _perceptual_rgb_dist2(c1: tuple[int, int, int], c2: tuple[int, int, int]) -> float:
    """Redmean-weighted perceptual RGB squared distance for crisp pixel-art quantization."""
    r1, g1, b1 = c1
    r2, g2, b2 = c2
    rmean = 0.5 * (r1 + r2)
    dr = r1 - r2
    dg = g1 - g2
    db = b1 - b2
    return (2.0 + rmean / 256.0) * dr * dr + 4.0 * dg * dg + (2.0 + (255.0 - rmean) / 256.0) * db * db


def quantize_tile_16x16(
    src_img: Image.Image,
    bank_colors: Sequence[tuple[int, int, int]],
    *,
    crop: tuple[int, int, int, int] | None = None,
    resample: str = "box",
    opaque_only: bool = True,
) -> list[list[int]]:
    """Resize and deterministically quantize a tile image to a 16x16 grid of 4bpp indices (0..15)."""
    if len(bank_colors) != COLORS_PER_BANK:
        raise CustomTileError(f"palette bank must have {COLORS_PER_BANK} colors, got {len(bank_colors)}")
    rgba = src_img.convert("RGBA")
    if crop is not None:
        x0, y0, x1, y1 = crop
        if not (0 <= x0 < x1 <= rgba.width and 0 <= y0 < y1 <= rgba.height):
            raise CustomTileError(f"crop {crop} out of bounds for {rgba.width}x{rgba.height} source")
        rgba = rgba.crop((x0, y0, x1, y1))

    resample_map = {
        "nearest": Image.Resampling.NEAREST,
        "box": Image.Resampling.BOX,
        "lanczos": Image.Resampling.LANCZOS,
        "bilinear": Image.Resampling.BILINEAR,
    }
    if resample not in resample_map:
        raise CustomTileError(f"unsupported resample mode {resample!r}; expected one of {sorted(resample_map)}")
    if rgba.size != (16, 16):
        rgba = rgba.resize((16, 16), resample_map[resample])

    # Always reserve palette index 0 for GBA transparency; every opaque pixel searches indices 1..15.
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
            best_d = _perceptual_rgb_dist2((r, g, b), bank_colors[1])
            for idx in range(2, COLORS_PER_BANK):
                d = _perceptual_rgb_dist2((r, g, b), bank_colors[idx])
                if d < best_d:
                    best_d = d
                    best_idx = idx
            row.append(best_idx)
        grid.append(row)
    return grid


def _read_object_type_grid(png_path: Path) -> tuple[list[list[int]], int]:
    """Decode a 256-wide gbagfx grayscale/indexed 4bpp PNG into a pixel index matrix (0..15)."""
    with Image.open(png_path) as im:
        if im.mode not in ("L", "P"):
            raise CustomTileError(f"{png_path}: expected grayscale L or indexed P PNG, got {im.mode}")
        w, h = im.size
        if w != 256 or h % 8 != 0:
            raise CustomTileError(f"{png_path}: expected width=256 and height%8==0, got {w}x{h}")
        raw = im.tobytes()
        mode = im.mode
    grid: list[list[int]] = []
    for y in range(h):
        row: list[int] = []
        base = y * w
        for x in range(w):
            v = raw[base + x]
            # Match tools/gbagfx ConvertBitDepth(8->4) low-nibble extraction + grayscale inversion.
            idx = (v & 0x0F) if mode == "P" else (15 - (v & 0x0F))
            row.append(idx)
        grid.append(row)
    max_tiles = (h // 8) * 32
    return grid, max_tiles


def _encode_object_type_png(grid: list[list[int]]) -> bytes:
    """Encode an index matrix (0..15) deterministically to a gbagfx-compatible L-mode PNG."""
    h = len(grid)
    w = len(grid[0]) if h else 0
    buf = bytearray(w * h)
    for y, row in enumerate(grid):
        base = y * w
        for x, idx in enumerate(row):
            if not 0 <= idx <= 15:
                raise CustomTileError(f"4bpp index {idx} out of range 0..15 at ({x},{y})")
            buf[base + x] = (15 - idx) * 17
    im = Image.frombytes("L", (w, h), bytes(buf))
    out = io.BytesIO()
    im.save(out, format="PNG", optimize=False)
    return out.getvalue()


def _write_subtile(grid: list[list[int]], tile_id: int, block8x8: list[list[int]]) -> None:
    tx = (tile_id % 32) * 8
    ty = (tile_id // 32) * 8
    for ry in range(8):
        for rx in range(8):
            grid[ty + ry][tx + rx] = block8x8[ry][rx]


def _extract_subtile(grid: list[list[int]], tile_id: int) -> list[list[int]]:
    tx = (tile_id % 32) * 8
    ty = (tile_id // 32) * 8
    return [grid[ty + ry][tx : tx + 8] for ry in range(8)]


def _parse_tile_config_asm(tc_text: str) -> tuple[list[tuple[int, int, int, int]], list[str]]:
    quads: list[tuple[int, int, int, int]] = []
    terrains: list[str] = []
    mt_re = re.compile(
        r"\bmetatile\s+(0x[0-9A-Fa-f]+|\d+)\s*,\s*(0x[0-9A-Fa-f]+|\d+)\s*,\s*(0x[0-9A-Fa-f]+|\d+)\s*,\s*(0x[0-9A-Fa-f]+|\d+)"
    )
    for raw_line in tc_text.splitlines():
        line = raw_line.split("@", 1)[0].strip()
        if not line:
            continue
        m = mt_re.search(line)
        if m:
            quads.append((int(m.group(1), 0), int(m.group(2), 0), int(m.group(3), 0), int(m.group(4), 0)))
            continue
        if line.startswith(".byte"):
            for tok in line[len(".byte") :].split(","):
                tok = tok.strip()
                if tok:
                    terrains.append(tok)
    if len(quads) != METATILE_COUNT:
        raise CustomTileError(f"TileConfiguration expected {METATILE_COUNT} metatiles, got {len(quads)}")
    if len(terrains) != METATILE_COUNT:
        raise CustomTileError(f"TileConfiguration expected {METATILE_COUNT} terrain bytes, got {len(terrains)}")
    return quads, terrains


def _patch_tile_config_asm(
    base_tc_text: str,
    metatile_patches: dict[int, tuple[int, int, int, int]],
    terrain_patches: dict[int, str],
) -> str:
    """Patch specific metatile TSA lines and terrain bytes in-place, preserving surrounding layout."""
    out_lines: list[str] = []
    mt_idx = 0
    ter_idx = 0
    for line in base_tc_text.splitlines(keepends=True):
        code, sep, comment = line.partition("@")
        stripped = code.strip()
        if stripped.startswith("metatile "):
            if mt_idx in metatile_patches:
                tl, tr, bl, br = metatile_patches[mt_idx]
                indent = code[: len(code) - len(code.lstrip())]
                nl = "\n" if line.endswith("\n") else ""
                suffix = f" {sep}{comment.rstrip(chr(10))}" if sep else ""
                out_lines.append(
                    f"{indent}metatile 0x{tl:04X}, 0x{tr:04X}, 0x{bl:04X}, 0x{br:04X}{suffix}{nl}"
                )
            else:
                out_lines.append(line)
            mt_idx += 1
        elif stripped.startswith(".byte "):
            indent = code[: len(code) - len(code.lstrip())]
            toks = [t.strip() for t in stripped[len(".byte ") :].split(",") if t.strip()]
            new_toks = []
            changed = False
            for tok in toks:
                if ter_idx in terrain_patches:
                    new_toks.append(terrain_patches[ter_idx])
                    changed = True
                else:
                    new_toks.append(tok)
                ter_idx += 1
            if changed:
                nl = "\n" if line.endswith("\n") else ""
                suffix = f" {sep}{comment.rstrip(chr(10))}" if sep else ""
                out_lines.append(f"{indent}.byte {', '.join(new_toks)}{suffix}{nl}")
            else:
                out_lines.append(line)
        else:
            out_lines.append(line)
    if mt_idx != METATILE_COUNT or ter_idx != METATILE_COUNT:
        raise CustomTileError(
            f"unexpected TileConfiguration counts after patching: metatiles={mt_idx}, terrains={ter_idx}"
        )
    return "".join(out_lines)


def load_spec(spec_path: Path, repo_root: Path = REPO_ROOT) -> dict[str, Any]:
    data = json.loads(spec_path.read_text(encoding="utf-8"))
    if data.get("$schema") != SCHEMA_ID:
        raise CustomTileError(f"{spec_path}: expected $schema {SCHEMA_ID!r}, got {data.get('$schema')!r}")
    for key in (
        "base_object_type_png",
        "base_tile_config_asm",
        "target_object_type_png",
        "target_tile_config_asm",
        "palette_pal",
        "metatiles",
    ):
        if key not in data:
            raise CustomTileError(f"{spec_path}: missing required key {key!r}")
    if not isinstance(data["metatiles"], list) or not data["metatiles"]:
        raise CustomTileError(f"{spec_path}: metatiles must be a non-empty list")
    return data


def build_custom_tileset_outputs(
    spec_path: Path,
    *,
    repo_root: Path = REPO_ROOT,
    terrains_inc: Path | None = None,
) -> tuple[bytes, str, dict[str, Any]]:
    """Quantize and insert every declared custom metatile in memory, returning (png_bytes, tc_asm, summary)."""
    spec = load_spec(spec_path, repo_root=repo_root)
    t_inc = terrains_inc if terrains_inc is not None else (repo_root / "graphics/map/terrains.inc")
    terrain_syms = load_terrain_symbols(t_inc)

    base_png = repo_root / spec["base_object_type_png"]
    base_tc = repo_root / spec["base_tile_config_asm"]
    pal_path = repo_root / spec["palette_pal"]

    grid, sheet_tiles = _read_object_type_grid(base_png)
    if sheet_tiles > MAX_TSA_TILES:
        raise CustomTileError(
            f"{base_png} contains {sheet_tiles} tiles, exceeding GBA 10-bit BG VRAM/TSA limit {MAX_TSA_TILES}"
        )
    declared_max = spec.get("max_tiles", sheet_tiles)
    if (
        isinstance(declared_max, bool)
        or not isinstance(declared_max, int)
        or declared_max <= 0
        or declared_max > sheet_tiles
    ):
        raise CustomTileError(
            f"max_tiles {declared_max} invalid for {base_png} (sheet={sheet_tiles}, GBA 10-bit TSA limit={MAX_TSA_TILES})"
        )
    max_tiles = declared_max

    base_tc_text = base_tc.read_text(encoding="utf-8")
    base_quads, base_terrains = _parse_tile_config_asm(base_tc_text)
    banks = load_jasc_palette(pal_path)

    # Compute currently used tile slots in base TileConfiguration (to prevent accidental clobbering)
    used_tiles: set[int] = set()
    for q in base_quads:
        for entry in q:
            used_tiles.add(entry & 0x3FF)

    allow_overwrite_tiles = set(
        _require_int(t, f"allow_overwrite_tiles[{i}]")
        for i, t in enumerate(spec.get("allow_overwrite_tiles", []))
    )
    allow_overwrite_metatiles = set(
        _require_int(m, f"allow_overwrite_metatiles[{i}]")
        for i, m in enumerate(spec.get("allow_overwrite_metatiles", []))
    )

    seen_mts: set[int] = set()
    seen_slots: set[int] = set()
    metatile_patches: dict[int, tuple[int, int, int, int]] = {}
    terrain_patches: dict[int, str] = {}
    entries_summary: list[dict[str, Any]] = []

    for raw_mt in spec["metatiles"]:
        name = str(raw_mt["name"])
        mt_id = _require_int(raw_mt["metatile_id"], f"{name}: metatile_id")
        if not isinstance(raw_mt["tile_slots"], list):
            raise CustomTileError(f"{name}: tile_slots must be a list of 4 integers")
        slots = tuple(_require_int(s, f"{name}: tile_slots[{i}]") for i, s in enumerate(raw_mt["tile_slots"]))
        pal_bank = _require_int(raw_mt["palette_bank"], f"{name}: palette_bank")
        terrain = str(raw_mt["terrain"])
        src_rel = str(raw_mt["source_image"])
        crop_raw = raw_mt.get("crop")
        if crop_raw is not None:
            if not isinstance(crop_raw, list) or len(crop_raw) != 4:
                raise CustomTileError(f"{name}: crop must be a list of 4 integers [x0, y0, x1, y1]")
            crop: tuple[int, int, int, int] | None = tuple(
                _require_int(v, f"{name}: crop[{i}]") for i, v in enumerate(crop_raw)
            )  # type: ignore[assignment]
        else:
            crop = None
        resample = str(raw_mt.get("resample", "box"))
        opaque_only = raw_mt.get("opaque_only", True)
        if not isinstance(opaque_only, bool):
            raise CustomTileError(f"{name}: opaque_only must be a boolean, got {opaque_only!r}")

        if not (0 <= mt_id < METATILE_COUNT):
            raise CustomTileError(f"{name}: metatile_id {mt_id} out of range 0..1023")
        if mt_id in seen_mts:
            raise CustomTileError(f"{name}: duplicate metatile_id {mt_id}")
        seen_mts.add(mt_id)

        if base_terrains[mt_id] != "TERRAIN_NONE" and mt_id not in allow_overwrite_metatiles:
            raise CustomTileError(
                f"{name}: metatile {mt_id} is already occupied in base {base_tc} ({base_terrains[mt_id]})"
            )

        if not (0 <= pal_bank <= DAYLIGHT_BANK_MAX):
            raise CustomTileError(
                f"{name}: palette_bank {pal_bank} must be in 0..{DAYLIGHT_BANK_MAX} (GBA fog banks occupy 5..9)"
            )

        if terrain not in terrain_syms or not (0 <= terrain_syms[terrain] < TERRAIN_MAX_CAPACITY):
            raise CustomTileError(f"{name}: unknown or out-of-range terrain symbol {terrain!r} not in 0x00..0x4F")

        if len(slots) != 4:
            raise CustomTileError(f"{name}: tile_slots must have exactly 4 entries (TL, TR, BL, BR)")
        for tid in slots:
            if not (0 <= tid < min(max_tiles, MAX_TSA_TILES)):
                raise CustomTileError(
                    f"{name}: tile slot {tid} out of range 0..{min(max_tiles, MAX_TSA_TILES) - 1}"
                )
            if tid in seen_slots:
                raise CustomTileError(f"{name}: duplicate tile slot {tid}")
            if tid in used_tiles and tid not in allow_overwrite_tiles:
                raise CustomTileError(f"{name}: tile slot 0x{tid:03X} is already used in {base_tc}")
            seen_slots.add(tid)

        src_path = repo_root / src_rel
        if not src_path.is_file():
            raise CustomTileError(f"{name}: missing source image {src_path}")

        with Image.open(src_path) as im:
            tile16 = quantize_tile_16x16(
                im,
                banks[pal_bank],
                crop=crop,
                resample=resample,
                opaque_only=opaque_only,
            )

        subtiles = (
            [row[0:8] for row in tile16[0:8]],    # TL
            [row[8:16] for row in tile16[0:8]],   # TR
            [row[0:8] for row in tile16[8:16]],   # BL
            [row[8:16] for row in tile16[8:16]],  # BR
        )
        tsa_quad = tuple((pal_bank << 12) | tid for tid in slots)
        for tid, sub in zip(slots, subtiles):
            _write_subtile(grid, tid, sub)

        metatile_patches[mt_id] = tsa_quad  # type: ignore[assignment]
        terrain_patches[mt_id] = terrain
        entries_summary.append({
            "name": name,
            "metatile_id": mt_id,
            "tile_slots": [f"0x{tid:03X}" for tid in slots],
            "tsa": [f"0x{v:04X}" for v in tsa_quad],
            "palette_bank": pal_bank,
            "terrain": terrain,
            "terrain_id": terrain_syms[terrain],
        })

    png_bytes = _encode_object_type_png(grid)
    tc_asm = _patch_tile_config_asm(base_tc_text, metatile_patches, terrain_patches)
    return png_bytes, tc_asm, {
        "schema": SCHEMA_ID,
        "target_object_type_png": spec["target_object_type_png"],
        "target_tile_config_asm": spec["target_tile_config_asm"],
        "metatile_count": len(entries_summary),
        "metatiles": entries_summary,
    }


def render_preview_sheet(
    spec_path: Path,
    out_png: Path,
    *,
    extra_palettes: Sequence[Path] = (),
    scale: int = 6,
    repo_root: Path = REPO_ROOT,
) -> Path:
    """Render zoomed daylight + fog comparison strips for all declared custom metatiles."""
    spec = load_spec(spec_path, repo_root=repo_root)
    target_png = repo_root / spec["target_object_type_png"]
    target_tc = repo_root / spec["target_tile_config_asm"]
    grid, _ = _read_object_type_grid(target_png)
    quads, _ = _parse_tile_config_asm(target_tc.read_text(encoding="utf-8"))

    pal_paths = [repo_root / spec["palette_pal"], *extra_palettes]
    mt_ids = [_require_int(m["metatile_id"], "metatile_id") for m in spec["metatiles"]]
    ref_mts = [
        _require_int(m, f"preview_reference_metatiles[{i}]")
        for i, m in enumerate(spec.get("preview_reference_metatiles", [417, 12, 1020]))
    ]
    all_mts = ref_mts + mt_ids

    def _render_mt(mt_id: int, banks: list[list[tuple[int, int, int]]], fog: bool) -> Image.Image:
        img = Image.new("RGB", (16, 16))
        px = img.load()
        q = quads[mt_id]
        offsets = ((0, 0), (8, 0), (0, 8), (8, 8))
        for entry, (ox, oy) in zip(q, offsets):
            tid = entry & 0x3FF
            hflip = bool(entry & 0x400)
            vflip = bool(entry & 0x800)
            pbank = ((entry >> 12) & 0xF) + (5 if fog else 0)
            pal = banks[pbank]
            sub = _extract_subtile(grid, tid)
            for ry in range(8):
                sy = (7 - ry) if vflip else ry
                for rx in range(8):
                    sx = (7 - rx) if hflip else rx
                    px[ox + rx, oy + ry] = pal[sub[sy][sx]]
        return img.resize((16 * scale, 16 * scale), Image.Resampling.NEAREST)

    tile_px = 16 * scale
    pad = 8
    rows = len(pal_paths) * 2
    cols = len(all_mts)
    sheet = Image.new("RGB", (cols * (tile_px + pad) + pad, rows * (tile_px + pad) + pad), (32, 32, 36))

    row_i = 0
    for pal_path in pal_paths:
        banks = load_jasc_palette(pal_path)
        for fog in (False, True):
            for col_i, mt_id in enumerate(all_mts):
                rendered = _render_mt(mt_id, banks, fog)
                sheet.paste(rendered, (pad + col_i * (tile_px + pad), pad + row_i * (tile_px + pad)))
            row_i += 1

    out_png.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out_png, format="PNG")
    return out_png


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    for cmd in ("apply", "check"):
        p = sub.add_parser(cmd)
        p.add_argument("--spec", type=Path, required=True, help="fe8.custom-tiles.v1 JSON spec path")
        p.add_argument("--repo-root", type=Path, default=REPO_ROOT)

    p_prev = sub.add_parser("render-preview")
    p_prev.add_argument("--spec", type=Path, required=True)
    p_prev.add_argument("--output", type=Path, required=True)
    p_prev.add_argument("--extra-palette", type=Path, action="append", default=[])
    p_prev.add_argument("--scale", type=int, default=6)
    p_prev.add_argument("--repo-root", type=Path, default=REPO_ROOT)

    args = parser.parse_args(argv)
    try:
        if args.command == "apply":
            spec = load_spec(args.spec, repo_root=args.repo_root)
            png_bytes, tc_asm, summary = build_custom_tileset_outputs(args.spec, repo_root=args.repo_root)
            target_png = args.repo_root / spec["target_object_type_png"]
            target_tc = args.repo_root / spec["target_tile_config_asm"]
            target_png.parent.mkdir(parents=True, exist_ok=True)
            target_tc.parent.mkdir(parents=True, exist_ok=True)
            target_png.write_bytes(png_bytes)
            target_tc.write_text(tc_asm, encoding="utf-8")
            print(json.dumps(summary, indent=2))
        elif args.command == "check":
            spec = load_spec(args.spec, repo_root=args.repo_root)
            png_bytes, tc_asm, summary = build_custom_tileset_outputs(args.spec, repo_root=args.repo_root)
            target_png = args.repo_root / spec["target_object_type_png"]
            target_tc = args.repo_root / spec["target_tile_config_asm"]
            if not target_png.is_file():
                raise CustomTileError(f"missing target ObjectType PNG: {target_png}")
            if not target_tc.is_file():
                raise CustomTileError(f"missing target TileConfiguration ASM: {target_tc}")
            # Compare decoded 4bpp tile indices so PNG compression/metadata differences do not mask pixel parity,
            # AND compare TileConfiguration text verbatim.
            actual_grid, _ = _read_object_type_grid(target_png)
            with Image.open(io.BytesIO(png_bytes)) as exp_im:
                exp_raw = exp_im.tobytes()
                exp_w, exp_h = exp_im.size
            exp_grid = [[15 - (exp_raw[y * exp_w + x] & 0x0F) for x in range(exp_w)] for y in range(exp_h)]
            if actual_grid != exp_grid:
                raise CustomTileError(f"{target_png} 4bpp tile indices drifted from {args.spec}")
            if target_tc.read_text(encoding="utf-8") != tc_asm:
                raise CustomTileError(f"{target_tc} drifted from {args.spec}")
            print(json.dumps({"ok": True, **summary}, indent=2))
        else:
            out = render_preview_sheet(
                args.spec,
                args.output,
                extra_palettes=args.extra_palette,
                scale=args.scale,
                repo_root=args.repo_root,
            )
            print(f"Wrote preview to {out}")
    except CustomTileError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
