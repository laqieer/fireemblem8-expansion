"""CLI entrypoint for deterministic MuzaiPixel missing-glyph CJK fallback packs (#655)."""

from __future__ import annotations

import argparse
from pathlib import Path
import sys

from .builder import (
    MUZAIPIXEL_FONT_SOURCE_PATH,
    MuzaiPixelError,
    _load_font_source_pin,
    bootstrap_muzaipixel,
    check_muzaipixel_assets,
    write_muzaipixel_packs,
)


def _root(value: str) -> Path:
    return Path(value).resolve()


def _cmd_bootstrap(args: argparse.Namespace) -> int:
    path, downloaded = bootstrap_muzaipixel(args.root, args.output)
    state = "downloaded" if downloaded else "cached"
    print(f"verified pinned MuzaiPixel.kbitx ({state}): {path}")
    return 0


def _cmd_generate(args: argparse.Namespace) -> int:
    pin = _load_font_source_pin(args.root)
    kbitx = args.kbitx if args.kbitx is not None else (args.root / pin["font"]["staging_path"])
    targets = tuple(args.targets) if args.targets else ("cjk", "grado")
    outputs = write_muzaipixel_packs(args.root, kbitx, targets=targets)
    print(
        f"generated deterministic MuzaiPixel fallback packs: "
        f"targets={','.join(targets)} files={len(outputs)}"
    )
    return 0


def _cmd_check(args: argparse.Namespace) -> int:
    targets = tuple(args.targets) if args.targets else ("cjk", "grado")
    verified = check_muzaipixel_assets(args.root, targets=targets)
    summary = ", ".join(
        f"{target}={doc['rom_budget']['total_override_glyphs']} glyphs "
        f"({doc['rom_budget']['payload_bytes']}B)"
        for target, doc in sorted(verified.items())
    )
    print(f"OK: verified MuzaiPixel missing-glyph packs ({summary})")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=_root, default=Path.cwd())
    sub = parser.add_subparsers(dest="command", required=True)

    boot = sub.add_parser("bootstrap", help="fetch hash-pinned MuzaiPixel.kbitx into build/tmp")
    boot.add_argument("--output", type=Path, default=None)
    boot.set_defaults(handler=_cmd_bootstrap)

    gen = sub.add_parser("generate", help="generate deterministic compact 2bpp override packs")
    gen.add_argument("--kbitx", type=Path, default=None)
    gen.add_argument(
        "--target",
        dest="targets",
        action="append",
        choices=("cjk", "grado"),
        help="target pack(s) to generate (default: both cjk and grado)",
    )
    gen.set_defaults(handler=_cmd_generate)

    chk = sub.add_parser("check", help="offline verification of committed MuzaiPixel packs")
    chk.add_argument(
        "--target",
        dest="targets",
        action="append",
        choices=("cjk", "grado"),
        help="target pack(s) to check (default: both cjk and grado)",
    )
    chk.set_defaults(handler=_cmd_check)
    for sp in (boot, gen, chk):
        sp.add_argument("--root", type=_root, default=argparse.SUPPRESS)
    return parser


def main(argv=None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return args.handler(args)
    except (MuzaiPixelError, OSError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
