"""Measure selected ARM font objects through their compiled layout and relocations."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import struct
import subprocess
from typing import TypedDict

from .compiled_inputs import CompiledInputError, load_compile_context
from .model import GameCatalogError


class CompiledFontError(GameCatalogError):
    """A selected font object cannot establish its compiled metrics."""


class SelectedFontInputs(TypedDict):
    compiler_context: str
    source_root: str
    renderer_object: str
    font_objects: tuple[str, str]
    locale_mask: int


class SelectedFontMetrics(TypedDict):
    ascii: dict[str, dict[int, int]]
    localized: dict[str, dict[str, dict[int, int]]]
    inputs: SelectedFontInputs


@dataclass(frozen=True)
class _Section:
    kind: int
    offset: int
    size: int
    link: int
    info: int
    entry_size: int


@dataclass(frozen=True)
class _Symbol:
    name: str
    value: int
    size: int
    kind: int
    section: int


class _ArmObject:
    def __init__(self, path: Path):
        self.path = Path(path)
        try:
            self.data = self.path.read_bytes()
        except OSError as error:
            raise CompiledFontError(f"{self.path}: native font object is unavailable: {error}") from error
        header = self._unpack("<16sHHIIIIIHHHHHH", 0)
        ident, kind, machine, version = header[:4]
        if ident[:7] != b"\x7fELF\x01\x01\x01" or (kind, machine, version) != (1, 40, 1):
            self._fail("expected a little-endian ELF32 ARM relocatable object")
        section_offset, header_size, entry_size, count = header[6], header[8], header[11], header[12]
        if header_size != 52 or entry_size != 40 or count == 0:
            self._fail("unsupported ELF header or section table")
        self.sections = []
        for index in range(count):
            row = self._unpack("<10I", section_offset + index * entry_size)
            self.sections.append(_Section(row[1], row[4], row[5], row[6], row[7], row[9]))
        self.tables = {}
        for index, section in enumerate(self.sections):
            if section.kind != 2:
                continue
            if section.entry_size != 16 or section.size % 16:
                self._fail("invalid font symbol table")
            strings = self._section_bytes(section.link, expected_kind=3)
            symbols = []
            raw = self._section_bytes(index)
            for offset in range(0, len(raw), 16):
                name, value, size, info, _other, owner = struct.unpack_from("<IIIBBH", raw, offset)
                end = strings.find(b"\0", name)
                if name >= len(strings) or end < 0:
                    self._fail("invalid font symbol name")
                try:
                    label = strings[name:end].decode("utf-8")
                except UnicodeDecodeError as error:
                    raise CompiledFontError(f"{self.path}: invalid UTF-8 symbol name") from error
                symbols.append(_Symbol(label, value, size, info & 15, owner))
            self.tables[index] = tuple(symbols)
        self.relocations = {}
        for index, section in enumerate(self.sections):
            if section.kind != 9:
                continue
            if (section.entry_size != 8 or section.size % 8
                    or section.link not in self.tables or not 0 < section.info < count):
                self._fail("invalid ARM relocation table")
            raw = self._section_bytes(index)
            for offset in range(0, len(raw), 8):
                location, info = struct.unpack_from("<II", raw, offset)
                key = section.info, location
                table = self.tables[section.link]
                if key in self.relocations or info >> 8 >= len(table):
                    self._fail("ambiguous or invalid ARM relocation")
                self.relocations[key] = info & 255, table[info >> 8]

    def _fail(self, message):
        raise CompiledFontError(f"{self.path}: {message}")

    def _bytes(self, offset, size):
        if offset < 0 or size < 0 or offset + size > len(self.data):
            self._fail("font object data exceeds its file")
        return self.data[offset:offset + size]

    def _unpack(self, format, offset):
        return struct.unpack(format, self._bytes(offset, struct.calcsize(format)))

    def _section_bytes(self, index, *, expected_kind=None):
        if not 0 < index < len(self.sections):
            self._fail("font data has no concrete section")
        section = self.sections[index]
        if section.kind == 8 or (expected_kind is not None and section.kind != expected_kind):
            self._fail("font data section has an unsupported kind")
        return self._bytes(section.offset, section.size)

    def optional_symbol(self, name):
        symbols = [symbol for table in self.tables.values() for symbol in table
                   if symbol.name == name and symbol.section != 0 and symbol.kind == 1]
        if len(symbols) > 1:
            self._fail(f"ambiguous font object symbol {name!r}")
        return symbols[0] if symbols else None

    def symbol(self, name):
        sym = self.optional_symbol(name)
        if sym is None:
            self._fail(f"expected exactly one defined font object symbol {name!r}")
        return sym

    def symbol_bytes(self, symbol):
        return self._data_bytes(symbol.section, symbol.value, symbol.size)

    def _data_bytes(self, index, offset, size):
        if not 0 < index < len(self.sections):
            self._fail("font data has no concrete section")
        section = self.sections[index]
        if section.kind not in (1, 8):
            self._fail("font data requires a PROGBITS or NOBITS section")
        if offset < 0 or size < 0 or offset + size > section.size:
            self._fail("font data exceeds its section")
        if section.kind == 8:
            return bytes(size)
        return self._bytes(section.offset + offset, size)

    def pointed_bytes(self, symbol, offset, size):
        table = self.symbol_bytes(symbol)
        if offset < 0 or offset + 4 > len(table) or offset % 4:
            self._fail("glyph pointer exceeds its table")
        addend = struct.unpack_from("<i", table, offset)[0]
        relocation = self.relocations.get((symbol.section, symbol.value + offset))
        if relocation is None:
            if addend == 0:
                return None
            self._fail("nonzero glyph pointer has no ARM relocation")
        kind, target = relocation
        if kind != 2 or target.kind not in (1, 3):
            self._fail("glyph pointer requires an ARM ABS32 data relocation")
        start = target.value + addend
        if target.kind == 1 and not target.value <= start < start + size <= target.value + target.size:
            self._fail("relocated glyph data exceeds its target object")
        return self._data_bytes(target.section, start, size)


def read_ascii_widths(
    font_object: Path, table_symbol: str, *, layout_object: Path,
) -> dict[int, int]:
    font = _ArmObject(font_object)
    layout = font if Path(font_object) == Path(layout_object) else _ArmObject(layout_object)
    facts = layout.symbol_bytes(layout.symbol("gSelectedTextGlyphLayout"))
    if len(facts) != 16:
        raise CompiledFontError(f"{layout_object}: expected four native glyph layout facts")
    pointer_size, glyph_size, width_offset, width_size = struct.unpack("<4I", facts)
    if pointer_size != 4 or width_size != 1 or not width_offset < glyph_size:
        raise CompiledFontError(f"{layout_object}: unsupported native glyph layout")
    table = font.symbol(table_symbol)
    if table.size % pointer_size:
        raise CompiledFontError(f"{font_object}: glyph pointer count is not integral")
    widths = {}
    for index in range(table.size // pointer_size):
        glyph = font.pointed_bytes(table, index * pointer_size, glyph_size)
        if glyph is not None:
            widths[index] = glyph[width_offset]
    return widths


def read_localized_widths(
    font_object: Path, stem: str, *, layout_object: Path,
) -> dict[int, int]:
    font = _ArmObject(font_object)
    layout = font if Path(font_object) == Path(layout_object) else _ArmObject(layout_object)
    facts = layout.symbol_bytes(layout.symbol("gSelectedTextLocalizedLayout"))
    if len(facts) != 12:
        raise CompiledFontError(f"{layout_object}: expected three localized font layout facts")
    scalar_size, width_size, bitmap_stride = struct.unpack("<3I", facts)
    if scalar_size != 4 or width_size != 1 or bitmap_stride == 0:
        raise CompiledFontError(f"{layout_object}: unsupported localized font layout")
    count_data = font.symbol_bytes(font.symbol(stem + "GlyphCount"))
    if len(count_data) != 4:
        raise CompiledFontError(f"{font_object}: invalid compiled glyph count for {stem}")
    count = struct.unpack("<I", count_data)[0]
    codepoints = font.symbol_bytes(font.symbol(stem + "Codepoints"))
    widths = font.symbol_bytes(font.symbol(stem + "Widths"))
    bitmaps = font.symbol_bytes(font.symbol(stem + "Bitmaps"))
    if (len(codepoints) != count * scalar_size or len(widths) != count * width_size
            or len(bitmaps) != count * bitmap_stride):
        raise CompiledFontError(f"{font_object}: compiled localized font lengths differ for {stem}")
    scalars = struct.unpack("<" + "I" * count, codepoints)
    if (scalars != tuple(sorted(set(scalars)))
            or any(value > 0x10FFFF or 0xD800 <= value <= 0xDFFF for value in scalars)
            or any(not 1 <= width <= 16 for width in widths)):
        raise CompiledFontError(f"{font_object}: invalid compiled localized metrics for {stem}")
    width_map = dict(zip(scalars, widths))

    muzai_flag_sym = layout.optional_symbol("gSelectedTextMuzaiPixelFallback")
    muzai_enabled = 0
    if muzai_flag_sym is not None:
        flag_bytes = layout.symbol_bytes(muzai_flag_sym)
        if len(flag_bytes) != 4:
            raise CompiledFontError(f"{layout_object}: invalid gSelectedTextMuzaiPixelFallback size")
        muzai_enabled = struct.unpack("<I", flag_bytes)[0]
    if muzai_enabled:
        m_count_sym = font.optional_symbol(stem + "MuzaiGlyphCount")
        m_cp_sym = font.optional_symbol(stem + "MuzaiCodepoints")
        m_w_sym = font.optional_symbol(stem + "MuzaiWidths")
        m_bm_sym = font.optional_symbol(stem + "MuzaiBitmaps")
        muzai_syms = (m_count_sym, m_cp_sym, m_w_sym, m_bm_sym)
        if any(sym is not None for sym in muzai_syms):
            if not all(sym is not None for sym in muzai_syms):
                raise CompiledFontError(
                    f"{font_object}: incomplete MuzaiPixel symbol set for {stem}"
                )
            m_count_data = font.symbol_bytes(m_count_sym)
            if len(m_count_data) != 4:
                raise CompiledFontError(
                    f"{font_object}: invalid compiled MuzaiPixel glyph count for {stem}"
                )
            m_count = struct.unpack("<I", m_count_data)[0]
            m_codepoints = font.symbol_bytes(m_cp_sym)
            m_widths = font.symbol_bytes(m_w_sym)
            m_bitmaps = font.symbol_bytes(m_bm_sym)
            if (
                len(m_codepoints) != m_count * scalar_size
                or len(m_widths) != m_count * width_size
                or len(m_bitmaps) != m_count * bitmap_stride
            ):
                raise CompiledFontError(
                    f"{font_object}: compiled MuzaiPixel font lengths differ for {stem}"
                )
            if m_count > 0:
                m_scalars = struct.unpack("<" + "I" * m_count, m_codepoints)
                if (
                    m_scalars != tuple(sorted(set(m_scalars)))
                    or any(value > 0x10FFFF or 0xD800 <= value <= 0xDFFF for value in m_scalars)
                    or any(not 1 <= width <= 16 for width in m_widths)
                ):
                    raise CompiledFontError(
                        f"{font_object}: invalid compiled MuzaiPixel metrics for {stem}"
                    )
                width_map.update(zip(m_scalars, m_widths))
    return width_map


def measure_selected_fonts(context_path: Path, *, output_dir: Path) -> SelectedFontMetrics:
    try:
        context = load_compile_context(context_path)
    except CompiledInputError as error:
        raise CompiledFontError(str(error)) from error
    source_root = Path(context["source_root"])
    units = {unit["logical_source"]: unit for unit in context["units"]}

    def selected(name):
        if name not in units:
            raise CompiledFontError(f"{context_path}: required selected font input {name} is absent")
        return units[name]

    renderer = selected("src/fontgrp.c")
    font = selected("src/fontgrp-data.c")
    localized = selected("src/data/localized_font_data.c")
    output_dir = Path(output_dir).resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    source = output_dir / "selected-font-layout.c"
    layout_path = output_dir / "selected-font-layout.o"
    source.write_text(
        "const unsigned int gSelectedTextGlyphLayout[] = {\n"
        "    sizeof(struct Glyph *), sizeof(struct Glyph),\n"
        "    __builtin_offsetof(struct Glyph, width), sizeof(((struct Glyph *)0)->width)\n"
        "};\n"
        "const unsigned int gSelectedTextLocaleMask = FE8_EXPANSION_ENABLED_LOCALE_MASK;\n"
        "const unsigned int gSelectedTextMuzaiPixelFallback = FE8_EXPANSION_MUZAIPIXEL_FALLBACK;\n"
        "#ifdef FE8_LOCALIZED_FONT_ENABLED\n"
        "const unsigned int gSelectedTextLocalizedLayout[] = {\n"
        "    sizeof(u32), sizeof(u8), LOCALIZED_FONT_BITMAP_STRIDE\n"
        "};\n"
        "#endif\n",
        encoding="utf-8",
    )
    command = list(renderer["compiler_argv"])
    command[command.index("-c") + 1] = str(source)
    command[-1] = str(layout_path)
    command.extend(("-include", str(source_root / renderer["compiler_input"])))
    for index, argument in enumerate(command[:-1]):
        if argument in ("-MF", "-MQ", "-MT"):
            command[index + 1] = str(
                layout_path.with_suffix(".d") if argument == "-MF" else layout_path
            )
    layout_path.unlink(missing_ok=True)
    compiled = subprocess.run(
        command, cwd=source_root, capture_output=True, text=True, check=False,
    )
    if compiled.returncode:
        raise CompiledFontError(
            f"{context_path}: selected native font layout compile failed:\n"
            + compiled.stdout + compiled.stderr
        )
    layout = _ArmObject(layout_path)
    font_path = output_dir / "selected-font-data.o"
    font_path.unlink(missing_ok=True)
    linked = subprocess.run(
        [
            context["linker"], "-r", "-o", str(font_path),
            str(source_root / font["object"]), str(source_root / localized["object"]),
        ],
        cwd=source_root, capture_output=True, text=True, check=False,
    )
    if linked.returncode:
        raise CompiledFontError(
            f"{context_path}: selected native font relocation link failed:\n"
            + linked.stdout + linked.stderr
        )
    mask_bytes = layout.symbol_bytes(layout.symbol("gSelectedTextLocaleMask"))
    if len(mask_bytes) != 4:
        raise CompiledFontError(f"{layout_path}: invalid compiled locale mask")
    mask = struct.unpack("<I", mask_bytes)[0]
    if not mask or mask & ~0xFF:
        raise CompiledFontError(f"{layout_path}: unsupported compiled locale mask {mask:#x}")
    result: SelectedFontMetrics = {
        "ascii": {
            style: read_ascii_widths(font_path, symbol, layout_object=layout_path)
            for style, symbol in (("system", "TextGlyphs_System"), ("talk", "TextGlyphs_Talk"))
        },
        "localized": {},
        "inputs": {
            "compiler_context": str(Path(context_path).resolve()),
            "source_root": str(source_root),
            "renderer_object": str(source_root / renderer["object"]),
            "font_objects": (
                str(source_root / font["object"]), str(source_root / localized["object"]),
            ),
            "locale_mask": mask,
        },
    }
    for bit, locale, stem in (
        (1, "ja", "Ja"), (2, "zh-Hans", "ZhHans"), (3, "fr", "Eu"),
        (4, "de", "Eu"), (5, "es", "Eu"), (6, "it", "Eu"),
    ):
        if mask & (1 << bit):
            result["localized"][locale] = {
                style: read_localized_widths(
                    font_path, "gLocalizedFont" + stem + name,
                    layout_object=layout_path,
                )
                for style, name in (("system", "System"), ("talk", "Talk"))
            }
    return result
