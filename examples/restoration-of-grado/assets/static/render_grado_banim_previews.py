#!/usr/bin/env python3
"""Render animated battle-animation palette preview GIFs for the 8 new original Grado characters.

Decodes the game's actual OAM battle-animation motion scripts (`banim/*_motion.s`),
indexed 4bpp sprite sheets (`graphics/banim/*_sheet_*.png`), and authored 5-bank
`.agbpal` palettes (`graphics/banim/character_palette/grado/banim_pal_grado_*.agbpal`)
to emit one deterministic animated GIF per character showing their shipped
portrait alongside animated Base Class (Player Bank 0), Base Class (Green NPC
Bank 2), Promotion 1 (Player Bank 0), and Promotion 2 (Player Bank 0).

Usage:
    python3 examples/restoration-of-grado/assets/static/render_grado_banim_previews.py \
        --out-dir build/grado-banim-previews
"""

from __future__ import annotations

import argparse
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


def _require_imaging_deps() -> None:
    if np is None or Image is None or ImageDraw is None:
        raise RuntimeError(
            "Rendering battle-animation preview GIFs requires Pillow and NumPy "
            "(install python3-pil and python3-numpy)."
        )


def parse_attack_sequence(
    class_macro: str,
    repo_root: Path = REPO_ROOT,
) -> tuple[list[tuple[int, str, str]], dict[str, list[tuple[int, int, int, int, int]]]]:
    """Parse (duration_ticks, sheet_name, oam_frame_label) and OAM lists for the primary attack mode."""
    if class_macro not in CLASS_MOTION_STEM:
        raise ValueError(f"Unsupported class macro for preview rendering: {class_macro}")
    stem = CLASS_MOTION_STEM[class_macro]
    motion_path = repo_root / f"banim/{stem}_motion.s"
    text = motion_path.read_text(encoding="utf-8")
    if ".section .data.script" not in text:
        raise ValueError(f"Missing .section .data.script in {motion_path}")
    script_section = text.split(".section .data.script", 1)[1]
    mode_block = script_section.split("banim_code_end_mode", 1)[0]

    frames: list[tuple[int, str, str]] = []
    for match in re.finditer(
        r"banim_code_frame\s+(\d+)\s*,\s*(\w+)\s*,\s*\d+\s*,\s*(\w+)\s*-",
        mode_block,
    ):
        frames.append((int(match.group(1)), match.group(2), match.group(3)))
    if not frames:
        raise ValueError(f"No banim_code_frame entries found in {motion_path}")

    oam_cache: dict[str, list[tuple[int, int, int, int, int]]] = {}
    for _, _, frame_label in frames:
        if frame_label in oam_cache:
            continue
        oam_block = re.search(
            rf"\b{re.escape(frame_label)}:\s*\n(.*?)banim_frame_end",
            text,
            re.DOTALL,
        )
        if not oam_block:
            raise ValueError(f"Missing OAM frame label {frame_label!r} in {motion_path}")
        oams: list[tuple[int, int, int, int, int]] = []
        for line in oam_block.group(1).splitlines():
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
        oam_cache[frame_label] = oams
    return frames, oam_cache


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
    if n_steps < 2:
        raise ValueError(f"n_steps must be >= 2, got {n_steps}")
    if not (0 <= bank <= 4):
        raise ValueError(f"Palette bank must be in 0..4, got {bank}")

    seq, oam_cache = parse_attack_sequence(class_macro, repo_root=repo_root)
    timeline = [(20, seq[0][1], seq[0][2])] + seq + [(16, seq[0][1], seq[0][2])]
    total_ticks = sum(max(1, dur) for dur, _, _ in timeline)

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

    height, width = 128, 168
    cx, cy = 96, 88
    sheet_cache: dict[str, Any] = {}

    def render_index_frame(sheet_name: str, frame_label: str) -> Any:
        if sheet_name not in sheet_cache:
            sheet_path = repo_root / f"graphics/banim/{sheet_name}.png"
            with Image.open(sheet_path) as sheet_im:
                sheet_cache[sheet_name] = np.array(sheet_im) & 0xF
        sheet = sheet_cache[sheet_name]
        imap = np.zeros((height, width), dtype=np.uint8)
        for a0, a1, a2, ox, oy in reversed(oam_cache[frame_label]):
            shape = (a0 >> 14) & 3
            size = (a1 >> 14) & 3
            hflip = (a1 >> 12) & 1
            vflip = (a1 >> 13) & 1
            tid = a2 & 0x3FF
            ow, oh = OAM_DIMS[(shape, size)]
            tx0, ty0 = tid % 32, tid // 32
            patch = sheet[ty0 * 8 : ty0 * 8 + oh, tx0 * 8 : tx0 * 8 + ow]
            if hflip:
                patch = patch[:, ::-1]
            if vflip:
                patch = patch[::-1, :]
            dx, dy = cx + ox, cy + oy
            for py in range(patch.shape[0]):
                yy = dy + py
                if not (0 <= yy < height):
                    continue
                for px in range(patch.shape[1]):
                    xx = dx + px
                    if not (0 <= xx < width):
                        continue
                    v = patch[py, px]
                    if v != 0:
                        imap[yy, xx] = v
        return imap

    sampled: list[Any] = []
    for step_idx in range(n_steps):
        target_t = (step_idx * total_ticks) / n_steps
        acc = 0.0
        chosen = timeline[-1]
        for item in timeline:
            acc += max(1, item[0])
            if target_t < acc:
                chosen = item
                break
        sampled.append(render_index_frame(chosen[1], chosen[2]))

    union = np.zeros((height, width), dtype=bool)
    for im in sampled:
        union |= (im > 0)
    nz = np.argwhere(union)
    if len(nz) == 0:
        raise RuntimeError(f"Empty rendered animation for {class_macro}")
    y0, x0 = nz.min(axis=0)
    y1, x1 = nz.max(axis=0)
    pad = 4
    y0, x0 = max(0, int(y0) - pad), max(0, int(x0) - pad)
    y1, x1 = min(height - 1, int(y1) + pad), min(width - 1, int(x1) + pad)
    return [Image.fromarray(lut[im[y0 : y1 + 1, x0 : x1 + 1]], "RGB") for im in sampled]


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
            spr = seq_imgs[step_idx]
            scale = 2 if (spr.width * 2 <= SPRITE_COL_W - 12 and spr.height * 2 <= CANVAS_H - 36) else 1
            spr_scaled = spr.resize((spr.width * scale, spr.height * scale), Image.NEAREST)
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
