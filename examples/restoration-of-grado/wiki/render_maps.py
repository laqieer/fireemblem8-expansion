"""Pixel-accurate GBA Live Game Map PNG renderer for Restoration of Grado wiki pages.

Renders each chapter's real FE8 tileset (`ObjectType*.png` + `TileAnimations*_frame_0.png`
+ `MapPalette*.pal` + `TileConfiguration*.S` + `CH*.mar`/`CH02.tmx`) and overlays
official-guidebook-style coordinate grids, color-coded numbered unit badges
(Player, NPC, Enemy/Boss, Reinforcement spawns), and indexed Area Event rectangles
(`A`, `B`, `C`, ...).
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import re
from typing import Any

try:
    import numpy as np
    from PIL import Image, ImageDraw, ImageFont
except ImportError:  # pragma: no cover - optional for --validate / --skip-maps
    np = None  # type: ignore[assignment]
    Image = ImageDraw = ImageFont = None  # type: ignore[assignment]

import data_loader

SCALE = 3


def _require_imaging_deps() -> None:
    if np is None or Image is None:
        raise RuntimeError(
            "Rendering Live Game Map PNGs requires Pillow and NumPy "
            "(install python3-pil and python3-numpy, or pass --skip-maps)."
        )
GBA_TILE = 16
TILE_PX = GBA_TILE * SCALE  # 48 px per map tile
MARGIN_LEFT = 36
MARGIN_TOP = 32
MARGIN_RIGHT = 18
MARGIN_BOTTOM = 44  # room for compact visual badge legend


@dataclass
class ChapterMapIndices:
    """Deterministic map marker indices shared between PNG overlays and Markdown tables."""
    player_badges: list[tuple[str, data_loader.UnitDef]]         # ("P1", u), ...
    npc_badges: list[tuple[str, data_loader.UnitDef]]            # ("N1", u), ...
    enemy_badges: list[tuple[str, data_loader.UnitDef, bool]]    # ("E1", u, is_boss), ...
    reinf_coord_to_badge: dict[tuple[int, int], str]             # (x, y) -> "R1", ...
    reinf_badges: list[tuple[str, int, int]]                     # ("R1", x, y), ...
    area_events: list[data_loader.AreaEvent]                     # A, B, C, ...


def assign_chapter_map_indices(
    g: data_loader.GradoGameData, ch: data_loader.ChapterData
) -> ChapterMapIndices:
    player_badges = [(f"P{i}", u) for i, u in enumerate(ch.player_start_units, 1)]
    npc_badges = [(f"N{i}", u) for i, u in enumerate(ch.npc_units, 1)]
    enemy_badges: list[tuple[str, data_loader.UnitDef, bool]] = []
    for i, u in enumerate(ch.initial_enemies_normal, 1):
        fe8_id = g.grado_to_fe8_char.get(u.char_index, u.char_index)
        crow = g.characters_raw.get(fe8_id)
        is_boss = bool(crow and "CA_BOSS" in crow.get("attributes", []))
        enemy_badges.append((f"E{i}", u, is_boss))

    reinf_coord_to_badge: dict[tuple[int, int], str] = {}
    reinf_badges: list[tuple[str, int, int]] = []
    for wave in ch.reinforcement_waves:
        for u in wave.units:
            coord = (u.x, u.y)
            if coord not in reinf_coord_to_badge:
                label = f"R{len(reinf_badges) + 1}"
                reinf_coord_to_badge[coord] = label
                reinf_badges.append((label, u.x, u.y))

    return ChapterMapIndices(
        player_badges=player_badges,
        npc_badges=npc_badges,
        enemy_badges=enemy_badges,
        reinf_coord_to_badge=reinf_coord_to_badge,
        reinf_badges=reinf_badges,
        area_events=list(ch.area_events),
    )


def _load_jasc_palette(pal_path: Path) -> np.ndarray:
    """Parse JASC-PAL file into (10, 16, 3) uint8 RGB array."""
    lines = [ln.strip() for ln in pal_path.read_text(encoding="utf-8").splitlines() if ln.strip()]
    assert lines[0] == "JASC-PAL", f"Unexpected palette header in {pal_path}"
    count = int(lines[2])
    colors = np.zeros((max(count, 160), 3), dtype=np.uint8)
    for i, ln in enumerate(lines[3 : 3 + count]):
        r, g, b = (int(v) for v in ln.split())
        colors[i] = (r, g, b)
    return colors[:160].reshape((10, 16, 3))


def _load_object_tiles(obj_png: Path, anim_png: Path | None) -> np.ndarray:
    """Load 256-wide 4bpp grayscale tileset PNG into (1024, 8, 8) uint8 color-index array.

    FE8 `gbagfx` grayscale 4bpp PNGs store palette index `idx` as `(15 - idx) * 17`.
    When an animated tileset frame 0 exists (`objAnimId > 0`), it overwrites VRAM
    starting at tile `0x100` (256), matching `BMapVSync_UpdateMapImgAnimations` in
    `src/bmio.c` (`BG_TILE_ADDR(0x140)` vs BG3 charbase `BG_VRAM + 0x8000`).
    """
    im = Image.open(obj_png).convert("L")
    gray = np.array(im, dtype=np.uint16)
    idx_img = ((255 - gray) // 17).astype(np.uint8)
    h, w = idx_img.shape
    assert w == 256, f"Expected 256-px wide tileset {obj_png}, got {w}"
    tiles = np.zeros((1024, 8, 8), dtype=np.uint8)
    rows = h // 8
    for ty in range(rows):
        for tx in range(32):
            tid = ty * 32 + tx
            if tid < 1024:
                tiles[tid] = idx_img[ty * 8 : (ty + 1) * 8, tx * 8 : (tx + 1) * 8]

    if anim_png is not None and anim_png.exists():
        aim = Image.open(anim_png).convert("L")
        agray = np.array(aim, dtype=np.uint16)
        aidx = ((255 - agray) // 17).astype(np.uint8)
        ah, aw = aidx.shape
        arows, acols = ah // 8, aw // 8
        tid = 0x100
        for ty in range(arows):
            for tx in range(acols):
                if tid < 1024:
                    tiles[tid] = aidx[ty * 8 : (ty + 1) * 8, tx * 8 : (tx + 1) * 8]
                tid += 1
    return tiles


def _load_metatiles(tc_path: Path) -> list[tuple[int, int, int, int]]:
    """Parse 1024 `metatile TL, TR, BL, BR` entries from `graphics/map/TileConfiguration*.S`."""
    text = tc_path.read_text(encoding="utf-8")
    out: list[tuple[int, int, int, int]] = []
    for m in re.finditer(
        r"\bmetatile\s+(0x[0-9A-Fa-f]+|\d+)\s*,\s*(0x[0-9A-Fa-f]+|\d+)\s*,\s*(0x[0-9A-Fa-f]+|\d+)\s*,\s*(0x[0-9A-Fa-f]+|\d+)",
        text,
    ):
        out.append((int(m.group(1), 0), int(m.group(2), 0), int(m.group(3), 0), int(m.group(4), 0)))
    assert len(out) == 1024, f"{tc_path}: expected 1024 metatiles, got {len(out)}"
    return out


def _render_raw_gba_map(
    tiles: np.ndarray,
    palettes: np.ndarray,
    metatiles: list[tuple[int, int, int, int]],
    grid: list[list[int]],
) -> Image.Image:
    h = len(grid)
    w = len(grid[0])
    rgb = np.zeros((h * 16, w * 16, 3), dtype=np.uint8)
    for my in range(h):
        for mx in range(w):
            mt_id = grid[my][mx]
            corners = metatiles[mt_id] if 0 <= mt_id < len(metatiles) else (0, 0, 0, 0)
            for ci, entry in enumerate(corners):
                tile_id = entry & 0x03FF
                hflip = (entry >> 10) & 1
                vflip = (entry >> 11) & 1
                pal_idx = (entry >> 12) & 0xF
                if pal_idx >= 10:
                    pal_idx = 0
                sub = tiles[tile_id]
                if hflip:
                    sub = sub[:, ::-1]
                if vflip:
                    sub = sub[::-1, :]
                sub_rgb = palettes[pal_idx][sub]
                ox = mx * 16 + (8 if (ci & 1) else 0)
                oy = my * 16 + (8 if (ci & 2) else 0)
                rgb[oy : oy + 8, ox : ox + 8] = sub_rgb
    return Image.fromarray(rgb, mode="RGB")


def _load_font(size: int, bold: bool = True) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = (
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    )
    for path in candidates:
        if Path(path).exists():
            return ImageFont.truetype(path, size=size)
    return ImageFont.load_default()


def _draw_centered_text(
    draw: ImageDraw.ImageDraw, cx: float, cy: float, text: str, font: Any, fill: tuple[int, ...]
) -> None:
    bbox = draw.textbbox((0, 0), text, font=font)
    tw = bbox[2] - bbox[0]
    th = bbox[3] - bbox[1]
    draw.text((cx - tw / 2 - bbox[0], cy - th / 2 - bbox[1]), text, font=font, fill=fill)


class ChapterMapRenderer:
    """Caches parsed GBA tilesets/palettes/tileconfigs across all 22 chapters."""

    def __init__(self, g: data_loader.GradoGameData) -> None:
        _require_imaging_deps()
        self.g = g
        self.map_dir = g.repo_root / "graphics/map"
        self._tile_cache: dict[tuple[str, str | None], np.ndarray] = {}
        self._pal_cache: dict[str, np.ndarray] = {}
        self._tc_cache: dict[str, list[tuple[int, int, int, int]]] = {}
        self.font_axis = _load_font(14, bold=True)
        self.font_badge = _load_font(13, bold=True)
        self.font_badge_sm = _load_font(11, bold=True)
        self.font_area = _load_font(14, bold=True)
        self.font_legend = _load_font(12, bold=True)

    def _get_tiles(self, obj_sym: str, anim_sym: str | None) -> np.ndarray:
        key = (obj_sym, anim_sym)
        if key not in self._tile_cache:
            grado_png = self.map_dir / "grado" / f"{obj_sym}.png"
            obj_png = grado_png if grado_png.is_file() else (self.map_dir / f"{obj_sym}.png")
            anim_png = (self.map_dir / f"{anim_sym}_frame_0.png") if anim_sym else None
            self._tile_cache[key] = _load_object_tiles(obj_png, anim_png)
        return self._tile_cache[key]

    def _get_palette(self, pal_sym: str) -> np.ndarray:
        if pal_sym not in self._pal_cache:
            self._pal_cache[pal_sym] = _load_jasc_palette(self.map_dir / f"{pal_sym}.pal")
        return self._pal_cache[pal_sym]

    def _get_metatiles(self, tc_sym: str) -> list[tuple[int, int, int, int]]:
        if tc_sym not in self._tc_cache:
            grado_tc = self.map_dir / "grado" / f"{tc_sym}.S"
            tc_path = grado_tc if grado_tc.is_file() else (self.map_dir / f"{tc_sym}.S")
            self._tc_cache[tc_sym] = _load_metatiles(tc_path)
        return self._tc_cache[tc_sym]

    def render_chapter_image(self, ch: data_loader.ChapterData) -> Image.Image:
        assets = self.g.chapter_asset_table
        obj_sym = assets[ch.obj1_id]
        pal_sym = assets[ch.palette_id]
        tc_sym = assets[ch.tile_config_id]
        anim_sym = assets[ch.obj_anim_id] if ch.obj_anim_id > 0 else None

        raw_map = _render_raw_gba_map(
            self._get_tiles(obj_sym, anim_sym),
            self._get_palette(pal_sym),
            self._get_metatiles(tc_sym),
            ch.metatile_grid,
        )
        map_w = ch.width * TILE_PX
        map_h = ch.height * TILE_PX
        scaled_map = raw_map.resize((map_w, map_h), resample=Image.Resampling.NEAREST).convert("RGBA")

        # Semi-transparent gridlines + crisp white 5-tile major gridlines (guidebook style)
        grid_overlay = Image.new("RGBA", (map_w, map_h), (0, 0, 0, 0))
        gdraw = ImageDraw.Draw(grid_overlay)
        for gx in range(1, ch.width):
            px = gx * TILE_PX
            if gx % 5 == 0:
                gdraw.line([(px, 0), (px, map_h)], fill=(255, 255, 255, 195), width=2)
            else:
                gdraw.line([(px, 0), (px, map_h)], fill=(255, 255, 255, 58), width=1)
        for gy in range(1, ch.height):
            py = gy * TILE_PX
            if gy % 5 == 0:
                gdraw.line([(0, py), (map_w, py)], fill=(255, 255, 255, 195), width=2)
            else:
                gdraw.line([(0, py), (map_w, py)], fill=(255, 255, 255, 58), width=1)

        indices = assign_chapter_map_indices(self.g, ch)

        # Area Event indexed rectangles (copilot-image-a7d34c.png style)
        area_overlay = Image.new("RGBA", (map_w, map_h), (0, 0, 0, 0))
        adraw = ImageDraw.Draw(area_overlay)
        for ae in indices.area_events:
            rx1 = ae.x1 * TILE_PX + 2
            ry1 = ae.y1 * TILE_PX + 2
            rx2 = (ae.x2 + 1) * TILE_PX - 3
            ry2 = (ae.y2 + 1) * TILE_PX - 3
            adraw.rectangle([rx1, ry1, rx2, ry2], fill=(225, 29, 72, 42))
            adraw.rectangle([rx1 - 1, ry1 - 1, rx2 + 1, ry2 + 1], outline=(255, 255, 255, 210), width=1)
            adraw.rectangle([rx1, ry1, rx2, ry2], outline=(220, 20, 60, 255), width=3)

        scaled_map = Image.alpha_composite(scaled_map, grid_overlay)
        scaled_map = Image.alpha_composite(scaled_map, area_overlay)

        # Compose full guidebook canvas with cream margins, teal frame, and coordinate axes
        canvas_w = MARGIN_LEFT + map_w + MARGIN_RIGHT
        canvas_h = MARGIN_TOP + map_h + MARGIN_BOTTOM
        canvas = Image.new("RGBA", (canvas_w, canvas_h), (250, 248, 242, 255))
        canvas.alpha_composite(scaled_map, (MARGIN_LEFT, MARGIN_TOP))
        draw = ImageDraw.Draw(canvas)

        # Double teal outer border & crisp inner map border
        draw.rectangle([3, 3, canvas_w - 4, canvas_h - 4], outline=(77, 150, 169, 255), width=2)
        draw.rectangle([7, 7, canvas_w - 8, canvas_h - 8], outline=(77, 150, 169, 175), width=1)
        draw.rectangle(
            [MARGIN_LEFT - 1, MARGIN_TOP - 1, MARGIN_LEFT + map_w, MARGIN_TOP + map_h],
            outline=(55, 65, 81, 255),
            width=1,
        )

        # Axis coordinate numbers (0, 5, 10, 15, ... plus end index)
        axis_color = (194, 82, 18, 255)
        for gx in range(ch.width):
            if gx % 5 == 0 or gx == ch.width - 1:
                cx = MARGIN_LEFT + gx * TILE_PX + TILE_PX / 2
                _draw_centered_text(draw, cx, MARGIN_TOP - 12, str(gx), self.font_axis, axis_color)
        for gy in range(ch.height):
            if gy % 5 == 0 or gy == ch.height - 1:
                cy = MARGIN_TOP + gy * TILE_PX + TILE_PX / 2
                _draw_centered_text(draw, MARGIN_LEFT - 15, cy, str(gy), self.font_axis, axis_color)

        # Draw Area Event label tags ("A" or "A 3x2") on top-left corner of each rectangle
        for ae in indices.area_events:
            aw = ae.x2 - ae.x1 + 1
            ah = ae.y2 - ae.y1 + 1
            tag = ae.index if (aw == 1 and ah == 1) else f"{ae.index} {aw}×{ah}"
            tb = draw.textbbox((0, 0), tag, font=self.font_area)
            tw, th = tb[2] - tb[0], tb[3] - tb[1]
            lx = MARGIN_LEFT + ae.x1 * TILE_PX + 4
            ly = MARGIN_TOP + ae.y1 * TILE_PX + 4
            pad_x, pad_y = 5, 2
            # Keep pill inside map bounds
            if lx + tw + pad_x * 2 > MARGIN_LEFT + map_w - 2:
                lx = MARGIN_LEFT + map_w - tw - pad_x * 2 - 2
            draw.rounded_rectangle(
                [lx, ly, lx + tw + pad_x * 2, ly + th + pad_y * 2],
                radius=4,
                fill=(255, 255, 255, 240),
                outline=(220, 20, 60, 255),
                width=2,
            )
            _draw_centered_text(
                draw,
                lx + (tw + pad_x * 2) / 2,
                ly + (th + pad_y * 2) / 2,
                tag,
                self.font_area,
                (30, 58, 138, 255),
            )

        # Group all unit badges per tile so colliding markers offset cleanly without overlap
        # Badge tuple: (kind, text)
        tile_badges: dict[tuple[int, int], list[tuple[str, str]]] = {}
        for badge, u in indices.player_badges:
            tile_badges.setdefault((u.x, u.y), []).append(("player", badge[1:]))
        for badge, u in indices.npc_badges:
            tile_badges.setdefault((u.x, u.y), []).append(("npc", badge[1:]))
        for badge, u, is_boss in indices.enemy_badges:
            tile_badges.setdefault((u.x, u.y), []).append(("boss" if is_boss else "enemy", badge[1:]))
        for badge, rx, ry in indices.reinf_badges:
            tile_badges.setdefault((rx, ry), []).append(("reinf", badge))

        # Tile offsets when multiple badges share a tile
        slot_offsets = {
            1: [(0.50, 0.50)],
            2: [(0.30, 0.32), (0.70, 0.68)],
            3: [(0.30, 0.28), (0.70, 0.28), (0.50, 0.72)],
            4: [(0.28, 0.28), (0.72, 0.28), (0.28, 0.72), (0.72, 0.72)],
        }
        badge_styles = {
            "player": ((255, 255, 255, 245), (29, 78, 216, 255), (29, 78, 216, 255), None),
            "npc":    ((255, 255, 255, 245), (21, 128, 61, 255), (21, 128, 61, 255), None),
            "enemy":  ((255, 255, 255, 245), (220, 38, 38, 255), (185, 28, 28, 255), None),
            "boss":   ((185, 28, 28, 250),   (250, 204, 21, 255), (255, 255, 255, 255), (127, 29, 29, 255)),
            "reinf":  ((255, 251, 235, 245), (217, 119, 6, 255), (146, 64, 14, 255), None),
        }

        # Single-tile area events: nudge a single centered unit badge down-right so it doesn't kiss the corner tag
        single_tile_areas = {(ae.x1, ae.y1) for ae in indices.area_events if ae.x1 == ae.x2 and ae.y1 == ae.y2}

        for (tx, ty), blist in tile_badges.items():
            if not (0 <= tx < ch.width and 0 <= ty < ch.height):
                continue
            cnt = min(len(blist), 4)
            offsets = [(0.60, 0.64)] if (cnt == 1 and (tx, ty) in single_tile_areas) else slot_offsets[cnt]
            radius = 11 if (cnt == 1 and (tx, ty) in single_tile_areas) else (12 if cnt == 1 else 10)
            for idx_b, (kind, label) in enumerate(blist[:4]):
                ox, oy = offsets[idx_b]
                cx = MARGIN_LEFT + (tx + ox) * TILE_PX
                cy = MARGIN_TOP + (ty + oy) * TILE_PX
                fill, outline, text_col, outer_ring = badge_styles[kind]
                if outer_ring is not None:
                    draw.ellipse(
                        [cx - radius - 2, cy - radius - 2, cx + radius + 2, cy + radius + 2],
                        fill=outer_ring,
                    )
                draw.ellipse(
                    [cx - radius, cy - radius, cx + radius, cy + radius],
                    fill=fill,
                    outline=outline,
                    width=2,
                )
                use_font = self.font_badge if (cnt == 1 and len(label) <= 2) else self.font_badge_sm
                _draw_centered_text(draw, cx, cy, label, use_font, text_col)

        # Compact language-neutral bottom legend strip
        leg_y = MARGIN_TOP + map_h + 22
        legend_items = [
            ("player", "1", "P#"),
            ("npc",    "1", "N#"),
            ("enemy",  "1", "E#"),
            ("boss",   "1", "Boss"),
            ("reinf",  "R1", "R#"),
        ]
        cur_x = MARGIN_LEFT + 10
        r_sm = 9
        for kind, sample_txt, caption in legend_items:
            fill, outline, text_col, outer_ring = badge_styles[kind]
            if outer_ring is not None:
                draw.ellipse([cur_x - r_sm - 1, leg_y - r_sm - 1, cur_x + r_sm + 1, leg_y + r_sm + 1], fill=outer_ring)
            draw.ellipse([cur_x - r_sm, leg_y - r_sm, cur_x + r_sm, leg_y + r_sm], fill=fill, outline=outline, width=2)
            _draw_centered_text(draw, cur_x, leg_y, sample_txt, self.font_badge_sm, text_col)
            draw.text((cur_x + r_sm + 5, leg_y - 7), caption, font=self.font_legend, fill=(31, 41, 55, 255))
            cb = draw.textbbox((0, 0), caption, font=self.font_legend)
            cur_x += r_sm * 2 + (cb[2] - cb[0]) + 22

        # Area rectangle legend swatch
        draw.rectangle([cur_x - 9, leg_y - 8, cur_x + 9, leg_y + 8], fill=(225, 29, 72, 42), outline=(220, 20, 60, 255), width=2)
        _draw_centered_text(draw, cur_x, leg_y, "A", self.font_badge_sm, (30, 58, 138, 255))
        draw.text((cur_x + 14, leg_y - 7), "Area", font=self.font_legend, fill=(31, 41, 55, 255))

        return canvas.convert("RGB")

    def render_all_chapters(self, out_dir: Path) -> dict[str, Path]:
        out_dir.mkdir(parents=True, exist_ok=True)
        written: dict[str, Path] = {}
        for ch in self.g.chapters:
            img = self.render_chapter_image(ch)
            out_path = out_dir / f"{ch.key}.png"
            img.save(out_path, format="PNG", optimize=True)
            written[ch.key] = out_path
        return written
