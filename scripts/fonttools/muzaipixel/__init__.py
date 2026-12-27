"""Deterministic DWNfonts/MuzaiPixel missing-glyph CJK fallback builder and verifier (#655)."""

from .builder import (
    MUZAIPIXEL_FONT_SOURCE_PATH,
    MUZAIPIXEL_LICENSE_PATH,
    MuzaiGlyph,
    MuzaiPixelError,
    bootstrap_muzaipixel,
    build_muzaipixel_packs,
    check_muzaipixel_assets,
    decode_kbitx_bytes,
    default_muzaipixel_fallback_enabled,
    load_muzaipixel_override_blobs,
    render_muzaipixel_tile,
    write_muzaipixel_packs,
)

__all__ = [
    "MUZAIPIXEL_FONT_SOURCE_PATH",
    "MUZAIPIXEL_LICENSE_PATH",
    "MuzaiGlyph",
    "MuzaiPixelError",
    "bootstrap_muzaipixel",
    "build_muzaipixel_packs",
    "check_muzaipixel_assets",
    "decode_kbitx_bytes",
    "default_muzaipixel_fallback_enabled",
    "load_muzaipixel_override_blobs",
    "render_muzaipixel_tile",
    "write_muzaipixel_packs",
]
