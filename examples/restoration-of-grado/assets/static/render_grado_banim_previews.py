#!/usr/bin/env python3
"""Render animated battle-animation palette preview GIFs for the 8 new original Grado characters.

Decodes the game's actual OAM battle-animation motion scripts (`banim/*_motion.s`),
indexed 4bpp sprite sheets (`graphics/banim/*_sheet_*.png`), and authored 5-bank
`.agbpal` palettes (`graphics/banim/character_palette/grado/banim_pal_grado_*.agbpal`)
to emit one deterministic animated GIF per character showing their shipped
portrait alongside animated Base Class (Player Bank 0), Base Class (Green NPC
Bank 2), Promotion 1 (Player Bank 0), and Promotion 2 (Player Bank 0).

Matches FE8's runtime battle-animation renderer (`src/banim-ekrmain.c` and
`src/animedrv.c`):
  - Composites synchronized rear (`BANIM_MODE_NORMAL_ATK_PRIORITY_L`, mode 1)
    and front (`BANIM_MODE_NORMAL_ATK`, mode 0) layers at each sampled tick.
  - Parses and applies GBA OAM 8.8 fixed-point affine transforms
    (`banim_frame_affine` when `attr0 & 0x0100`, including double-size
    `attr0 & 0x0200` boxes and `(attr1 >> 9) & 0x1F` matrix indices).
  - Derives shared per-class canvas bounds dynamically from the union of all
    OAM extents across both layers so zero sprite pixels are clipped.

Usage:
    python3 examples/restoration-of-grado/assets/static/render_grado_banim_previews.py \
        --out-dir build/grado-banim-previews
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from pathlib import Path
import re
import struct
import sys
from typing import Any

try:
    import numpy as np
    from PIL import Image, ImageDraw
except ImportError:  # pragma: no cover - guarded by _require_imaging_deps
    np = None  # type: ignore[assignment]
    Image = None  # type: ignore[assignment]
    ImageDraw = None  # type: ignore[assignment]

_THIS_DIR = Path(__file__).resolve().parent
if str(_THIS_DIR) not in sys.path:
    sys.path.insert(0, str(_THIS_DIR))

import build_grado_banim_palettes as pal_gen  # noqa: E402

REPO_ROOT = pal_gen.REPO_ROOT

# GBA OAM dimensions indexed by (attr0 shape bits 15..14, attr1 size bits 15..14)
OAM_DIMS: dict[tuple[int, int], tuple[int, int]] = {
    (0, 0): (8, 8),   (0, 1): (16, 16), (0, 2): (32, 32), (0, 3): (64, 64),
    (1, 0): (16, 8),  (1, 1): (32, 8),  (1, 2): (32, 16), (1, 3): (64, 32),
    (2, 0): (8, 16),  (2, 1): (8, 32),  (2, 2): (16, 32), (2, 3): (32, 64),
}

CLASS_MOTION_STEM: dict[str, str] = {
    "CLASS_ARMOR_KNIGHT":  "banim_armm_sp1",
    "CLASS_GENERAL":       "banim_genm_al1",
    "CLASS_GREAT_KNIGHT":  "banim_grkm_sw1",
    "CLASS_CAVALIER":      "banim_sokm_sp1",
    "CLASS_PALADIN":       "banim_pakm_sw1",
    "CLASS_ARCHER_F":      "banim_arcf_ar1",
    "CLASS_SNIPER_F":      "banim_snif_ar1",
    "CLASS_RANGER_F":      "banim_forf_ar1",
    "CLASS_THIEF":         "banim_thim_sw1",
    "CLASS_ASSASSIN":      "banim_asnm_sw1",
    "CLASS_ROGUE":         "banim_rogm_sw1",
    "CLASS_MAGE_F":        "banim_magf_mg1",
    "CLASS_SAGE_F":        "banim_sagf_mg1",
    "CLASS_MAGE_KNIGHT_F": "banim_mgkf_mg1_2",
    "CLASS_WYVERN_RIDER":  "banim_drkm_sp1",
    "CLASS_WYVERN_LORD":   "banim_drmm_sp1_2",
    "CLASS_WYVERN_KNIGHT": "banim_wykm_sp1",
    "CLASS_FIGHTER":       "banim_figm_ax1",
    "CLASS_HERO":          "banim_bram_sw1",
    "CLASS_WARRIOR":       "banim_warm_ax1",
    "CLASS_CLERIC":        "banim_prif_ro1",
    "CLASS_BISHOP_F":      "banim_bisf_mg1",
    "CLASS_VALKYRIE":      "banim_valf_mg1_2",
}

PRETTY_CLASS_NAME: dict[str, str] = {
    "CLASS_ARMOR_KNIGHT":  "Armor Knight",
    "CLASS_GENERAL":       "General",
    "CLASS_GREAT_KNIGHT":  "Great Knight",
    "CLASS_CAVALIER":      "Cavalier",
    "CLASS_PALADIN":       "Paladin",
    "CLASS_ARCHER_F":      "Archer (F)",
    "CLASS_SNIPER_F":      "Sniper (F)",
    "CLASS_RANGER_F":      "Ranger (F)",
    "CLASS_THIEF":         "Thief",
    "CLASS_ASSASSIN":      "Assassin",
    "CLASS_ROGUE":         "Rogue",
    "CLASS_MAGE_F":        "Mage (F)",
    "CLASS_SAGE_F":        "Sage (F)",
    "CLASS_MAGE_KNIGHT_F": "Mage Knight (F)",
    "CLASS_WYVERN_RIDER":  "Wyvern Rider",
    "CLASS_WYVERN_LORD":   "Wyvern Lord",
    "CLASS_WYVERN_KNIGHT": "Wyvern Knight",
    "CLASS_FIGHTER":       "Fighter",
    "CLASS_HERO":          "Hero",
    "CLASS_WARRIOR":       "Warrior",
    "CLASS_CLERIC":        "Cleric",
    "CLASS_BISHOP_F":      "Bishop (F)",
    "CLASS_VALKYRIE":      "Valkyrie",
}

CHARACTER_ORDER: tuple[str, ...] = (
    "odo", "perrin", "reva", "rein", "vera", "falk", "halric", "elna",
)

BG_RGB: tuple[int, int, int] = (32, 36, 44)
PORTRAIT_COL_W = 176
SPRITE_COL_W = 186
CANVAS_W = PORTRAIT_COL_W + SPRITE_COL_W * 4
CANVAS_H = 196

FrameStep = tuple[int, str, str]          # (duration_ticks, sheet_name, oam_frame_label)
AffineMatrix = tuple[int, int, int, int]  # signed 8.8 fixed-point (pa, pb, pc, pd)
OamEntry = tuple[int, int, int, int, int] # (attr0, attr1, attr2, dx, dy)


@dataclass(frozen=True)
class OamFrameData:
    affines: tuple[AffineMatrix, ...]
    oams: tuple[OamEntry, ...]


def _require_imaging_deps() -> None:
    if np is None or Image is None or ImageDraw is None:
        raise RuntimeError(
            "Rendering battle-animation preview GIFs requires Pillow and NumPy "
            "(install python3-pil and python3-numpy)."
        )


def _signed16(val: int) -> int:
    val &= 0xFFFF
    return val - 0x10000 if val >= 0x8000 else val


def _oam_box_size(a0: int, a1: int) -> tuple[int, int, int, int]:
    """Return (tex_w, tex_h, box_w, box_h) accounting for GBA affine double-size (attr0 bits 8..9)."""
    shape = (a0 >> 14) & 3
    size = (a1 >> 14) & 3
    ow, oh = OAM_DIMS[(shape, size)]
    if (a0 & 0x0300) == 0x0300:
        return ow, oh, ow * 2, oh * 2
    return ow, oh, ow, oh


def _parse_mode_frames(mode_block: str) -> list[FrameStep]:
    frames: list[FrameStep] = []
    for match in re.finditer(
        r"banim_code_frame\s+(\d+)\s*,\s*(\w+)\s*,\s*\d+\s*,\s*(\w+)\s*-",
        mode_block,
    ):
        frames.append((int(match.group(1)), match.group(2), match.group(3)))
    return frames


def parse_attack_sequence(
    class_macro: str,
    repo_root: Path = REPO_ROOT,
) -> tuple[list[FrameStep], list[FrameStep], dict[str, OamFrameData]]:
    """Parse synchronized front (mode 0) and rear (mode 1) attack sequences plus OAM/affine blocks."""
    if class_macro not in CLASS_MOTION_STEM:
        raise ValueError(f"Unsupported class macro for preview rendering: {class_macro}")
    stem = CLASS_MOTION_STEM[class_macro]
    motion_path = repo_root / f"banim/{stem}_motion.s"
    text = motion_path.read_text(encoding="utf-8")
    if ".section .data.script" not in text:
        raise ValueError(f"Missing .section .data.script in {motion_path}")
    script_section = text.split(".section .data.script", 1)[1]
    mode_blocks = script_section.split("banim_code_end_mode")

    front_frames = _parse_mode_frames(mode_blocks[0])
    if not front_frames:
        raise ValueError(f"No front-layer banim_code_frame entries found in {motion_path}")
    rear_frames = _parse_mode_frames(mode_blocks[1]) if len(mode_blocks) > 2 else []

    oam_cache: dict[str, OamFrameData] = {}
    for _, _, frame_label in front_frames + rear_frames:
        if frame_label in oam_cache:
            continue
        oam_block = re.search(
            rf"\b{re.escape(frame_label)}:\s*\n(.*?)banim_frame_end",
            text,
            re.DOTALL,
        )
        if not oam_block:
            raise ValueError(f"Missing OAM frame label {frame_label!r} in {motion_path}")
        affines: list[AffineMatrix] = []
        oams: list[OamEntry] = []
        for line in oam_block.group(1).splitlines():
            am = re.search(
                r"banim_frame_affine\s+([^,\s]+)\s*,\s*([^,\s]+)\s*,\s*([^,\s]+)\s*,\s*([^,\s]+)",
                line,
            )
            if am:
                affines.append((
                    _signed16(int(am.group(1), 0)),
                    _signed16(int(am.group(2), 0)),
                    _signed16(int(am.group(3), 0)),
                    _signed16(int(am.group(4), 0)),
                ))
                continue
            om = re.search(
                r"banim_frame_oam\s+([^,\s]+)\s*,\s*([^,\s]+)\s*,\s*([^,\s]+)\s*,\s*([^,\s]+)\s*,\s*([^,\s]+)",
                line,
            )
            if om:
                oams.append((
                    int(om.group(1), 0),
                    int(om.group(2), 0),
                    int(om.group(3), 0),
                    int(om.group(4), 0),
                    int(om.group(5), 0),
                ))
        oam_cache[frame_label] = OamFrameData(affines=tuple(affines), oams=tuple(oams))
    return front_frames, rear_frames, oam_cache


def _sample_timeline(timeline: list[FrameStep], target_t: float) -> FrameStep:
    acc = 0.0
    for item in timeline:
        acc += max(1, item[0])
        if target_t < acc:
            return item
    return timeline[-1]


def _draw_oam_layer(
    canvas: Any,
    sheet: Any,
    frame_data: OamFrameData,
    cx: int,
    cy: int,
) -> None:
    """Composite one OAM frame layer onto `canvas` with GBA priority order and affine transforms."""
    height, width = canvas.shape
    for a0, a1, a2, ox, oy in reversed(frame_data.oams):
        ow, oh, box_w, box_h = _oam_box_size(a0, a1)
        tid = a2 & 0x3FF
        tx0, ty0 = tid % 32, tid // 32
        patch = sheet[ty0 * 8 : ty0 * 8 + oh, tx0 * 8 : tx0 * 8 + ow]
        dx, dy = cx + ox, cy + oy

        if a0 & 0x0100:
            # GBA OAM Affine sprite: attr1 bits 13..9 select affine matrix index (no H/V flip)
            mat_idx = (a1 >> 9) & 0x1F
            if mat_idx >= len(frame_data.affines):
                raise ValueError(
                    f"Affine OAM references matrix index {mat_idx}, "
                    f"but frame defines only {len(frame_data.affines)} affine matrix/matrices"
                )
            pa, pb, pc, pd = frame_data.affines[mat_idx]
            half_bw = box_w // 2
            half_bh = box_h // 2
            half_ow = ow // 2
            half_oh = oh // 2
            for py in range(box_h):
                yy = dy + py
                if not (0 <= yy < height):
                    continue
                ry = py - half_bh
                for px in range(box_w):
                    xx = dx + px
                    if not (0 <= xx < width):
                        continue
                    rx = px - half_bw
                    src_x = ((pa * rx + pb * ry) >> 8) + half_ow
                    src_y = ((pc * rx + pd * ry) >> 8) + half_oh
                    if 0 <= src_x < ow and 0 <= src_y < oh:
                        v = patch[src_y, src_x]
                        if v != 0:
                            canvas[yy, xx] = v
        else:
            rendered = patch
            if (a1 >> 12) & 1:
                rendered = rendered[:, ::-1]
            if (a1 >> 13) & 1:
                rendered = rendered[::-1, :]
            for py in range(rendered.shape[0]):
                yy = dy + py
                if not (0 <= yy < height):
                    continue
                for px in range(rendered.shape[1]):
                    xx = dx + px
                    if not (0 <= xx < width):
                        continue
                    v = rendered[py, px]
                    if v != 0:
                        canvas[yy, xx] = v


def render_class_animation_index_frames(
    class_macro: str,
    *,
    n_steps: int = 24,
    repo_root: Path = REPO_ROOT,
) -> list[Any]:
    """Render `n_steps` dual-layer, affine-accurate, unclipped 4bpp index frames for `class_macro`."""
    _require_imaging_deps()
    if n_steps < 2:
        raise ValueError(f"n_steps must be >= 2, got {n_steps}")

    front_seq, rear_seq, oam_cache = parse_attack_sequence(class_macro, repo_root=repo_root)
    front_timeline = [(20, front_seq[0][1], front_seq[0][2])] + front_seq + [(16, front_seq[0][1], front_seq[0][2])]
    rear_timeline = (
        [(20, rear_seq[0][1], rear_seq[0][2])] + rear_seq + [(16, rear_seq[0][1], rear_seq[0][2])]
        if rear_seq
        else []
    )
    total_ticks = sum(max(1, dur) for dur, _, _ in front_timeline)

    sampled_pairs: list[tuple[FrameStep, FrameStep | None]] = []
    for step_idx in range(n_steps):
        target_t = (step_idx * total_ticks) / n_steps
        f_step = _sample_timeline(front_timeline, target_t)
        r_step = _sample_timeline(rear_timeline, target_t) if rear_timeline else None
        sampled_pairs.append((f_step, r_step))

    min_x = 0
    min_y = 0
    max_x = 1
    max_y = 1
    have_oam = False
    for f_step, r_step in sampled_pairs:
        for step in (r_step, f_step):
            if step is None:
                continue
            for a0, a1, _, ox, oy in oam_cache[step[2]].oams:
                _, _, box_w, box_h = _oam_box_size(a0, a1)
                if not have_oam:
                    min_x, min_y = ox, oy
                    max_x, max_y = ox + box_w, oy + box_h
                    have_oam = True
                else:
                    min_x = min(min_x, ox)
                    min_y = min(min_y, oy)
                    max_x = max(max_x, ox + box_w)
                    max_y = max(max_y, oy + box_h)
    if not have_oam:
        raise RuntimeError(f"No OAM pieces found in sampled frames for {class_macro}")

    width = max_x - min_x
    height = max_y - min_y
    cx = -min_x
    cy = -min_y
    sheet_cache: dict[str, Any] = {}

    def get_sheet(sheet_name: str) -> Any:
        if sheet_name not in sheet_cache:
            sheet_path = repo_root / f"graphics/banim/{sheet_name}.png"
            with Image.open(sheet_path) as sheet_im:
                sheet_cache[sheet_name] = np.array(sheet_im) & 0xF
        return sheet_cache[sheet_name]

    rendered_maps: list[Any] = []
    for f_step, r_step in sampled_pairs:
        canvas = np.zeros((height, width), dtype=np.uint8)
        if r_step is not None and r_step[2] != f_step[2]:
            _draw_oam_layer(canvas, get_sheet(r_step[1]), oam_cache[r_step[2]], cx, cy)
        _draw_oam_layer(canvas, get_sheet(f_step[1]), oam_cache[f_step[2]], cx, cy)
        rendered_maps.append(canvas)

    union = np.zeros((height, width), dtype=bool)
    for im in rendered_maps:
        union |= (im > 0)
    nz = np.argwhere(union)
    if len(nz) == 0:
        raise RuntimeError(f"Empty rendered animation for {class_macro}")
    y0, x0 = nz.min(axis=0)
    y1, x1 = nz.max(axis=0)
    pad = 4
    crop_y0 = max(0, int(y0) - pad)
    crop_x0 = max(0, int(x0) - pad)
    crop_y1 = min(height - 1, int(y1) + pad)
    crop_x1 = min(width - 1, int(x1) + pad)
    return [im[crop_y0 : crop_y1 + 1, crop_x0 : crop_x1 + 1] for im in rendered_maps]


def render_class_animation_frames(
    class_macro: str,
    agbpal_path: Path,
    bank: int,
    *,
    n_steps: int = 24,
    bg: tuple[int, int, int] = BG_RGB,
    repo_root: Path = REPO_ROOT,
) -> list[Any]:
    """Sample `n_steps` aligned RGB frames across idle + primary attack animation for one class/palette bank."""
    _require_imaging_deps()
    if not (0 <= bank <= 4):
        raise ValueError(f"Palette bank must be in 0..4, got {bank}")

    raw_pal = agbpal_path.read_bytes()
    if len(raw_pal) != 160:
        raise ValueError(f"Expected 160-byte 5-bank .agbpal, got {len(raw_pal)} bytes: {agbpal_path}")
    lut = np.zeros((16, 3), dtype=np.uint8)
    lut[0] = bg
    for idx in range(1, 16):
        val = struct.unpack_from("<H", raw_pal, bank * 32 + idx * 2)[0]
        lut[idx] = (
            ((val & 31) * 255) // 31,
            (((val >> 5) & 31) * 255) // 31,
            (((val >> 10) & 31) * 255) // 31,
        )

    idx_frames = render_class_animation_index_frames(
        class_macro,
        n_steps=n_steps,
        repo_root=repo_root,
    )
    return [Image.fromarray(lut[im], "RGB") for im in idx_frames]


def _fit_sprite_to_panel(spr: Any, max_w: int, max_h: int) -> Any:
    """Scale `spr` cleanly to fit inside `(max_w, max_h)` without clipping any pixels."""
    if spr.width * 2 <= max_w and spr.height * 2 <= max_h:
        return spr.resize((spr.width * 2, spr.height * 2), Image.NEAREST)
    if spr.width <= max_w and spr.height <= max_h:
        return spr
    ratio = min(max_w / spr.width, max_h / spr.height)
    new_w = max(1, int(round(spr.width * ratio)))
    new_h = max(1, int(round(spr.height * ratio)))
    return spr.resize((new_w, new_h), Image.NEAREST)


def render_character_preview_gif(
    slug: str,
    dest_path: Path,
    *,
    n_steps: int = 24,
    duration_ms: int = 85,
    repo_root: Path = REPO_ROOT,
) -> Path:
    """Render one character's 4-panel animated battle-animation preview GIF to `dest_path`."""
    _require_imaging_deps()
    if duration_ms < 20:
        raise ValueError(f"duration_ms must be >= 20, got {duration_ms}")
    specs = sorted(
        (sp for sp in pal_gen.GRADO_BANIM_PALETTE_SPECS if sp.slug == slug),
        key=lambda sp: sp.config_slot,
    )
    if len(specs) != 3:
        raise ValueError(f"Unknown Grado original character slug: {slug!r}")

    portrait_path = repo_root / f"graphics/portraits/grado/{slug}/{slug}.png"
    with Image.open(portrait_path) as portrait_im:
        portrait = portrait_im.convert("RGB").crop((0, 0, 96, 80)).resize((144, 120), Image.NEAREST)

    pal_dir = repo_root / "graphics/banim/character_palette/grado"
    panels_meta = [
        (specs[0], 0, f"{PRETTY_CLASS_NAME[specs[0].class_macro]} (Player)"),
        (specs[0], 2, f"{PRETTY_CLASS_NAME[specs[0].class_macro]} (NPC)"),
        (specs[1], 0, f"{PRETTY_CLASS_NAME[specs[1].class_macro]} (Promo 1)"),
        (specs[2], 0, f"{PRETTY_CLASS_NAME[specs[2].class_macro]} (Promo 2)"),
    ]
    panel_seqs = [
        render_class_animation_frames(
            sp.class_macro,
            pal_dir / f"{sp.symbol}.agbpal",
            bank,
            n_steps=n_steps,
            bg=BG_RGB,
            repo_root=repo_root,
        )
        for sp, bank, _ in panels_meta
    ]

    max_panel_w = SPRITE_COL_W - 12
    max_panel_h = CANVAS_H - 36

    gif_frames = []
    for step_idx in range(n_steps):
        frame = Image.new("RGB", (CANVAS_W, CANVAS_H), BG_RGB)
        draw = ImageDraw.Draw(frame)
        draw.text((16, 10), f"{slug.upper()}  ({specs[0].character_macro})", fill=(255, 255, 255))
        frame.paste(portrait, (16, 44))
        for col_idx, ((_, _, label), seq_imgs) in enumerate(zip(panels_meta, panel_seqs)):
            x0 = PORTRAIT_COL_W + col_idx * SPRITE_COL_W
            draw.line([(x0, 6), (x0, CANVAS_H - 6)], fill=(60, 66, 78))
            draw.text((x0 + 8, 10), label, fill=(215, 225, 240))
            spr_scaled = _fit_sprite_to_panel(seq_imgs[step_idx], max_panel_w, max_panel_h)
            px = x0 + (SPRITE_COL_W - spr_scaled.width) // 2
            py = 28 + (CANVAS_H - 34 - spr_scaled.height) // 2
            frame.paste(spr_scaled, (px, py))
        gif_frames.append(
            frame.quantize(colors=256, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE)
        )

    dest_path.parent.mkdir(parents=True, exist_ok=True)
    gif_frames[0].save(
        dest_path,
        save_all=True,
        append_images=gif_frames[1:],
        duration=duration_ms,
        loop=0,
        optimize=True,
    )
    return dest_path


