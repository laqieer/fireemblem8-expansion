"""Decode Bits'N'Picas MuzaiPixel.kbitx and emit GBA 16x16 2bpp missing-glyph override packs."""

from __future__ import annotations

import base64
from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path
import re
import struct
from typing import Any, Dict, Mapping, Sequence, Tuple
import urllib.request
import xml.etree.ElementTree as ET

from scripts.fonttools.cjk.inventory import LOCALES, STYLES, scalar_text
from scripts.fonttools.cjk.package import (
    CJK_MIDLINE_DASH_CODEPOINTS,
    _has_complete_inbounds_outline,
    _pack_engine_tile,
    compact_asset_filenames,
    is_inverted_system_in_talk_tile,
    is_inverted_talk_in_system_tile,
    is_misaligned_cjk_dash_tile,
    normalize_cjk_midline_dash,
    unpack_engine_tile,
)
from scripts.fonttools.cjk.resource_index import (
    ResourceIndexError,
    decode_index,
    json_bytes,
    read_index_bytes,
)

MUZAIPIXEL_FONT_SOURCE_PATH = Path("fonts/muzaipixel/font-source.json")
MUZAIPIXEL_LICENSE_PATH = Path("fonts/muzaipixel/licenses/MuzaiPixel-OFL-1.1.txt")
MUZAIPIXEL_CJK_ASSET_ROOT = Path("graphics/fonts/muzaipixel/cjk")
MUZAIPIXEL_GRADO_ASSET_ROOT = Path("graphics/fonts/muzaipixel/grado")
MAX_KBITX_BYTES = 8 * 1024 * 1024
MAX_GLYPH_DIM = 64


class MuzaiPixelError(ValueError):
    """Raised when a MuzaiPixel input, glyph, or generated fallback pack is invalid."""


@dataclass(frozen=True)
class MuzaiGlyph:
    scalar: int
    x: int
    y: int
    advance: int
    width: int
    height: int
    bitmap: bytes


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _load_font_source_pin(root: Path) -> Dict[str, Any]:
    pin_path = root / MUZAIPIXEL_FONT_SOURCE_PATH
    if not pin_path.is_file():
        raise MuzaiPixelError(f"{pin_path}: missing MuzaiPixel font-source pin")
    try:
        doc = json.loads(pin_path.read_text(encoding="utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise MuzaiPixelError(f"{pin_path}: invalid JSON: {exc}") from exc
    if doc.get("schema_version") != 1:
        raise MuzaiPixelError(f"{pin_path}: unsupported schema_version")
    font = doc.get("font")
    lic = doc.get("license")
    if not isinstance(font, dict) or not isinstance(lic, dict):
        raise MuzaiPixelError(f"{pin_path}: missing font or license object")
    lic_rel = lic.get("path")
    if lic_rel != MUZAIPIXEL_LICENSE_PATH.as_posix():
        raise MuzaiPixelError(f"{pin_path}: unexpected license path {lic_rel!r}")
    lic_path = root / lic_rel
    if not lic_path.is_file():
        raise MuzaiPixelError(f"{lic_path}: missing vendored OFL-1.1 license file")
    lic_bytes = lic_path.read_bytes()
    if len(lic_bytes) != lic.get("byte_count") or sha256_bytes(lic_bytes) != lic.get("sha256"):
        raise MuzaiPixelError(f"{lic_path}: license byte_count or SHA-256 drifted from pin")
    return doc


def bootstrap_muzaipixel(root: Path, output_path: Path | None = None) -> Tuple[Path, bool]:
    """Download the hash-pinned MuzaiPixel.kbitx into ignored build staging when absent."""
    doc = _load_font_source_pin(root)
    font = doc["font"]
    target = output_path if output_path is not None else (root / font["staging_path"])
    expected_sha = str(font["sha256"])
    expected_len = int(font["byte_length"])
    if target.is_file():
        existing = target.read_bytes()
        if len(existing) == expected_len and sha256_bytes(existing) == expected_sha:
            return target, False
    url = str(font["source_url"])
    if not url.startswith("https://raw.githubusercontent.com/DWNfonts/MuzaiPixel/"):
        raise MuzaiPixelError(f"refusing unpinned MuzaiPixel URL: {url!r}")
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "fireemblem8-expansion-muzaipixel-bootstrap/1"},
    )
    with urllib.request.urlopen(req, timeout=120) as resp:
        data = resp.read(expected_len + 1)
    if len(data) != expected_len:
        raise MuzaiPixelError(
            f"{url}: downloaded byte count {len(data)} != pinned {expected_len}"
        )
    if sha256_bytes(data) != expected_sha:
        raise MuzaiPixelError(f"{url}: downloaded SHA-256 does not match pin")
    target.parent.mkdir(parents=True, exist_ok=True)
    staging = target.with_name(target.name + ".download")
    try:
        staging.write_bytes(data)
        staging.replace(target)
    finally:
        staging.unlink(missing_ok=True)
    return target, True


def _read_varint(buf: bytes, index: int) -> Tuple[int, int]:
    value = 0
    steps = 0
    while True:
        if index >= len(buf):
            raise MuzaiPixelError("truncated varint in kbitx glyph data")
        byte = buf[index]
        index += 1
        steps += 1
        if steps > 4:
            raise MuzaiPixelError("oversized varint in kbitx glyph data")
        value = (value << 7) | (byte & 0x7F)
        if not (byte & 0x80):
            return value, index


