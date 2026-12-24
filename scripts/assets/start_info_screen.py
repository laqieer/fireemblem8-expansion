#!/usr/bin/env python3
"""Deterministic GBA start-game info screen generator (BG1 + BG0 + 4bpp + TSA + PAL).

Generates committed decompressed graphics assets for ProcScr_GameEarlyStartUI
(src/opanim-healthsafetyscreen.c):
  - default modern framework: graphics/op_anim/expansion/StartInfoScreen*
  - Restoration of Grado:     graphics/op_anim/grado/StartInfoScreen*

Both screens strictly satisfy the GBA PPU / PrepareHealthAndSafetyScreen contract:
  * 240x160 (30x20 tiles) BG1 (main info) and BG0 (pulsing bottom prompt)
  * Shared 4bpp tileset strictly below 768 tiles (VRAM 0x0000..0x5FFF before BG0 map @ 0x6000)
  * Tile 0 reserved as all-transparent (index 0) for BG0 transparent areas
  * BG1 uses strictly opaque palette indices (1..15) so backdrop never bleeds through
  * BG0 draws only the bottom "Press any button to continue." prompt over BG1's pure-white
    bottom band so GameIntroHealthSafetyWaitButton's Blend Mode 2 (brightness increase)
    pulses the prompt smoothly into white without touching BG1.
  * 16-color JASC .pal with RGB555-aligned channel values.
  * Bottom-to-top 30x20 FEGBA .tsa.bin files (2-byte header: width-1, height-1).
"""

from __future__ import annotations

import argparse
import struct
import sys
from dataclasses import dataclass
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[2]

SCREEN_W = 240
SCREEN_H = 160
TILE_W = 8
TILE_H = 8
GRID_COLS = SCREEN_W // TILE_W  # 30
GRID_ROWS = SCREEN_H // TILE_H  # 20
MAX_VRAM_TILES = 0x6000 // 32   # 768 tiles before BG0 screenbase at VRAM + 0x6000

# ---------------------------------------------------------------------------
# Crisp deterministic GBA bitmap fonts (no external OS font dependency)
# ---------------------------------------------------------------------------