def render_all_previews(
    out_dir: Path,
    *,
    characters: tuple[str, ...] | list[str] = CHARACTER_ORDER,
    n_steps: int = 24,
    duration_ms: int = 85,
    repo_root: Path = REPO_ROOT,
) -> list[Path]:
    """Render preview GIFs for the selected Grado original characters into `out_dir`."""
    valid = set(CHARACTER_ORDER)
    unknown = [slug for slug in characters if slug not in valid]
    if unknown:
        raise ValueError(f"Unknown character slug(s): {', '.join(unknown)}; expected subset of {CHARACTER_ORDER}")
    written: list[Path] = []
    for slug in characters:
        dest = out_dir / f"grado_banim_{slug}.gif"
        render_character_preview_gif(
            slug,
            dest,
            n_steps=n_steps,
            duration_ms=duration_ms,
            repo_root=repo_root,
        )
        written.append(dest)
    return written


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--out-dir",
        type=Path,
        default=REPO_ROOT / "build/grado-banim-previews",
        help="Output directory for animated preview GIFs (default: build/grado-banim-previews)",
    )
    parser.add_argument(
        "--characters",
        nargs="+",
        choices=CHARACTER_ORDER,
        default=list(CHARACTER_ORDER),
        help="Subset of original Grado character slugs to render (default: all 8)",
    )
    parser.add_argument(
        "--steps",
        type=int,
        default=24,
        help="Number of sampled animation steps per GIF (default: 24)",
    )
    parser.add_argument(
        "--duration-ms",
        type=int,
        default=85,
        help="Frame duration in milliseconds (default: 85)",
    )
    args = parser.parse_args(argv)
    written = render_all_previews(
        args.out_dir,
        characters=args.characters,
        n_steps=args.steps,
        duration_ms=args.duration_ms,
    )
    for path in written:
        print(f"Wrote {path} ({path.stat().st_size} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