def _decode_kbitx_bitmap(d_attr: str) -> Tuple[int, int, bytes]:
    if not d_attr or any(ch.isspace() for ch in d_attr):
        raise MuzaiPixelError("invalid base64 kbitx glyph data")
    padded = d_attr + ("=" * ((4 - len(d_attr) % 4) % 4))
    try:
        raw = base64.b64decode(padded, validate=True)
    except ValueError as exc:
        raise MuzaiPixelError(f"invalid base64 in kbitx glyph data: {exc}") from exc
    height, idx = _read_varint(raw, 0)
    width, idx = _read_varint(raw, idx)
    if height > MAX_GLYPH_DIM or width > MAX_GLYPH_DIM:
        raise MuzaiPixelError(f"kbitx glyph dimensions {width}x{height} exceed {MAX_GLYPH_DIM}")
    expected = height * width
    out = bytearray()
    while idx < len(raw):
        op = raw[idx]
        idx += 1
        mode = op >> 5
        cnt = op & 0x1F
        if mode == 0:
            out.extend(b"\x00" * cnt)
        elif mode == 1:
            out.extend(b"\x00" * (cnt * 32))
        elif mode == 2:
            out.extend(b"\xff" * cnt)
        elif mode == 3:
            out.extend(b"\xff" * (cnt * 32))
        elif mode in (4, 5):
            if idx >= len(raw):
                raise MuzaiPixelError("truncated repeat opcode in kbitx glyph data")
            val = raw[idx]
            idx += 1
            reps = cnt if mode == 4 else cnt * 32
            out.extend(bytes((val,)) * reps)
        else:
            lit_len = cnt if mode == 6 else cnt * 32
            if idx + lit_len > len(raw):
                raise MuzaiPixelError("truncated literal run in kbitx glyph data")
            out.extend(raw[idx : idx + lit_len])
            idx += lit_len
        if len(out) > expected:
            raise MuzaiPixelError("kbitx RLE output exceeds declared width*height")
    if len(out) != expected:
        raise MuzaiPixelError(f"kbitx RLE output length {len(out)} != {width}*{height}")
    if any(b not in (0, 0xFF) for b in out):
        raise MuzaiPixelError("kbitx bitmap contains non-1bpp alpha values")
    return width, height, bytes(out)


def decode_kbitx_bytes(
    data: bytes,
    *,
    expected_sha256: str | None = None,
    expected_byte_length: int | None = None,
) -> Tuple[Dict[int, MuzaiGlyph], Dict[str, Any]]:
    """Parse a Bits'N'Picas .kbitx XML bitmap font using Python stdlib only."""
    if not data or len(data) > MAX_KBITX_BYTES:
        raise MuzaiPixelError(f"kbitx byte length {len(data)} is outside (0, {MAX_KBITX_BYTES}]")
    if expected_byte_length is not None and len(data) != expected_byte_length:
        raise MuzaiPixelError(
            f"kbitx byte length {len(data)} != expected {expected_byte_length}"
        )
    if expected_sha256 is not None and sha256_bytes(data) != expected_sha256:
        raise MuzaiPixelError("kbitx SHA-256 does not match pinned font-source.json")
    if b"<!ENTITY" in data.upper():
        raise MuzaiPixelError("XML entity declarations are forbidden in kbitx input")
    try:
        root = ET.fromstring(data.decode("utf-8"))
    except (UnicodeDecodeError, ET.ParseError) as exc:
        raise MuzaiPixelError(f"invalid kbitx XML: {exc}") from exc
    if root.tag != "kbits":
        raise MuzaiPixelError(f"unexpected kbitx root element {root.tag!r}")

    props: Dict[str, str] = {}
    names: Dict[str, str] = {}
    glyphs: Dict[int, MuzaiGlyph] = {}
    for elem in root:
        if elem.tag == "prop":
            pid = elem.attrib.get("id", "")
            props[pid] = elem.attrib.get("value", "")
        elif elem.tag == "name":
            nid = elem.attrib.get("id", "")
            names[nid] = elem.attrib.get("value", "")
        elif elem.tag == "g" and "u" in elem.attrib:
            try:
                cp = int(elem.attrib["u"], 10)
                gx = int(elem.attrib.get("x", "0"), 10)
                gy = int(elem.attrib.get("y", "0"), 10)
                gw = int(elem.attrib.get("w", "0"), 10)
            except ValueError as exc:
                raise MuzaiPixelError(f"non-integer kbitx glyph attribute: {exc}") from exc
            if cp < 0 or cp > 0x10FFFF or (0xD800 <= cp <= 0xDFFF):
                raise MuzaiPixelError(f"invalid Unicode scalar {cp} in kbitx")
            if cp in glyphs:
                raise MuzaiPixelError(f"duplicate Unicode scalar {scalar_text(cp)} in kbitx")
            bw, bh, bm = _decode_kbitx_bitmap(elem.attrib.get("d", ""))
            glyphs[cp] = MuzaiGlyph(
                scalar=cp,
                x=gx,
                y=gy,
                advance=gw,
                width=bw,
                height=bh,
                bitmap=bm,
            )

    if props.get("emAscent") != "10" or props.get("emDescent") != "2":
        raise MuzaiPixelError(
            f"unexpected MuzaiPixel em metrics: emAscent={props.get('emAscent')!r}, "
            f"emDescent={props.get('emDescent')!r}"
        )
    meta = {
        "em_ascent": 10,
        "em_descent": 2,
        "family": names.get("1", ""),
        "version": names.get("5", ""),
        "copyright": names.get("0", ""),
        "glyph_count": len(glyphs),
    }
    return glyphs, meta