# Body font: 7px cap/ascender height (rows 0..6) + 2px descender (rows 7..8).
# Every glyph is a list of 9 strings of '.' / '#' with equal width.
BODY_FONT: dict[str, list[str]] = {
    " ": ["...", "...", "...", "...", "...", "...", "...", "...", "..."],
    "!": ["#", "#", "#", "#", "#", ".", "#", ".", "."],
    "&": [
        ".##...",
        "#..#..",
        ".##...",
        "#.#.#.",
        "#..#..",
        "#..##.",
        ".##..#",
        "......",
        "......",
    ],
    "(": [".#", "#.", "#.", "#.", "#.", "#.", ".#", "..", ".."],
    ")": ["#.", ".#", ".#", ".#", ".#", ".#", "#.", "..", ".."],
    "-": ["....", "....", "....", "####", "....", "....", "....", "....", "...."],
    ".": [".", ".", ".", ".", ".", ".", "#", ".", "."],
    "/": ["...#", "...#", "..#.", "..#.", ".#..", ".#..", "#...", "....", "...."],
    ":": [".", ".", "#", ".", ".", "#", ".", ".", "."],
    ",": ["..", "..", "..", "..", "..", ".#", ".#", "#.", ".."],
    "0": [
        ".###.",
        "#..##",
        "#.#.#",
        "#.#.#",
        "##..#",
        "#...#",
        ".###.",
        ".....",
        ".....",
    ],
    "1": [".#.", "##.", ".#.", ".#.", ".#.", ".#.", "###", "...", "..."],
    "2": [
        ".###.",
        "#...#",
        "....#",
        "..##.",
        ".#...",
        "#....",
        "#####",
        ".....",
        ".....",
    ],
    "3": [
        ".###.",
        "#...#",
        "....#",
        "..##.",
        "....#",
        "#...#",
        ".###.",
        ".....",
        ".....",
    ],
    "4": [
        "...#.",
        "..##.",
        ".#.#.",
        "#..#.",
        "#####",
        "...#.",
        "...#.",
        ".....",
        ".....",
    ],
    "5": [
        "#####",
        "#....",
        "####.",
        "....#",
        "....#",
        "#...#",
        ".###.",
        ".....",
        ".....",
    ],
    "6": [
        ".###.",
        "#....",
        "####.",
        "#...#",
        "#...#",
        "#...#",
        ".###.",
        ".....",
        ".....",
    ],
    "7": [
        "#####",
        "....#",
        "...#.",
        "..#..",
        "..#..",
        "..#..",
        "..#..",
        ".....",
        ".....",
    ],
    "8": [
        ".###.",
        "#...#",
        "#...#",
        ".###.",
        "#...#",
        "#...#",
        ".###.",
        ".....",
        ".....",
    ],
    "9": [
        ".###.",
        "#...#",
        "#...#",
        ".####",
        "....#",
        "....#",
        ".###.",
        ".....",
        ".....",
    ],
    "A": [
        ".###.",
        "#...#",
        "#...#",
        "#####",
        "#...#",
        "#...#",
        "#...#",
        ".....",
        ".....",
    ],
    "B": [
        "####.",
        "#...#",
        "#...#",
        "####.",
        "#...#",
        "#...#",
        "####.",
        ".....",
        ".....",
    ],
    "C": [
        ".###.",
        "#...#",
        "#....",
        "#....",
        "#....",
        "#...#",
        ".###.",
        ".....",
        ".....",
    ],
    "D": [
        "####.",
        "#...#",
        "#...#",
        "#...#",
        "#...#",
        "#...#",
        "####.",
        ".....",
        ".....",
    ],
    "E": [
        "#####",
        "#....",
        "#....",
        "####.",
        "#....",
        "#....",
        "#####",
        ".....",
        ".....",
    ],
    "F": [
        "#####",
        "#....",
        "#....",
        "####.",
        "#....",
        "#....",
        "#....",
        ".....",
        ".....",
    ],
    "G": [
        ".###.",
        "#...#",
        "#....",
        "#.###",
        "#...#",
        "#...#",
        ".####",
        ".....",
        ".....",
    ],
    "H": [
        "#...#",
        "#...#",
        "#...#",
        "#####",
        "#...#",
        "#...#",
        "#...#",
        ".....",
        ".....",
    ],
    "I": ["###", ".#.", ".#.", ".#.", ".#.", ".#.", "###", "...", "..."],
    "J": [
        "..###",
        "...#.",
        "...#.",
        "...#.",
        "#..#.",
        "#..#.",
        ".##..",
        ".....",
        ".....",
    ],
    "K": [
        "#...#",
        "#..#.",
        "#.#..",
        "##...",
        "#.#..",
        "#..#.",
        "#...#",
        ".....",
        ".....",
    ],
    "L": [
        "#....",
        "#....",
        "#....",
        "#....",
        "#....",
        "#....",
        "#####",
        ".....",
        ".....",
    ],
    "M": [
        "#...#",
        "##.##",
        "#.#.#",
        "#.#.#",
        "#...#",
        "#...#",
        "#...#",
        ".....",
        ".....",
    ],
    "N": [
        "#...#",
        "##..#",
        "#.#.#",
        "#..##",
        "#...#",
        "#...#",
        "#...#",
        ".....",
        ".....",
    ],
    "O": [
        ".###.",
        "#...#",
        "#...#",
        "#...#",
        "#...#",
        "#...#",
        ".###.",
        ".....",
        ".....",
    ],
    "P": [
        "####.",
        "#...#",
        "#...#",
        "####.",
        "#....",
        "#....",
        "#....",
        ".....",
        ".....",
    ],
    "Q": [
        ".###.",
        "#...#",
        "#...#",
        "#...#",
        "#.#.#",
        "#..#.",
        ".##.#",
        ".....",
        ".....",
    ],
    "R": [
        "####.",
        "#...#",
        "#...#",
        "####.",
        "#.#..",
        "#..#.",
        "#...#",
        ".....",
        ".....",
    ],
    "S": [
        ".###.",
        "#...#",
        "#....",
        ".###.",
        "....#",
        "#...#",
        ".###.",
        ".....",
        ".....",
    ],
    "T": [
        "#####",
        "..#..",
        "..#..",
        "..#..",
        "..#..",
        "..#..",
        "..#..",
        ".....",
        ".....",
    ],
    "U": [
        "#...#",
        "#...#",
        "#...#",
        "#...#",
        "#...#",
        "#...#",
        ".###.",
        ".....",
        ".....",
    ],
    "V": [
        "#...#",
        "#...#",
        "#...#",
        "#...#",
        ".#.#.",
        ".#.#.",
        "..#..",
        ".....",
        ".....",
    ],
    "W": [
        "#...#",
        "#...#",
        "#...#",
        "#.#.#",
        "#.#.#",
        "##.##",
        "#...#",
        ".....",
        ".....",
    ],
    "X": [
        "#...#",
        "#...#",
        ".#.#.",
        "..#..",
        ".#.#.",
        "#...#",
        "#...#",
        ".....",
        ".....",
    ],
    "Y": [
        "#...#",
        "#...#",
        ".#.#.",
        "..#..",
        "..#..",
        "..#..",
        "..#..",
        ".....",
        ".....",
    ],
    "Z": [
        "#####",
        "....#",
        "...#.",
        "..#..",
        ".#...",
        "#....",
        "#####",
        ".....",
        ".....",
    ],
    "a": [
        "....",
        "....",
        ".##.",
        "...#",
        ".###",
        "#..#",
        ".###",
        "....",
        "....",
    ],
    "b": [
        "#...",
        "#...",
        "###.",
        "#..#",
        "#..#",
        "#..#",
        "###.",
        "....",
        "....",
    ],
    "c": [
        "....",
        "....",
        ".###",
        "#...",
        "#...",
        "#...",
        ".###",
        "....",
        "....",
    ],
    "d": [
        "...#",
        "...#",
        ".###",
        "#..#",
        "#..#",
        "#..#",
        ".###",
        "....",
        "....",
    ],
    "e": [
        "....",
        "....",
        ".##.",
        "#..#",
        "####",
        "#...",
        ".###",
        "....",
        "....",
    ],
    "f": [
        "..##",
        ".#..",
        "###.",
        ".#..",
        ".#..",
        ".#..",
        ".#..",
        "....",
        "....",
    ],
    "g": [
        "....",
        "....",
        ".###",
        "#..#",
        "#..#",
        ".###",
        "...#",
        ".##.",
        "....",
    ],
    "h": [
        "#...",
        "#...",
        "###.",
        "#..#",
        "#..#",
        "#..#",
        "#..#",
        "....",
        "....",
    ],
    "i": ["#", ".", "#", "#", "#", "#", "#", ".", "."],
    "j": [
        ".#",
        "..",
        ".#",
        ".#",
        ".#",
        ".#",
        ".#",
        "#.",
        "..",
    ],
    "k": [
        "#...",
        "#...",
        "#..#",
        "#.#.",
        "##..",
        "#.#.",
        "#..#",
        "....",
        "....",
    ],
    "l": ["#", "#", "#", "#", "#", "#", "#", ".", "."],
    "m": [
        ".....",
        ".....",
        "##.#.",
        "#.#.#",
        "#.#.#",
        "#.#.#",
        "#.#.#",
        ".....",
        ".....",
    ],
    "n": [
        "....",
        "....",
        "###.",
        "#..#",
        "#..#",
        "#..#",
        "#..#",
        "....",
        "....",
    ],
    "o": [
        "....",
        "....",
        ".##.",
        "#..#",
        "#..#",
        "#..#",
        ".##.",
        "....",
        "....",
    ],
    "p": [
        "....",
        "....",
        "###.",
        "#..#",
        "#..#",
        "###.",
        "#...",
        "#...",
        "....",
    ],
    "q": [
        "....",
        "....",
        ".###",
        "#..#",
        "#..#",
        ".###",
        "...#",
        "...#",
        "....",
    ],
    "r": [
        "....",
        "....",
        "#.##",
        "##..",
        "#...",
        "#...",
        "#...",
        "....",
        "....",
    ],
    "s": [
        "....",
        "....",
        ".###",
        "#...",
        ".##.",
        "...#",
        "###.",
        "....",
        "....",
    ],
    "t": [
        ".#.",
        ".#.",
        "###",
        ".#.",
        ".#.",
        ".#.",
        "..#",
        "...",
        "...",
    ],
    "u": [
        "....",
        "....",
        "#..#",
        "#..#",
        "#..#",
        "#..#",
        ".###",
        "....",
        "....",
    ],
    "v": [
        ".....",
        ".....",
        "#...#",
        "#...#",
        ".#.#.",
        ".#.#.",
        "..#..",
        ".....",
        ".....",
    ],
    "w": [
        ".....",
        ".....",
        "#...#",
        "#...#",
        "#.#.#",
        "#.#.#",
        ".#.#.",
        ".....",
        ".....",
    ],
    "x": [
        "....",
        "....",
        "#..#",
        ".##.",
        ".##.",
        "#..#",
        "#..#",
        "....",
        "....",
    ],
    "y": [
        "....",
        "....",
        "#..#",
        "#..#",
        "#..#",
        ".###",
        "...#",
        ".##.",
        "....",
    ],
    "z": [
        "....",
        "....",
        "####",
        "..#.",
        ".#..",
        "#...",
        "####",
        "....",
        "....",
    ],
}

