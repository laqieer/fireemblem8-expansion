#!/usr/bin/env python3

import argparse
from pathlib import Path

import numpy as np
from PIL import Image


WIDTH = 240
HEIGHT = 160
TILE = 8
PALETTE_COLORS = 16


def _to_rgb555(rgb: np.ndarray) -> np.ndarray:
    """Snap uint8 RGB values to exact GBA 5-bit RGB555 channel levels (multiples of 8)."""
    return ((rgb.astype(np.int32) + 4).clip(0, 248) // 8 * 8).astype(np.uint8)


def _derive_strip(image: Image.Image, banks: int) -> Image.Image:
    result = Image.new("P", image.size)
    palette = [0] * (256 * 3)
    rows = HEIGHT // TILE
    for bank in range(banks):
        first = rows * bank // banks
        last = rows * (bank + 1) // banks
        strip = image.crop((0, first * TILE, WIDTH, last * TILE))
        indexed = strip.convert(
            "P", palette=Image.Palette.ADAPTIVE, colors=PALETTE_COLORS - 1,
            dither=Image.Dither.NONE
        )
        colors = indexed.getpalette() or [0] * 768
        palette[bank * 48 + 3:(bank + 1) * 48] = colors[:45]
        pixels = indexed.load()
        target = result.load()
        for y in range(last * TILE - first * TILE):
            for x in range(WIDTH):
                target[x, first * TILE + y] = bank * PALETTE_COLORS + pixels[x, y] + 1
    result.putpalette(palette)
    return result


def _fit_bank_palette(pixels_rgb: np.ndarray) -> np.ndarray:
    """Fit 15 deterministic GBA RGB555 colors for a set of (N, 3) uint8 pixels."""
    if len(pixels_rgb) == 0:
        return np.full((PALETTE_COLORS - 1, 3), 128, dtype=np.uint8)
    n = len(pixels_rgb)
    # Build a flat strip image so Pillow's deterministic median-cut quantizer selects <=15 colors.
    strip = Image.fromarray(pixels_rgb.reshape(1, n, 3), mode="RGB")
    q = strip.quantize(colors=PALETTE_COLORS - 1, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE)
    needed = (PALETTE_COLORS - 1) * 3
    raw_list = list(q.getpalette() or [])[:needed]
    if len(raw_list) < needed:
        pad_color = raw_list[-3:] if len(raw_list) >= 3 else [0, 0, 0]
        while len(raw_list) < needed:
            raw_list.extend(pad_color)
    raw_pal = np.array(raw_list[:needed], dtype=np.uint8).reshape(PALETTE_COLORS - 1, 3)
    return _to_rgb555(raw_pal)


def _derive_tile_cluster(image: Image.Image, banks: int) -> Image.Image:
    """Deterministic per-tile 6/8-bank GBA RGB555 palette clustering without horizontal strip seams."""
    arr = np.asarray(image, dtype=np.uint8)  # (160, 240, 3)
    ty_count = HEIGHT // TILE
    tx_count = WIDTH // TILE
    n_tiles = ty_count * tx_count
    tiles = arr.reshape(ty_count, TILE, tx_count, TILE, 3).transpose(0, 2, 1, 3, 4).reshape(n_tiles, TILE * TILE, 3)
    tiles_f = tiles.astype(np.float32)

    # Feature per tile: mean RGB + std RGB for deterministic farthest-point initialization.
    feats = np.concatenate([tiles_f.mean(axis=1), tiles_f.std(axis=1)], axis=1)
    centers = np.zeros((banks, feats.shape[1]), dtype=np.float32)
    # Start from the tile farthest from the global mean for deterministic seed-free init.
    global_mean = feats.mean(axis=0)
    first_idx = int(np.argmax(((feats - global_mean) ** 2).sum(axis=1)))
    centers[0] = feats[first_idx]
    min_d2 = ((feats - centers[0]) ** 2).sum(axis=1)
    for b in range(1, banks):
        next_idx = int(np.argmax(min_d2))
        centers[b] = feats[next_idx]
        d2 = ((feats - centers[b]) ** 2).sum(axis=1)
        min_d2 = np.minimum(min_d2, d2)

    # Initial k-means assignment on tile features.
    assign = np.zeros(n_tiles, dtype=np.int32)
    for _ in range(12):
        dists = ((feats[:, None, :] - centers[None, :, :]) ** 2).sum(axis=2)
        new_assign = np.argmin(dists, axis=1)
        if np.array_equal(new_assign, assign):
            break
        assign = new_assign
        for b in range(banks):
            mask = assign == b
            if np.any(mask):
                centers[b] = feats[mask].mean(axis=0)

    # Iterative palette-error refinement: fit 15 GBA RGB555 colors per bank, then reassign
    # every 8x8 tile to the bank with lowest perceptual RGB quantization error.
    weights = np.array([0.299, 0.587, 0.114], dtype=np.float32)
    bank_pals = np.zeros((banks, PALETTE_COLORS - 1, 3), dtype=np.uint8)
    for _ in range(6):
        for b in range(banks):
            mask = assign == b
            bank_pals[b] = _fit_bank_palette(tiles[mask].reshape(-1, 3))
        tile_err = np.empty((n_tiles, banks), dtype=np.float32)
        for b in range(banks):
            pal_f = bank_pals[b].astype(np.float32)  # (15, 3)
            # (n_tiles, 64, 1, 3) - (1, 1, 15, 3) -> weighted squared error per pixel
            diff = tiles_f[:, :, None, :] - pal_f[None, None, :, :]
            d2 = (diff * diff * weights[None, None, None, :]).sum(axis=3)
            tile_err[:, b] = d2.min(axis=2).sum(axis=1)
        new_assign = np.argmin(tile_err, axis=1)
        # Ensure every requested bank remains populated without emptying another single-tile bank.
        counts = np.bincount(new_assign, minlength=banks)
        for b in range(banks):
            if counts[b] == 0:
                donor_mask = counts[new_assign] > 1
                if not np.any(donor_mask):
                    break
                cur_err = np.where(donor_mask, tile_err[np.arange(n_tiles), new_assign], -1.0)
                worst_tile = int(np.argmax(cur_err))
                old_b = int(new_assign[worst_tile])
                new_assign[worst_tile] = b
                counts[old_b] -= 1
                counts[b] += 1
        if np.array_equal(new_assign, assign):
            break
        assign = new_assign

    # Final palette fit and pixel indexing (indices b*16 + 1 .. b*16 + 15; index b*16 + 0 reserved transparent).
    palette = [0] * (256 * 3)
    out_tiles = np.empty((n_tiles, TILE, TILE), dtype=np.uint8)
    for b in range(banks):
        mask = assign == b
        pal = _fit_bank_palette(tiles[mask].reshape(-1, 3))
        bank_pals[b] = pal
        palette[b * 48 + 3:(b + 1) * 48] = pal.reshape(-1).tolist()
        pal_f = pal.astype(np.float32)
        sub_tiles = tiles_f[mask]
        diff = sub_tiles[:, :, None, :] - pal_f[None, None, :, :]
        d2 = (diff * diff * weights[None, None, None, :]).sum(axis=3)
        best_idx = np.argmin(d2, axis=2).astype(np.uint8)  # 0..14
        out_tiles[mask] = (b * PALETTE_COLORS + best_idx + 1).reshape(-1, TILE, TILE)

    out_arr = out_tiles.reshape(ty_count, tx_count, TILE, TILE).transpose(0, 2, 1, 3).reshape(HEIGHT, WIDTH)
    result = Image.fromarray(out_arr, mode="P")
    result.putpalette(palette)
    return result


def derive(source: Path, output: Path, banks: int, mode: str = "strip") -> None:
    image = Image.open(source).convert("RGB")
    # Center-crop to exact 3:2 aspect ratio if needed before downscaling to 240x160.
    src_w, src_h = image.size
    target_ratio = WIDTH / HEIGHT
    src_ratio = src_w / src_h
    if abs(src_ratio - target_ratio) > 1e-3:
        if src_ratio > target_ratio:
            new_w = int(round(src_h * target_ratio))
            x0 = (src_w - new_w) // 2
            image = image.crop((x0, 0, x0 + new_w, src_h))
        else:
            new_h = int(round(src_w / target_ratio))
            y0 = (src_h - new_h) // 2
            image = image.crop((0, y0, src_w, y0 + new_h))
    image = image.resize((WIDTH, HEIGHT), Image.Resampling.LANCZOS)
    if mode == "tile-cluster":
        result = _derive_tile_cluster(image, banks)
    else:
        result = _derive_strip(image, banks)
    output.parent.mkdir(parents=True, exist_ok=True)
    result.save(output, optimize=True)


def split_cg(source: Path, prefix: Path) -> None:
    data = source.read_bytes()
    count = 10
    part_size = 0x800
    if len(data) > part_size * count:
        raise ValueError(f"{source}: {len(data)} bytes exceeds {part_size * count}")
    padded = data + bytes(part_size * count - len(data))
    for part in range(count):
        (prefix.parent / f"{prefix.name}_{part}.bin").write_bytes(
            padded[part * part_size:(part + 1) * part_size]
        )


def main() -> None:
    parser = argparse.ArgumentParser()
    subparsers = parser.add_subparsers(dest="command", required=True)
    derive_parser = subparsers.add_parser("derive")
    derive_parser.add_argument("source", type=Path)
    derive_parser.add_argument("output", type=Path)
    derive_parser.add_argument("--banks", required=True, type=int, choices=(6, 8))
    derive_parser.add_argument("--mode", default="strip", choices=("strip", "tile-cluster"))
    split_parser = subparsers.add_parser("split-cg")
    split_parser.add_argument("source", type=Path)
    split_parser.add_argument("prefix", type=Path)
    args = parser.parse_args()
    if args.command == "derive":
        derive(args.source, args.output, args.banks, mode=args.mode)
    else:
        split_cg(args.source, args.prefix)


if __name__ == "__main__":
    main()