def render_muzaipixel_tile(
    glyph: MuzaiGlyph,
    *,
    locale: str,
    runtime_style: str,
) -> Tuple[int, bytes]:
    """Convert one MuzaiPixel 1bpp glyph into an authentic GBA 16x16 2bpp tile and advance width.

    - ``system`` (``Pal_Text``): foreground stroke = 2, 4-connected dark outline = 3,
      aligned to native FE8J/FE8CN System baseline (``top = 13 - y``, ``left = 1 + x``)
      with every stroke pixel strictly inside ``1..14`` so the 1px dark outline is never
      clipped at any tile edge.
    - ``talk`` (``Pal_TalkText``): dark charcoal stroke = 3, 1px right drop-shadow = 2,
      aligned to native FE8J Talk kana/digit baseline (``top = 14 - y`` -> rows ``4..14``)
      for ``ja`` and native FE8CN 12px Talk baseline (``top = 12 - y`` -> rows ``2..12``)
      for ``zh-Hans``, with ``cc <= 14`` so the right shadow is never clipped.
    """
    if locale not in LOCALES:
        raise MuzaiPixelError(f"unsupported locale {locale!r}")
    if runtime_style not in STYLES:
        raise MuzaiPixelError(f"unsupported runtime_style {runtime_style!r}")

    tile = bytearray(256)
    fg_coords = []
    if runtime_style == "system":
        top = 13 - glyph.y
        left = 1 + glyph.x
        for r in range(glyph.height):
            for c in range(glyph.width):
                if not glyph.bitmap[r * glyph.width + c]:
                    continue
                rr = top + r
                cc = left + c
                if not (1 <= rr <= 14 and 1 <= cc <= 14):
                    raise MuzaiPixelError(
                        f"{locale}.{runtime_style} {scalar_text(glyph.scalar)}: "
                        f"stroke pixel ({cc}, {rr}) would clip 4-connected outline"
                    )
                tile[rr * 16 + cc] = 2
                fg_coords.append((rr, cc))
        if not fg_coords:
            raise MuzaiPixelError(
                f"{locale}.{runtime_style} {scalar_text(glyph.scalar)}: blank MuzaiPixel glyph"
            )
        for rr, cc in fg_coords:
            for nr, nc in ((rr - 1, cc), (rr + 1, cc), (rr, cc - 1), (rr, cc + 1)):
                if tile[nr * 16 + nc] == 0:
                    tile[nr * 16 + nc] = 3
        max_col = max(c for r in range(16) for c in range(16) if tile[r * 16 + c])
        advance_width = max(glyph.advance + 1, max_col + 1)
    else:
        top = (14 - glyph.y) if locale == "ja" else (12 - glyph.y)
        left = glyph.x
        for r in range(glyph.height):
            for c in range(glyph.width):
                if not glyph.bitmap[r * glyph.width + c]:
                    continue
                rr = top + r
                cc = left + c
                if not (0 <= rr <= 15 and 0 <= cc <= 14):
                    raise MuzaiPixelError(
                        f"{locale}.{runtime_style} {scalar_text(glyph.scalar)}: "
                        f"stroke pixel ({cc}, {rr}) exceeds 16x16 Talk bounds"
                    )
                tile[rr * 16 + cc] = 3
                fg_coords.append((rr, cc))
        if not fg_coords:
            raise MuzaiPixelError(
                f"{locale}.{runtime_style} {scalar_text(glyph.scalar)}: blank MuzaiPixel glyph"
            )
        for rr, cc in fg_coords:
            if tile[rr * 16 + cc + 1] == 0:
                tile[rr * 16 + cc + 1] = 2
        max_col = max(c for r in range(16) for c in range(16) if tile[r * 16 + c])
        pad = 1 if locale == "ja" else 0
        advance_width = max(glyph.advance + pad, max_col + 1)

    if not 1 <= advance_width <= 16:
        raise MuzaiPixelError(
            f"{locale}.{runtime_style} {scalar_text(glyph.scalar)}: "
            f"invalid advance width {advance_width} outside 1..16"
        )

    packed = _pack_engine_tile(bytes(tile))
    if glyph.scalar in CJK_MIDLINE_DASH_CODEPOINTS:
        packed = normalize_cjk_midline_dash(glyph.scalar, packed, family=runtime_style)
    indices = unpack_engine_tile(packed)
    if runtime_style == "system":
        if is_inverted_talk_in_system_tile(indices) or not _has_complete_inbounds_outline(indices):
            raise MuzaiPixelError(
                f"{locale}.{runtime_style} {scalar_text(glyph.scalar)}: "
                "generated System tile violates 2bpp foreground/outline contract"
            )
    else:
        if is_inverted_system_in_talk_tile(indices):
            raise MuzaiPixelError(
                f"{locale}.{runtime_style} {scalar_text(glyph.scalar)}: "
                "generated Talk tile violates 2bpp stroke/shadow contract"
            )
    if is_misaligned_cjk_dash_tile(glyph.scalar, packed, family=runtime_style):
        raise MuzaiPixelError(
            f"{locale}.{runtime_style} {scalar_text(glyph.scalar)}: "
            "generated dash tile is misaligned"
        )
    return advance_width, packed


def _parse_scalar_str(value: object) -> int:
    if not isinstance(value, str) or not value.startswith("U+") or len(value) < 6:
        raise MuzaiPixelError(f"invalid scalar string {value!r}")
    try:
        return int(value[2:], 16)
    except ValueError as exc:
        raise MuzaiPixelError(f"invalid scalar hex {value!r}") from exc


def _expected_missing_scalars(
    root: Path,
    *,
    target: str,
) -> Tuple[Dict[str, Tuple[int, ...]], Dict[str, Any]]:
    if target == "cjk":
        corpora_dir = root / "fonts/cjk/corpora"
        fehrr_rel = Path("fonts/cjk/fehrr-sources.json")
        fb_corpora_dir = None
    elif target == "grado":
        corpora_dir = root / "examples/restoration-of-grado/fonts/corpora"
        fehrr_rel = Path("examples/restoration-of-grado/fonts/fehrr-sources.json")
        fb_corpora_dir = root / "examples/restoration-of-grado/fonts/fallback-corpora"
    else:
        raise MuzaiPixelError(f"unsupported target {target!r}")

    fehrr_path = root / fehrr_rel
    if not fehrr_path.is_file():
        raise MuzaiPixelError(f"{fehrr_path}: missing FEHRR lock")
    fehrr_raw = read_index_bytes(fehrr_path)
    try:
        fehrr_doc = decode_index(fehrr_raw)
    except ResourceIndexError as exc:
        raise MuzaiPixelError(f"{fehrr_path}: invalid FEHRR lock: {exc}") from exc

    missing_by_prefix: Dict[str, Tuple[int, ...]] = {}
    corpus_hashes: Dict[str, Dict[str, str]] = {}
    for loc in LOCALES:
        for style in STYLES:
            prefix = f"{loc}.{style}"
            c_path = corpora_dir / f"{prefix}.txt"
            if not c_path.is_file():
                raise MuzaiPixelError(f"{c_path}: missing corpus file")
            c_raw = c_path.read_bytes()
            c_scalars = tuple(ord(ch) for ch in c_raw.decode("utf-8"))
            if c_scalars != tuple(sorted(set(c_scalars))):
                raise MuzaiPixelError(f"{c_path}: corpus scalars are not sorted and unique")
            lock_asset = fehrr_doc.get("assets", {}).get(prefix)
            if not isinstance(lock_asset, dict):
                raise MuzaiPixelError(f"{fehrr_path}: missing lock asset {prefix}")
            fehrr_scalars = {
                _parse_scalar_str(row.get("scalar"))
                for row in lock_asset.get("glyphs", ())
                if isinstance(row, dict)
            }
            if not fehrr_scalars <= set(c_scalars):
                raise MuzaiPixelError(f"{prefix}: FEHRR scalars are not a subset of corpus")
            missing = tuple(sorted(set(c_scalars) - fehrr_scalars))
            if fb_corpora_dir is not None:
                fb_path = fb_corpora_dir / f"{prefix}.txt"
                fb_scalars = (
                    tuple(ord(ch) for ch in fb_path.read_text(encoding="utf-8"))
                    if fb_path.is_file()
                    else ()
                )
                if fb_scalars != missing:
                    raise MuzaiPixelError(
                        f"{prefix}: fallback-corpora scalars do not match corpus - FEHRR"
                    )
            missing_by_prefix[prefix] = missing
            corpus_hashes[prefix] = {
                "path": c_path.relative_to(root).as_posix(),
                "sha256": sha256_bytes(c_raw),
            }

    provenance = {
        "corpora": corpus_hashes,
        "fehrr_priority": {
            "path": fehrr_rel.as_posix(),
            "sha256": sha256_bytes(fehrr_raw),
        },
    }
    return missing_by_prefix, provenance