# Bold heading font: 9px tall, sturdy 2px vertical stems for crisp GBA titles.
TITLE_FONT: dict[str, list[str]] = {
    " ": ["...."] * 9,
    "-": [".....", ".....", ".....", ".....", "#####", ".....", ".....", ".....", "....."],
    "A": [
        "..###..",
        ".##.##.",
        "##...##",
        "##...##",
        "#######",
        "#######",
        "##...##",
        "##...##",
        "##...##",
    ],
    "C": [
        ".#####.",
        "##...##",
        "##.....",
        "##.....",
        "##.....",
        "##.....",
        "##.....",
        "##...##",
        ".#####.",
    ],
    "D": [
        "#####..",
        "##..##.",
        "##...##",
        "##...##",
        "##...##",
        "##...##",
        "##...##",
        "##..##.",
        "#####..",
    ],
    "E": [
        "######",
        "######",
        "##....",
        "##....",
        "#####.",
        "##....",
        "##....",
        "######",
        "######",
    ],
    "F": [
        "######",
        "######",
        "##....",
        "##....",
        "#####.",
        "##....",
        "##....",
        "##....",
        "##....",
    ],
    "G": [
        ".#####.",
        "##...##",
        "##.....",
        "##.....",
        "##..###",
        "##...##",
        "##...##",
        "##...##",
        ".#####.",
    ],
    "I": [
        "####",
        ".##.",
        ".##.",
        ".##.",
        ".##.",
        ".##.",
        ".##.",
        ".##.",
        "####",
    ],
    "J": [
        "..####",
        "...##.",
        "...##.",
        "...##.",
        "...##.",
        "...##.",
        "##.##.",
        "##.##.",
        ".###..",
    ],
    "N": [
        "##...##",
        "###..##",
        "####.##",
        "##.####",
        "##..###",
        "##...##",
        "##...##",
        "##...##",
        "##...##",
    ],
    "O": [
        ".#####.",
        "##...##",
        "##...##",
        "##...##",
        "##...##",
        "##...##",
        "##...##",
        "##...##",
        ".#####.",
    ],
    "P": [
        "#####..",
        "##..##.",
        "##...##",
        "##..##.",
        "#####..",
        "##.....",
        "##.....",
        "##.....",
        "##.....",
    ],
    "R": [
        "#####..",
        "##..##.",
        "##...##",
        "##..##.",
        "#####..",
        "##.##..",
        "##..##.",
        "##...##",
        "##...##",
    ],
    "S": [
        ".#####.",
        "##...##",
        "##.....",
        ".####..",
        "...###.",
        ".....##",
        ".....##",
        "##...##",
        ".#####.",
    ],
    "T": [
        "######",
        "######",
        "..##..",
        "..##..",
        "..##..",
        "..##..",
        "..##..",
        "..##..",
        "..##..",
    ],
}