_SLOT_SPECS: Mapping[Tuple[str, str], Tuple[str, str, str, str]] = {
    ("ja", "system"): ("JaSystem", "ja.system", "0x02u", "ja_system"),
    ("ja", "talk"): ("JaTalk", "ja.talk", "0x02u", "ja_talk"),
    ("zh-Hans", "system"): ("ZhHansSystem", "zh_hans.system", "0x04u", "zh_hans_system"),
    ("zh-Hans", "talk"): ("ZhHansTalk", "zh_hans.talk", "0x04u", "zh_hans_talk"),
}
_C_ARRAY_RE = re.compile(
    r"const\s+u8\s+gLocalizedFont(JaSystem|JaTalk|ZhHansSystem|ZhHansTalk)"
    r"Muzai(Codepoints|Widths|Bitmaps)\[\]\s+"
    r'SECTION\("([^"]+)"\)\s+__attribute__\(\(aligned\(4\)\)\)\s*=\s*\{([^{}]*)\};',
    re.S,
)
_C_COUNT_DECL_RE = re.compile(
    r"const\s+u32\s+gLocalizedFont([A-Za-z0-9_]+)MuzaiGlyphCount\s*=\s*([^;]+);",
    re.S,
)
_CONFIG_MK_ASSIGN_RE = re.compile(
    r"^EXPANSION_MUZAIPIXEL_FALLBACK\s*(\?=|::=|:?=)\s*(.*)$"
)
_GNUMAKEFILE_SRC_RE = re.compile(
    r"^AUTOTOOLS_SOURCE_DIR\s*:?=\s*(.+)$"
)
_HEX_BYTE_RE = re.compile(r"0x([0-9A-Fa-f]{2})u")


def _format_c_byte_lines(data: bytes, *, per_line: int = 16) -> list[str]:
    lines = []
    for off in range(0, len(data), per_line):
        chunk = data[off : off + per_line]
        lines.append("    " + ", ".join(f"0x{b:02X}u" for b in chunk) + ",")
    return lines


def _parse_c_override_arrays(header_text: str, header_path: Path) -> Dict[Tuple[str, str], bytes]:
    parsed: Dict[Tuple[str, str], bytes] = {}
    for match in _C_ARRAY_RE.finditer(header_text):
        stem, kind, _sec, body = match.groups()
        key = (stem, kind)
        if key in parsed:
            raise MuzaiPixelError(f"{header_path}: duplicate C array for {stem} {kind}")
        tokens = [tok.strip() for tok in body.replace("\n", " ").split(",") if tok.strip()]
        raw = bytearray()
        for tok in tokens:
            m = _HEX_BYTE_RE.fullmatch(tok)
            if m is None:
                raise MuzaiPixelError(f"{header_path}: invalid byte literal {tok!r} in {stem} {kind}")
            raw.append(int(m.group(1), 16))
        parsed[key] = bytes(raw)
    return parsed


def _parse_c_override_counts(
    header_text: str,
    header_path: Path,
    parsed_arrays: Mapping[Tuple[str, str], bytes],
) -> Dict[str, int]:
    valid_stems = {spec[0] for spec in _SLOT_SPECS.values()}
    counts: Dict[str, int] = {}
    for match in _C_COUNT_DECL_RE.finditer(header_text):
        stem, expr_raw = match.groups()
        if stem not in valid_stems:
            raise MuzaiPixelError(
                f"{header_path}: unexpected MuzaiGlyphCount stem {stem!r}"
            )
        if stem in counts:
            raise MuzaiPixelError(
                f"{header_path}: duplicate MuzaiGlyphCount declaration for {stem}"
            )
        expr = " ".join(expr_raw.split())
        expected_sizeof = (
            f"sizeof(gLocalizedFont{stem}MuzaiWidths) "
            f"/ sizeof(gLocalizedFont{stem}MuzaiWidths[0])"
        )
        if expr == expected_sizeof:
            w_bytes = parsed_arrays.get((stem, "Widths"))
            if w_bytes is None:
                raise MuzaiPixelError(
                    f"{header_path}: {stem}MuzaiGlyphCount references missing {stem}MuzaiWidths"
                )
            counts[stem] = len(w_bytes)
        else:
            lit = expr.rstrip("uU")
            try:
                val = int(lit, 0)
            except ValueError as exc:
                raise MuzaiPixelError(
                    f"{header_path}: invalid {stem}MuzaiGlyphCount initializer {expr!r}"
                ) from exc
            if val < 0:
                raise MuzaiPixelError(
                    f"{header_path}: negative {stem}MuzaiGlyphCount initializer {expr!r}"
                )
            counts[stem] = val
    if header_text.count("MuzaiGlyphCount") != len(counts):
        raise MuzaiPixelError(
            f"{header_path}: unparsed or malformed MuzaiGlyphCount token"
        )
    return counts