def _quantize_rgb555(rgb: tuple[int, int, int]) -> tuple[int, int, int]:
    """Snap RGB888 to exact GBA RGB555-representable values (multiples of 8)."""
    return tuple((c & 0xF8) for c in rgb)


def _measure_text(text: str, font: dict[str, list[str]], tracking: int = 1, bold: bool = False) -> int:
    if not text:
        return 0
    extra = 1 if bold else 0
    widths = [len(font[ch][0]) + extra for ch in text]
    return sum(widths) + tracking * (len(text) - 1)


def _draw_text(
    canvas: list[list[int]],
    x: int,
    y: int,
    text: str,
    color: int,
    font: dict[str, list[str]] = BODY_FONT,
    tracking: int = 1,
    bold: bool = False,
) -> int:
    cx = x
    for ch in text:
        glyph = font[ch]
        gw = len(glyph[0])
        for ry, row in enumerate(glyph):
            py = y + ry
            if not (0 <= py < SCREEN_H):
                continue
            for rx, bit in enumerate(row):
                if bit == "#":
                    if 0 <= cx + rx < SCREEN_W:
                        canvas[py][cx + rx] = color
                    if bold and 0 <= cx + rx + 1 < SCREEN_W:
                        canvas[py][cx + rx + 1] = color
        cx += gw + (1 if bold else 0) + tracking
    return cx - tracking


def _draw_centered_text(
    canvas: list[list[int]],
    y: int,
    text: str,
    color: int,
    font: dict[str, list[str]] = BODY_FONT,
    tracking: int = 1,
    bold: bool = False,
) -> tuple[int, int]:
    w = _measure_text(text, font, tracking=tracking, bold=bold)
    x = (SCREEN_W - w) // 2
    _draw_text(canvas, x, y, text, color, font=font, tracking=tracking, bold=bold)
    return x, w


def _fill_rect(canvas: list[list[int]], x0: int, y0: int, x1: int, y1: int, color: int) -> None:
    for y in range(max(0, y0), min(SCREEN_H, y1)):
        row = canvas[y]
        for x in range(max(0, x0), min(SCREEN_W, x1)):
            row[x] = color