def _render_override_header(
    target: str,
    slot_blobs: Mapping[str, Tuple[bytes, bytes, bytes] | None],
) -> bytes:
    guard = f"GUARD_MUZAIPIXEL_OVERRIDES_{target.upper()}_H"
    h_lines = [
        f"#ifndef {guard}",
        f"#define {guard}",
        "",
        "/* Auto-generated by scripts.fonttools.muzaipixel -- do not hand-edit. */",
    ]
    for loc in LOCALES:
        for style in STYLES:
            prefix = f"{loc}.{style}"
            triple = slot_blobs.get(prefix)
            if triple is None:
                continue
            cp_bytes, w_bytes, bm_bytes = triple
            stem, sec_mid, mask_hex, tag_mid = _SLOT_SPECS[(loc, style)]
            h_lines.extend([
                "",
                f"#if (FE8_EXPANSION_ENABLED_LOCALE_MASK & {mask_hex}) != 0",
                "",
                f"const u8 gLocalizedFont{stem}MuzaiCodepoints[]",
                f'    SECTION(".locale_data.font.{sec_mid}.muzaipixel.codepoints") __attribute__((aligned(4))) =',
                "{",
                *_format_c_byte_lines(cp_bytes),
                "};",
                f"const u8 gLocalizedFont{stem}MuzaiWidths[]",
                f'    SECTION(".locale_data.font.{sec_mid}.muzaipixel.widths") __attribute__((aligned(4))) =',
                "{",
                *_format_c_byte_lines(w_bytes),
                "};",
                f"const u8 gLocalizedFont{stem}MuzaiBitmaps[]",
                f'    SECTION(".locale_data.font.{sec_mid}.muzaipixel.bitmaps") __attribute__((aligned(4))) =',
                "{",
                *_format_c_byte_lines(bm_bytes),
                "};",
                "",
                "LOCALIZED_FONT_DATA_STATIC_ASSERT(",
                f"    sizeof(gLocalizedFont{stem}MuzaiCodepoints)",
                f"        == sizeof(gLocalizedFont{stem}MuzaiWidths) * sizeof(u32),",
                f"    {tag_mid}_muzai_codepoint_count);",
                "LOCALIZED_FONT_DATA_STATIC_ASSERT(",
                f"    sizeof(gLocalizedFont{stem}MuzaiBitmaps)",
                f"        == sizeof(gLocalizedFont{stem}MuzaiWidths) * LOCALIZED_FONT_BITMAP_STRIDE,",
                f"    {tag_mid}_muzai_bitmap_count);",
                f"const u32 gLocalizedFont{stem}MuzaiGlyphCount =",
                f"    sizeof(gLocalizedFont{stem}MuzaiWidths)",
                f"        / sizeof(gLocalizedFont{stem}MuzaiWidths[0]);",
                "",
                "#endif",
            ])
    h_lines.extend(["", f"#endif /* {guard} */", ""])
    return "\n".join(h_lines).encode("utf-8")


def _parse_make_muzaipixel_flag(path: Path, *, current: str | None = None) -> str | None:
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.split("#", 1)[0].strip()
        if not line:
            continue
        m = _CONFIG_MK_ASSIGN_RE.match(line)
        if m is None:
            continue
        op, rhs = m.group(1), m.group(2).strip()
        if op == "?=" and current is not None:
            continue
        if rhs not in ("0", "1"):
            raise MuzaiPixelError(
                f"{path}: EXPANSION_MUZAIPIXEL_FALLBACK must be 0 or 1 (got {rhs!r})"
            )
        current = rhs
    return current


def _discover_autotools_config_mk(root: Path | None) -> Path | None:
    resolved_root = Path(root).resolve() if root is not None else None
    if "AUTOTOOLS_CONFIG_MK" in os.environ:
        ac_raw = os.environ["AUTOTOOLS_CONFIG_MK"].strip()
        if not ac_raw:
            return None
        cand = Path(ac_raw)
        if not cand.is_absolute() and resolved_root is not None:
            cand = resolved_root / cand
        return cand if cand.is_file() else None
    if "AUTOTOOLS_BUILD_DIR" in os.environ:
        bd_raw = os.environ["AUTOTOOLS_BUILD_DIR"].strip()
        if bd_raw:
            bd = Path(bd_raw)
            if not bd.is_absolute() and resolved_root is not None:
                bd = resolved_root / bd
            cand = bd / "config.autotools.mk"
            if cand.is_file():
                return cand
    try:
        cwd = Path.cwd().resolve()
    except OSError:
        cwd = None
    if cwd is not None:
        for d in (cwd, *cwd.parents):
            ac_cand = d / "config.autotools.mk"
            gnumk = d / "GNUmakefile"
            if not (ac_cand.is_file() and gnumk.is_file()):
                continue
            if resolved_root is None:
                return ac_cand
            for raw_line in gnumk.read_text(encoding="utf-8").splitlines():
                line = raw_line.split("#", 1)[0].strip()
                m = _GNUMAKEFILE_SRC_RE.match(line)
                if m is not None:
                    src_dir = Path(m.group(1).strip().strip('"')).resolve()
                    if src_dir == resolved_root:
                        return ac_cand
                    break
    if resolved_root is not None:
        in_tree = resolved_root / "config.autotools.mk"
        if in_tree.is_file():
            return in_tree
    return None


def default_muzaipixel_fallback_enabled(root: Path | None = None) -> bool:
    """Resolve active EXPANSION_MUZAIPIXEL_FALLBACK (env > config.autotools.mk > config.mk > True)."""
    env_val = os.environ.get("EXPANSION_MUZAIPIXEL_FALLBACK")
    if env_val is not None and env_val != "":
        raw = env_val.strip()
        if raw not in ("0", "1"):
            raise MuzaiPixelError(
                f"EXPANSION_MUZAIPIXEL_FALLBACK must be 0 or 1 (got {env_val!r})"
            )
        return raw == "1"
    resolved: str | None = None
    ac_path = _discover_autotools_config_mk(root)
    if ac_path is not None:
        resolved = _parse_make_muzaipixel_flag(ac_path, current=resolved)
    if root is not None:
        cfg = Path(root) / "config.mk"
        if cfg.is_file():
            resolved = _parse_make_muzaipixel_flag(cfg, current=resolved)
    if resolved is not None:
        return resolved == "1"
    return True


def load_muzaipixel_override_blobs(
    root: Path,
    *,
    target: str,
) -> Dict[str, Tuple[bytes, bytes, bytes]]:
    """Load committed (codepoints_u32le, widths_u8, bitmaps_2bpp) per slot if present."""
    if target == "cjk":
        asset_root = MUZAIPIXEL_CJK_ASSET_ROOT
    elif target == "grado":
        asset_root = MUZAIPIXEL_GRADO_ASSET_ROOT
    else:
        raise MuzaiPixelError(f"unsupported target {target!r}")
    header_path = Path(root) / asset_root / "muzaipixel_overrides.h"
    if not header_path.is_file():
        return {}
    header_text = header_path.read_text(encoding="utf-8")
    parsed_arrays = _parse_c_override_arrays(header_text, header_path)
    parsed_counts = _parse_c_override_counts(header_text, header_path, parsed_arrays)
    result: Dict[str, Tuple[bytes, bytes, bytes]] = {}
    for (loc, style), (stem, *_rest) in _SLOT_SPECS.items():
        has_any = any(
            (stem, kind) in parsed_arrays for kind in ("Codepoints", "Widths", "Bitmaps")
        ) or (stem in parsed_counts)
        if not has_any:
            continue
        for kind in ("Codepoints", "Widths", "Bitmaps"):
            if (stem, kind) not in parsed_arrays:
                raise MuzaiPixelError(f"{header_path}: missing {stem}Muzai{kind}")
        if stem not in parsed_counts:
            raise MuzaiPixelError(f"{header_path}: missing {stem}MuzaiGlyphCount")
        cp_raw = parsed_arrays[(stem, "Codepoints")]
        w_raw = parsed_arrays[(stem, "Widths")]
        bm_raw = parsed_arrays[(stem, "Bitmaps")]
        cnt = parsed_counts[stem]
        if cnt <= 0 or len(w_raw) != cnt or len(cp_raw) != cnt * 4 or len(bm_raw) != cnt * 64:
            raise MuzaiPixelError(
                f"{header_path}: {stem}MuzaiGlyphCount={cnt} disagrees with array sizes"
            )
        result[f"{loc}.{style}"] = (cp_raw, w_raw, bm_raw)
    return result


def _build_single_target(
    root: Path,
    *,
    target: str,
    pin_doc: Mapping[str, Any],
    glyphs: Mapping[int, MuzaiGlyph],
) -> Dict[str, bytes]:
    asset_root = MUZAIPIXEL_CJK_ASSET_ROOT if target == "cjk" else MUZAIPIXEL_GRADO_ASSET_ROOT
    header_rel = (asset_root / "muzaipixel_overrides.h").as_posix()
    missing_by_prefix, provenance = _expected_missing_scalars(root, target=target)
    pin_bytes = (root / MUZAIPIXEL_FONT_SOURCE_PATH).read_bytes()
    lic_bytes = (root / MUZAIPIXEL_LICENSE_PATH).read_bytes()

    outputs: Dict[str, bytes] = {}
    asset_records: Dict[str, Any] = {}
    slot_blobs: Dict[str, Tuple[bytes, bytes, bytes] | None] = {}
    total_payload = 0
    total_aligned = 0
    total_glyphs = 0

    for loc in LOCALES:
        for style in STYLES:
            prefix = f"{loc}.{style}"
            stem = _SLOT_SPECS[(loc, style)][0]
            scalars = missing_by_prefix[prefix]
            total_glyphs += len(scalars)
            if not scalars:
                slot_blobs[prefix] = None
                asset_records[prefix] = {
                    "bitmap": None,
                    "codepoints": None,
                    "glyph_count": 0,
                    "glyphs": [],
                    "locale": loc,
                    "runtime_style": style,
                    "widths": None,
                }
                continue

            cp_buf = bytearray()
            w_buf = bytearray()
            bm_buf = bytearray()
            glyph_rows = []
            for sc in scalars:
                if sc not in glyphs:
                    raise MuzaiPixelError(
                        f"{target}:{prefix}: {scalar_text(sc)} ({chr(sc)}) is absent from MuzaiPixel.kbitx"
                    )
                width, packed = render_muzaipixel_tile(
                    glyphs[sc], locale=loc, runtime_style=style
                )
                cp_buf.extend(struct.pack("<I", sc))
                w_buf.append(width)
                bm_buf.extend(packed)
                glyph_rows.append(
                    {
                        "packed_sha256": sha256_bytes(packed),
                        "scalar": scalar_text(sc),
                        "width": width,
                    }
                )

            cp_bytes = bytes(cp_buf)
            w_bytes = bytes(w_buf)
            bm_bytes = bytes(bm_buf)
            slot_blobs[prefix] = (cp_bytes, w_bytes, bm_bytes)
            for blob in (cp_bytes, w_bytes, bm_bytes):
                total_payload += len(blob)
                total_aligned += (len(blob) + 3) & ~3

            asset_records[prefix] = {
                "bitmap": {
                    "byte_count": len(bm_bytes),
                    "format": "16x16 row-major 2bpp, four pixels per byte, low-bit-first",
                    "header_path": header_rel,
                    "sha256": sha256_bytes(bm_bytes),
                    "stride_bytes": 64,
                    "symbol": f"gLocalizedFont{stem}MuzaiBitmaps",
                },
                "codepoints": {
                    "byte_count": len(cp_bytes),
                    "format": "sorted unique little-endian uint32 Unicode scalars",
                    "header_path": header_rel,
                    "sha256": sha256_bytes(cp_bytes),
                    "symbol": f"gLocalizedFont{stem}MuzaiCodepoints",
                },
                "glyph_count": len(scalars),
                "glyphs": glyph_rows,
                "locale": loc,
                "runtime_style": style,
                "widths": {
                    "byte_count": len(w_bytes),
                    "format": "one unsigned byte per glyph; valid range 1..16",
                    "header_path": header_rel,
                    "sha256": sha256_bytes(w_bytes),
                    "symbol": f"gLocalizedFont{stem}MuzaiWidths",
                },
            }

    header_bytes = _render_override_header(target, slot_blobs)
    outputs[header_rel] = header_bytes

    manifest = {
        "assets": asset_records,
        "contract": {
            "feature_gate": "EXPANSION_MUZAIPIXEL_FALLBACK",
            "header": {
                "byte_count": len(header_bytes),
                "path": header_rel,
                "sha256": sha256_bytes(header_bytes),
            },
            "policy": (
                "override strictly FEHRR-missing CJK scalars when "
                "FE8_EXPANSION_MUZAIPIXEL_FALLBACK == 1; retain FEBuilderGBA "
                "fallback baseline when 0; never override FEHRR-backed glyphs"
            ),
            "target": target,
        },
        "kind": "fe8-muzaipixel-missing-glyph-overrides",
        "rom_budget": {
            "bytes_per_glyph": 69,
            "four_byte_aligned_blob_bytes": total_aligned,
            "payload_bytes": total_payload,
            "total_override_glyphs": total_glyphs,
        },
        "schema_version": 1,
        "sources": {
            **provenance,
            "font_source": {
                "commit": pin_doc["font"]["commit"],
                "kbitx_sha256": pin_doc["font"]["sha256"],
                "path": MUZAIPIXEL_FONT_SOURCE_PATH.as_posix(),
                "sha256": sha256_bytes(pin_bytes),
            },
            "license": {
                "license_id": "OFL-1.1",
                "path": MUZAIPIXEL_LICENSE_PATH.as_posix(),
                "sha256": sha256_bytes(lic_bytes),
            },
        },
    }
    outputs[(asset_root / "manifest.json").as_posix()] = json_bytes(manifest)
    return outputs