def _draw_frame_box(
    canvas: list[list[int]],
    x0: int,
    y0: int,
    x1: int,
    y1: int,
    fill: int,
    border: int,
    corner_bg: int,
) -> None:
    _fill_rect(canvas, x0, y0, x1, y1, fill)
    for x in range(x0, x1):
        canvas[y0][x] = border
        canvas[y1 - 1][x] = border
    for y in range(y0, y1):
        canvas[y][x0] = border
        canvas[y][x1 - 1] = border
    # Subtle 1px rounded corners for clean GBA UI polish
    for cx, cy in ((x0, y0), (x1 - 1, y0), (x0, y1 - 1), (x1 - 1, y1 - 1)):
        canvas[cy][cx] = corner_bg
    for cx, cy in ((x0 + 1, y0 + 1), (x1 - 2, y0 + 1), (x0 + 1, y1 - 2), (x1 - 2, y1 - 2)):
        canvas[cy][cx] = border


def _draw_info_badge(canvas: list[list[int]], x0: int, y0: int, border: int, fill: int, fg: int) -> None:
    """Draw a crisp 11x11 rounded (i) badge."""
    pattern = [
        "..#######..",
        ".#FFFFFFF#.",
        "#FFFFFFFFF#",
        "#FFFF#FFFF#",
        "#FFFFFFFFF#",
        "#FFF##FFFF#",
        "#FFFF#FFFF#",
        "#FFFF#FFFF#",
        "#FFF###FFF#",
        ".#FFFFFFF#.",
        "..#######..",
    ]
    for ry, row in enumerate(pattern):
        for rx, ch in enumerate(row):
            if ch == "#":
                canvas[y0 + ry][x0 + rx] = border if (ry in (0, 1, 9, 10) or rx in (0, 1, 9, 10)) else fg
            elif ch == "F":
                canvas[y0 + ry][x0 + rx] = fill


def _draw_diamond_emblem(canvas: list[list[int]], cx: int, cy: int, outer: int, inner: int) -> None:
    """Draw a crisp 9x9 regal diamond emblem."""
    for dy in range(-4, 5):
        for dx in range(-4, 5):
            dist = abs(dx) + abs(dy)
            if dist <= 4:
                canvas[cy + dy][cx + dx] = outer if dist >= 3 else inner


def _draw_bullet(canvas: list[list[int]], x: int, y: int, color: int, core: int) -> None:
    """Draw a crisp 5x5 diamond bullet aligned to a 7px body-text line."""
    for dy in range(-2, 3):
        for dx in range(-2, 3):
            dist = abs(dx) + abs(dy)
            if dist <= 2:
                canvas[y + dy][x + dx] = core if dist == 0 else color


# ---------------------------------------------------------------------------
# Palette & screen specifications
# ---------------------------------------------------------------------------

DEFAULT_PALETTE: list[tuple[int, int, int]] = [
    (0, 0, 0),        # 0: transparent key (BG0 only; never drawn on BG1)
    (248, 248, 248),  # 1: pure GBA white (31,31,31 -> 248 in RGB555)
    (24, 24, 32),     # 2: crisp near-black body text
    (72, 80, 96),     # 3: medium-dark slate (secondary labels + BG0 pulsing prompt)
    (200, 208, 224),  # 4: subtle rule / divider
    (16, 48, 104),    # 5: deep royal navy (header + framework emphasis)
    (40, 88, 168),    # 6: royal steel blue (info badge border / accent)
    (232, 240, 248),  # 7: pale ice tint (header / badge fill)
    (144, 176, 224),  # 8: link pill border
    (16, 56, 144),    # 9: crisp royal link blue
    (232, 240, 248),  # 10: link pill background fill
    (88, 136, 208),   # 11: light accent blue
    (128, 136, 152),  # 12: muted caption gray
    (248, 248, 248),  # 13: reserved white
    (248, 248, 248),  # 14: reserved white
    (248, 248, 248),  # 15: reserved white
]

GRADO_PALETTE: list[tuple[int, int, int]] = [
    (0, 0, 0),        # 0: transparent key (BG0 only; never drawn on BG1)
    (248, 248, 248),  # 1: pure GBA white (31,31,31 -> 248 in RGB555)
    (24, 24, 32),     # 2: crisp near-black body text
    (72, 80, 96),     # 3: medium-dark slate (secondary labels + BG0 pulsing prompt)
    (224, 200, 192),  # 4: subtle warm rule / divider
    (120, 24, 40),    # 5: deep Grado imperial crimson (header + emphasis)
    (168, 40, 56),    # 6: regal crimson (emblem outer / bullets)
    (248, 240, 232),  # 7: pale warm ivory tint
    (144, 176, 224),  # 8: link pill border (cool blue contrast)
    (16, 56, 144),    # 9: crisp royal link blue
    (232, 240, 248),  # 10: link pill background fill
    (192, 144, 48),   # 11: antique Grado gold (emblem inner / accent)
    (120, 96, 96),    # 12: warm muted accent
    (248, 248, 248),  # 13: reserved white
    (248, 248, 248),  # 14: reserved white
    (248, 248, 248),  # 15: reserved white
]


@dataclass(frozen=True)
class ScreenVariant:
    name: str
    out_dir: Path
    palette: list[tuple[int, int, int]]


VARIANTS: dict[str, ScreenVariant] = {
    "expansion": ScreenVariant(
        name="expansion",
        out_dir=ROOT / "graphics/op_anim/expansion",
        palette=DEFAULT_PALETTE,
    ),
    "grado": ScreenVariant(
        name="grado",
        out_dir=ROOT / "graphics/op_anim/grado",
        palette=GRADO_PALETTE,
    ),
}


def _render_bg0_prompt() -> list[list[int]]:
    """Render BG0 with transparent background (0) and pulsing bottom prompt."""
    bg0 = [[0] * SCREEN_W for _ in range(SCREEN_H)]
    _draw_centered_text(
        bg0,
        y=140,
        text="Press any button to continue.",
        color=3,
        font=BODY_FONT,
        tracking=1,
        bold=True,
    )
    return bg0


def render_expansion_layers() -> tuple[list[list[int]], list[list[int]]]:
    """Render default modern framework start-game info screen (BG1, BG0)."""
    bg1 = [[1] * SCREEN_W for _ in range(SCREEN_H)]

    # Subtle tinted top header band
    _fill_rect(bg1, 0, 0, SCREEN_W, 25, 7)
    _fill_rect(bg1, 0, 25, SCREEN_W, 26, 6)
    _fill_rect(bg1, 0, 26, SCREEN_W, 27, 4)

    title = "FAN PROJECT NOTICE"
    title_w = _measure_text(title, TITLE_FONT, tracking=1)
    total_w = 11 + 6 + title_w
    start_x = (SCREEN_W - total_w) // 2
    _draw_info_badge(bg1, start_x, 7, border=6, fill=1, fg=5)
    _draw_text(bg1, start_x + 17, 8, title, color=5, font=TITLE_FONT, tracking=1)

    # Core statement (generous breathing room, unmistakable readability)
    _draw_centered_text(bg1, 41, "This is a fan project built on the", color=2)
    _draw_centered_text(bg1, 54, "laqieer/fireemblem8-expansion", color=5)
    _draw_centered_text(bg1, 67, "framework.", color=2)

    # Subtle mid separator
    _fill_rect(bg1, 32, 82, SCREEN_W - 32, 83, 4)

    # Repository link callout
    _draw_centered_text(bg1, 90, "Project Repository", color=3)
    _draw_frame_box(bg1, 8, 102, SCREEN_W - 8, 121, fill=10, border=8, corner_bg=1)
    _draw_centered_text(bg1, 108, "github.com/laqieer/fireemblem8-expansion", color=9)

    bg0 = _render_bg0_prompt()
    return bg1, bg0


def render_grado_layers() -> tuple[list[list[int]], list[list[int]]]:
    """Render Restoration of Grado example project start-game info screen (BG1, BG0)."""
    bg1 = [[1] * SCREEN_W for _ in range(SCREEN_H)]

    # Regal tinted top header band
    _fill_rect(bg1, 0, 0, SCREEN_W, 22, 7)
    _fill_rect(bg1, 0, 22, SCREEN_W, 23, 6)
    _fill_rect(bg1, 0, 23, SCREEN_W, 24, 11)

    title = "RESTORATION OF GRADO"
    title_w = _measure_text(title, TITLE_FONT, tracking=1)
    tx = (SCREEN_W - title_w) // 2
    _draw_text(bg1, tx, 7, title, color=5, font=TITLE_FONT, tracking=1)
    _draw_diamond_emblem(bg1, tx - 11, 11, outer=6, inner=11)
    _draw_diamond_emblem(bg1, tx + title_w + 10, 11, outer=6, inner=11)

    # Bundled example project statement
    _draw_centered_text(bg1, 29, "Bundled example project of the", color=2)
    _draw_centered_text(bg1, 39, "laqieer/fireemblem8-expansion framework.", color=5)

    # Thin divider separating identity from player reminders
    _fill_rect(bg1, 14, 50, SCREEN_W - 14, 51, 4)

    # Player reminders: trilingual wiki + GitHub Issues & Discussions
    _draw_bullet(bg1, 20, 59, color=6, core=11)
    _draw_text(bg1, 28, 56, "Trilingual player walkthrough &", color=2)
    _draw_text(bg1, 28, 66, "game-data wiki (EN / JA / ZH-Hans)", color=3)

    _draw_bullet(bg1, 20, 83, color=6, core=11)
    _draw_text(bg1, 28, 80, "Bug reports & feedback via", color=2)
    _draw_text(bg1, 28, 90, "GitHub Issues & Discussions", color=3)

    # Repository link callout box
    _draw_frame_box(bg1, 8, 103, SCREEN_W - 8, 122, fill=10, border=8, corner_bg=1)
    _draw_centered_text(bg1, 109, "github.com/laqieer/fireemblem8-expansion", color=9)

    bg0 = _render_bg0_prompt()
    return bg1, bg0