def build_muzaipixel_packs(
    root: Path,
    kbitx_path: Path,
    *,
    targets: Sequence[str] = ("cjk", "grado"),
    verify_source_pin: bool = True,
) -> Dict[str, bytes]:
    root = Path(root).resolve()
    pin_doc = _load_font_source_pin(root)
    if not kbitx_path.is_file():
        raise MuzaiPixelError(
            f"{kbitx_path}: missing MuzaiPixel.kbitx (run 'python3 -m scripts.fonttools.muzaipixel bootstrap')"
        )
    raw = kbitx_path.read_bytes()
    glyphs, _ = decode_kbitx_bytes(
        raw,
        expected_sha256=str(pin_doc["font"]["sha256"]) if verify_source_pin else None,
        expected_byte_length=int(pin_doc["font"]["byte_length"]) if verify_source_pin else None,
    )
    outputs: Dict[str, bytes] = {}
    for target in targets:
        outputs.update(_build_single_target(root, target=target, pin_doc=pin_doc, glyphs=glyphs))
    return outputs


def write_muzaipixel_packs(
    root: Path,
    kbitx_path: Path,
    *,
    targets: Sequence[str] = ("cjk", "grado"),
    verify_source_pin: bool = True,
) -> Dict[str, bytes]:
    root = Path(root).resolve()
    first = build_muzaipixel_packs(
        root, kbitx_path, targets=targets, verify_source_pin=verify_source_pin
    )
    second = build_muzaipixel_packs(
        root, kbitx_path, targets=targets, verify_source_pin=verify_source_pin
    )
    if first != second:
        raise MuzaiPixelError("MuzaiPixel fallback pack generation is not deterministic")
    for target in targets:
        asset_dir = root / (
            MUZAIPIXEL_CJK_ASSET_ROOT if target == "cjk" else MUZAIPIXEL_GRADO_ASSET_ROOT
        )
        if asset_dir.is_dir():
            for existing in sorted(asset_dir.iterdir()):
                if existing.is_file() and existing.relative_to(root).as_posix() not in first:
                    existing.unlink()
    for rel, content in first.items():
        dest = root / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(content)
    check_muzaipixel_assets(root, targets=targets)
    return first