# ---------------------------------------------------------------------------
# Tile deduplication (with H/V flips) & FEGBA TSA / PNG / PAL encoding
# ---------------------------------------------------------------------------

def _extract_tile(layer: list[list[int]], tx: int, ty: int) -> tuple[int, ...]:
    x0 = tx * TILE_W
    y0 = ty * TILE_H
    return tuple(layer[y0 + py][x0 + px] for py in range(TILE_H) for px in range(TILE_W))


def _flip_tile(tile: tuple[int, ...], hflip: bool, vflip: bool) -> tuple[int, ...]:
    out: list[int] = []
    for py in range(TILE_H):
        sy = (TILE_H - 1 - py) if vflip else py
        for px in range(TILE_W):
            sx = (TILE_W - 1 - px) if hflip else px
            out.append(tile[sy * TILE_W + sx])
    return tuple(out)


def encode_screen_assets(
    bg1: list[list[int]],
    bg0: list[list[int]],
    palette: list[tuple[int, int, int]],
) -> tuple[Image.Image, str, bytes, bytes]:
    """Deduplicate BG1 + BG0 into 4bpp tileset PNG, JASC .pal, and BG0/BG1 .tsa.bin."""
    if len(palette) != 16:
        raise ValueError(f"expected 16 palette colors, got {len(palette)}")

    # Reserve tile 0 as all-transparent (0) and tile 1 as solid opaque white (1).
    tiles: list[tuple[int, ...]] = [
        (0,) * 64,
        (1,) * 64,
    ]
    lookup: dict[tuple[int, ...], tuple[int, int]] = {}

    def _register_tile(tile: tuple[int, ...], tid: int) -> None:
        for vflip in (0, 1):
            for hflip in (0, 1):
                variant = _flip_tile(tile, bool(hflip), bool(vflip))
                flags = (vflip << 11) | (hflip << 10)
                lookup.setdefault(variant, (tid, flags))

    _register_tile(tiles[0], 0)
    _register_tile(tiles[1], 1)

    def _encode_layer(layer: list[list[int]]) -> bytes:
        # FEGBA .tsa.bin header: width-1, height-1; entries bottom-to-top!
        entries: list[int] = []
        for tsa_row in range(GRID_ROWS):
            screen_ty = GRID_ROWS - 1 - tsa_row
            for tx in range(GRID_COLS):
                tile = _extract_tile(layer, tx, screen_ty)
                found = lookup.get(tile)
                if found is None:
                    tid = len(tiles)
                    tiles.append(tile)
                    _register_tile(tile, tid)
                    flags = 0
                else:
                    tid, flags = found
                entries.append(flags | (tid & 0x3FF))
        return bytes([GRID_COLS - 1, GRID_ROWS - 1]) + struct.pack(f"<{len(entries)}H", *entries)

    bg1_tsa = _encode_layer(bg1)
    bg0_tsa = _encode_layer(bg0)

    if len(tiles) > MAX_VRAM_TILES:
        raise ValueError(
            f"tileset uses {len(tiles)} tiles, exceeding VRAM budget {MAX_VRAM_TILES}"
        )

    # Pack tiles into an 8 x (8 * len(tiles)) 4-bit indexed PNG matching gbagfx layout.
    qpal = [_quantize_rgb555(c) for c in palette]
    img = Image.new("P", (TILE_W, TILE_H * len(tiles)))
    flat_pal: list[int] = []
    for r, g, b in qpal:
        flat_pal.extend((r, g, b))
    img.putpalette(flat_pal)

    px_data: list[int] = []
    for tile in tiles:
        px_data.extend(tile)
    img.putdata(px_data)

    pal_lines = ["JASC-PAL", "0100", "16"] + [f"{r} {g} {b}" for r, g, b in qpal]
    # tools/gbagfx/gbagfx strictly requires CRLF line endings in JASC .pal files.
    pal_text = "\r\n".join(pal_lines) + "\r\n"
    return img, pal_text, bg0_tsa, bg1_tsa