def check_muzaipixel_assets(
    root: Path,
    *,
    targets: Sequence[str] = ("cjk", "grado"),
) -> Dict[str, Dict[str, Any]]:
    """Offline verification of committed MuzaiPixel missing-glyph headers, hashes, and invariants."""
    root = Path(root).resolve()
    pin_doc = _load_font_source_pin(root)
    pin_sha = sha256_bytes((root / MUZAIPIXEL_FONT_SOURCE_PATH).read_bytes())
    lic_sha = sha256_bytes((root / MUZAIPIXEL_LICENSE_PATH).read_bytes())

    verified: Dict[str, Dict[str, Any]] = {}
    for target in targets:
        asset_root = MUZAIPIXEL_CJK_ASSET_ROOT if target == "cjk" else MUZAIPIXEL_GRADO_ASSET_ROOT
        header_rel = (asset_root / "muzaipixel_overrides.h").as_posix()
        manifest_path = root / asset_root / "manifest.json"
        if not manifest_path.is_file():
            raise MuzaiPixelError(f"{manifest_path}: missing MuzaiPixel manifest")
        try:
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise MuzaiPixelError(f"{manifest_path}: invalid JSON: {exc}") from exc
        if (
            manifest.get("kind") != "fe8-muzaipixel-missing-glyph-overrides"
            or manifest.get("schema_version") != 1
            or manifest.get("contract", {}).get("target") != target
            or manifest.get("contract", {}).get("feature_gate") != "EXPANSION_MUZAIPIXEL_FALLBACK"
        ):
            raise MuzaiPixelError(f"{manifest_path}: schema/contract header drifted")

        h_rec = manifest.get("contract", {}).get("header", {})
        if not isinstance(h_rec, dict) or h_rec.get("path") != header_rel:
            raise MuzaiPixelError(f"{manifest_path}: header path drifted")
        header_path = root / header_rel
        if not header_path.is_file():
            raise MuzaiPixelError(f"{header_path}: missing MuzaiPixel override header")
        header_raw = header_path.read_bytes()
        if len(header_raw) != h_rec.get("byte_count") or sha256_bytes(header_raw) != h_rec.get("sha256"):
            raise MuzaiPixelError(f"{header_path}: SHA-256 or byte_count drifted from manifest")
        header_text = header_raw.decode("utf-8")
        parsed_arrays = _parse_c_override_arrays(header_text, header_path)
        parsed_counts = _parse_c_override_counts(header_text, header_path, parsed_arrays)

        missing_by_prefix, expected_prov = _expected_missing_scalars(root, target=target)
        sources = manifest.get("sources")
        if not isinstance(sources, dict):
            raise MuzaiPixelError(f"{manifest_path}: missing sources")
        if sources.get("corpora") != expected_prov["corpora"]:
            raise MuzaiPixelError(f"{manifest_path}: corpus provenance drifted")
        if sources.get("fehrr_priority") != expected_prov["fehrr_priority"]:
            raise MuzaiPixelError(f"{manifest_path}: FEHRR priority provenance drifted")
        expected_fs = {
            "commit": pin_doc["font"]["commit"],
            "kbitx_sha256": pin_doc["font"]["sha256"],
            "path": MUZAIPIXEL_FONT_SOURCE_PATH.as_posix(),
            "sha256": pin_sha,
        }
        if sources.get("font_source") != expected_fs:
            raise MuzaiPixelError(f"{manifest_path}: font_source provenance drifted")
        expected_lic = {
            "license_id": "OFL-1.1",
            "path": MUZAIPIXEL_LICENSE_PATH.as_posix(),
            "sha256": lic_sha,
        }
        if sources.get("license") != expected_lic:
            raise MuzaiPixelError(f"{manifest_path}: license provenance drifted")

        assets = manifest.get("assets")
        expected_prefixes = {f"{loc}.{st}" for loc in LOCALES for st in STYLES}
        if not isinstance(assets, dict) or set(assets) != expected_prefixes:
            raise MuzaiPixelError(f"{manifest_path}: assets must cover exactly {sorted(expected_prefixes)}")

        expected_files = {(asset_root / "manifest.json").as_posix(), header_rel}
        expected_array_keys = set()
        expected_count_stems = set()
        reconstructed_blobs: Dict[str, Tuple[bytes, bytes, bytes] | None] = {}
        total_payload = 0
        total_aligned = 0
        total_glyphs = 0

        for prefix in sorted(expected_prefixes):
            rec = assets[prefix]
            loc, style = prefix.split(".")
            stem = _SLOT_SPECS[(loc, style)][0]
            expected_scalars = missing_by_prefix[prefix]
            if (
                not isinstance(rec, dict)
                or rec.get("locale") != loc
                or rec.get("runtime_style") != style
                or rec.get("glyph_count") != len(expected_scalars)
            ):
                raise MuzaiPixelError(f"{target}:{prefix}: asset record contract drifted")
            rows = rec.get("glyphs")
            if not isinstance(rows, list) or len(rows) != len(expected_scalars):
                raise MuzaiPixelError(f"{target}:{prefix}: glyph row count drifted")

            if not expected_scalars:
                if rec.get("bitmap") is not None or rec.get("widths") is not None or rec.get("codepoints") is not None:
                    raise MuzaiPixelError(f"{target}:{prefix}: empty override slot must not declare arrays")
                if stem in parsed_counts:
                    raise MuzaiPixelError(
                        f"{header_path}: empty slot {prefix} must not declare {stem}MuzaiGlyphCount"
                    )
                reconstructed_blobs[prefix] = None
                continue

            expected_count_stems.add(stem)
            if stem not in parsed_counts:
                raise MuzaiPixelError(f"{header_path}: missing C count gLocalizedFont{stem}MuzaiGlyphCount")
            if parsed_counts[stem] != len(expected_scalars):
                raise MuzaiPixelError(
                    f"{header_path}: gLocalizedFont{stem}MuzaiGlyphCount={parsed_counts[stem]} "
                    f"!= expected scalar count {len(expected_scalars)}"
                )

            blobs: Dict[str, bytes] = {}
            for kind, arr_suffix in (
                ("codepoints", "Codepoints"),
                ("widths", "Widths"),
                ("bitmap", "Bitmaps"),
            ):
                f_rec = rec.get(kind)
                key = (stem, arr_suffix)
                if not isinstance(f_rec, dict) or f_rec.get("header_path") != header_rel:
                    raise MuzaiPixelError(f"{target}:{prefix}: {kind} header_path drifted")
                if key not in parsed_arrays:
                    raise MuzaiPixelError(f"{header_path}: missing C array {stem}Muzai{arr_suffix}")
                expected_array_keys.add(key)
                raw = parsed_arrays[key]
                if len(raw) != f_rec.get("byte_count") or sha256_bytes(raw) != f_rec.get("sha256"):
                    raise MuzaiPixelError(
                        f"{header_path}: {stem}Muzai{arr_suffix} SHA-256 or byte_count drifted from manifest"
                    )
                blobs[kind] = raw
                total_payload += len(raw)
                total_aligned += (len(raw) + 3) & ~3
            reconstructed_blobs[prefix] = (blobs["codepoints"], blobs["widths"], blobs["bitmap"])

            count = len(expected_scalars)
            total_glyphs += count
            if (
                len(blobs["codepoints"]) != count * 4
                or len(blobs["widths"]) != count
                or len(blobs["bitmap"]) != count * 64
            ):
                raise MuzaiPixelError(f"{target}:{prefix}: inconsistent override asset lengths")
            actual_scalars = struct.unpack(f"<{count}I", blobs["codepoints"])
            if actual_scalars != expected_scalars:
                raise MuzaiPixelError(
                    f"{target}:{prefix}: override codepoints do not match exact FEHRR-missing scalar set"
                )
            for idx, (sc, row) in enumerate(zip(actual_scalars, rows)):
                if not isinstance(row, dict) or _parse_scalar_str(row.get("scalar")) != sc:
                    raise MuzaiPixelError(f"{target}:{prefix}: glyph row scalar drifted at index {idx}")
                w = blobs["widths"][idx]
                if not 1 <= w <= 16 or w != row.get("width"):
                    raise MuzaiPixelError(f"{target}:{prefix}: invalid or drifted width for {scalar_text(sc)}")
                tile_bytes = blobs["bitmap"][idx * 64 : (idx + 1) * 64]
                if not any(tile_bytes):
                    raise MuzaiPixelError(f"{target}:{prefix}: blank glyph for {scalar_text(sc)}")
                if sha256_bytes(tile_bytes) != row.get("packed_sha256"):
                    raise MuzaiPixelError(
                        f"{target}:{prefix}: glyph {scalar_text(sc)} bitmap drifted from manifest row"
                    )
                indices = unpack_engine_tile(tile_bytes)
                if style == "system":
                    if is_inverted_talk_in_system_tile(indices) or not _has_complete_inbounds_outline(indices):
                        raise MuzaiPixelError(
                            f"{target}:{prefix}: System glyph {scalar_text(sc)} violates 2bpp outline/palette contract"
                        )
                else:
                    if is_inverted_system_in_talk_tile(indices):
                        raise MuzaiPixelError(
                            f"{target}:{prefix}: Talk glyph {scalar_text(sc)} violates 2bpp stroke/shadow contract"
                        )
                if is_misaligned_cjk_dash_tile(sc, tile_bytes, family=style):
                    raise MuzaiPixelError(
                        f"{target}:{prefix}: dash glyph {scalar_text(sc)} is vertically misaligned"
                    )

        if set(parsed_arrays) != expected_array_keys:
            raise MuzaiPixelError(
                f"{header_path}: unexpected C arrays {sorted(set(parsed_arrays) - expected_array_keys)}"
            )
        if set(parsed_counts) != expected_count_stems:
            raise MuzaiPixelError(
                f"{header_path}: unexpected MuzaiGlyphCount declarations "
                f"{sorted(set(parsed_counts) - expected_count_stems)}"
            )
        if header_raw != _render_override_header(target, reconstructed_blobs):
            raise MuzaiPixelError(
                f"{header_path}: header structure drifted from canonical rendered declarations"
            )
        actual_dir_files = {
            p.relative_to(root).as_posix()
            for p in (root / asset_root).iterdir()
            if p.is_file()
        }
        if actual_dir_files != expected_files:
            raise MuzaiPixelError(
                f"{asset_root}: unexpected files {sorted(actual_dir_files - expected_files)}"
            )
        budget = manifest.get("rom_budget", {})
        if (
            budget.get("bytes_per_glyph") != 69
            or budget.get("payload_bytes") != total_payload
            or budget.get("four_byte_aligned_blob_bytes") != total_aligned
            or budget.get("total_override_glyphs") != total_glyphs
        ):
            raise MuzaiPixelError(f"{manifest_path}: rom_budget drifted")
        verified[target] = manifest
    return verified