def render_variant(name: str) -> tuple[Image.Image, str, bytes, bytes, list[list[int]], list[list[int]]]:
    variant = VARIANTS[name]
    if name == "expansion":
        bg1, bg0 = render_expansion_layers()
    elif name == "grado":
        bg1, bg0 = render_grado_layers()
    else:
        raise KeyError(name)
    img, pal_text, bg0_tsa, bg1_tsa = encode_screen_assets(bg1, bg0, variant.palette)
    return img, pal_text, bg0_tsa, bg1_tsa, bg1, bg0


def composite_preview(
    bg1: list[list[int]],
    bg0: list[list[int]],
    palette: list[tuple[int, int, int]],
    include_bg0: bool = True,
) -> Image.Image:
    qpal = [_quantize_rgb555(c) for c in palette]
    # Simulate GBA 5-bit-to-8-bit expansion ((c5 << 3) | (c5 >> 2)).
    gba_rgb = [
        tuple(((c >> 3) << 3) | ((c >> 3) >> 2) for c in rgb)
        for rgb in qpal
    ]
    out = Image.new("RGB", (SCREEN_W, SCREEN_H))
    pixels: list[tuple[int, int, int]] = []
    for y in range(SCREEN_H):
        row1 = bg1[y]
        row0 = bg0[y]
        for x in range(SCREEN_W):
            idx = row0[x] if (include_bg0 and row0[x] != 0) else row1[x]
            pixels.append(gba_rgb[idx])
    out.putdata(pixels)
    return out


def _png_bytes(img: Image.Image) -> bytes:
    import io
    buf = io.BytesIO()
    img.save(buf, format="PNG", bits=4, optimize=True)
    return buf.getvalue()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--variant",
        choices=("all", *VARIANTS.keys()),
        default="all",
        help="Which start-game info screen variant to process.",
    )
    parser.add_argument(
        "--write",
        action="store_true",
        help="Write committed .png/.pal/.tsa.bin files under graphics/op_anim/.",
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="Verify committed .png/.pal/.tsa.bin files match deterministic output.",
    )
    parser.add_argument(
        "--preview-dir",
        type=Path,
        default=None,
        help="Optional directory to write 1x and 3x composite RGB preview PNGs.",
    )
    args = parser.parse_args(argv)

    names = list(VARIANTS.keys()) if args.variant == "all" else [args.variant]
    if not (args.write or args.check or args.preview_dir):
        parser.error("specify at least one of --write, --check, or --preview-dir")

    drift: list[str] = []
    for name in names:
        variant = VARIANTS[name]
        img, pal_text, bg0_tsa, bg1_tsa, bg1, bg0 = render_variant(name)
        tile_count = img.height // TILE_H
        png_raw = _png_bytes(img)
        pal_raw = pal_text.encode("ascii")

        targets = {
            variant.out_dir / "StartInfoScreen.png": png_raw,
            variant.out_dir / "StartInfoScreen.pal": pal_raw,
            variant.out_dir / "StartInfoScreenBG0.tsa.bin": bg0_tsa,
            variant.out_dir / "StartInfoScreenBG1.tsa.bin": bg1_tsa,
        }
        print(
            f"[{name}] tiles={tile_count}/{MAX_VRAM_TILES} "
            f"png={len(png_raw)}B bg0_tsa={len(bg0_tsa)}B bg1_tsa={len(bg1_tsa)}B"
        )

        if args.write:
            variant.out_dir.mkdir(parents=True, exist_ok=True)
            for path, payload in targets.items():
                path.write_bytes(payload)

        if args.check:
            for path, expected in targets.items():
                if not path.is_file():
                    drift.append(f"missing {path.relative_to(ROOT)}")
                elif path.read_bytes() != expected:
                    drift.append(f"drift in {path.relative_to(ROOT)}")

        if args.preview_dir is not None:
            args.preview_dir.mkdir(parents=True, exist_ok=True)
            prev = composite_preview(bg1, bg0, variant.palette, include_bg0=True)
            prev.save(args.preview_dir / f"{name}_1x.png")
            prev.resize((SCREEN_W * 3, SCREEN_H * 3), Image.NEAREST).save(
                args.preview_dir / f"{name}_3x.png"
            )

    if drift:
        for item in drift:
            print(f"ERROR: {item}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
