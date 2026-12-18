"""Parser and encoder for the committed FE8U English message sources."""

from __future__ import annotations

import hashlib
import os
import re
from pathlib import Path
from typing import Dict, List, Mapping, Sequence, Tuple

from scripts.localization.game_locales.structural_completion import (
    StructuralCompletionError,
    _mask_c_comments_and_strings,
)
from scripts.texttools import textprocess

from .control_streams import ControlStreamError, tokenize_payload
from .model import EnglishSourceEntry, GameCatalogError


_PRODUCER_DEFINITION_RE = re.compile(r"\[(.*?)\] = (.+)")
_DEFINITION_RE = re.compile(r"^\[([^\]]+)\]\s*=\s*(.+?)\s*$")
_TOKEN_RE = re.compile(r"\[([^\[\]\r\n]+)\]")
_HEADER_DIRECTIVE_RE = re.compile(
    r"^\s*(?:#|%:)\s*(define|undef)\s+([A-Za-z_][A-Za-z0-9_]*)(.*)$"
)
_HEADER_CONDITIONAL_RE = re.compile(
    r"^\s*(?:#|%:)\s*(if(?:n?def)?|elif(?:n?def)?|else|endif)\b(.*)$"
)
_HEADER_INTEGER_RE = re.compile(
    r"(-?(?:0[xX][0-9A-Fa-f]+|[0-9]+))"
    r"(?:[uU](?:ll|LL|[lL])?|(?:ll|LL|[lL])[uU]?)?"
)

_PRINTABLE_REPLACEMENTS = {
    "DashedLine": b"-",
    "TAB": "\u3000".encode("utf-8"),
    "LQuote": b'"',
    "RQuote": b'"',
    "AccentedE": b"e",
}


def _strict_utf8_text(path: Path) -> str:
    try:
        return Path(path).read_text(encoding="utf-8")
    except UnicodeDecodeError as error:
        raise GameCatalogError(f"{path}: file is not strict UTF-8") from error


def _strip_comments(text: str, *, source_name: str) -> str:
    output: List[str] = []
    index = 0
    while index < len(text):
        if text.startswith("//", index):
            newline = text.find("\n", index + 2)
            if newline < 0:
                break
            output.append("\n")
            index = newline + 1
            continue
        if text.startswith("/*", index):
            end = text.find("*/", index + 2)
            if end < 0:
                raise GameCatalogError(f"{source_name}: unterminated block comment")
            output.extend("\n" for char in text[index:end + 2] if char == "\n")
            index = end + 2
            continue
        output.append(text[index])
        index += 1
    return "".join(output)


def load_english_definitions(path: Path) -> Dict[str, Tuple[int, ...]]:
    path = Path(path)
    _strict_utf8_text(path)
    try:
        producer_definitions = textprocess.load_control_chars(path)
    except (OSError, UnicodeError, ValueError) as error:
        raise GameCatalogError(
            f"{path}: native textprocess definition parse failed: {error}"
        ) from error

    definitions: Dict[str, Tuple[int, ...]] = {}
    with path.open("r", encoding="utf-8") as stream:
        for line_number, line in enumerate(stream, 1):
            stripped = line.strip()
            match = _PRODUCER_DEFINITION_RE.match(stripped)
            if match is None:
                if _DEFINITION_RE.match(stripped) is not None:
                    raise GameCatalogError(
                        f"{path}:{line_number}: unsupported text definition syntax "
                        "(must match '[Name] = bytes' accepted by textprocess.py)"
                    )
                continue
            name = match.group(1)
            if not name or "[" in name or "]" in name:
                raise GameCatalogError(
                    f"{path}:{line_number}: invalid text definition name {name!r}"
                )
            if name in definitions:
                raise GameCatalogError(
                    f"{path}:{line_number}: duplicate text definition {name!r}"
                )
            try:
                values = tuple(
                    int(value.strip(), 0) for value in match.group(2).split(",")
                )
            except ValueError as error:
                raise GameCatalogError(
                    f"{path}:{line_number}: invalid byte list for {name!r}"
                ) from error
            if not values or any(value < 0 or value > 0xFF for value in values):
                raise GameCatalogError(
                    f"{path}:{line_number}: {name!r} must define one or more bytes"
                )
            definitions[name] = values

    if definitions != producer_definitions:
        raise GameCatalogError(
            f"{path}: text definition parsing disagrees with native textprocess.py"
        )
    if definitions.get("X") != (0,):
        raise GameCatalogError(f"{path}: [X] must be the standalone NUL byte")
    return definitions


def _encode_named_token(
    name: str,
    definitions: Mapping[str, Tuple[int, ...]],
    *,
    source_name: str,
) -> bytes:
    replacement = _PRINTABLE_REPLACEMENTS.get(name)
    if replacement is not None:
        return replacement
    if name not in definitions:
        raise GameCatalogError(f"{source_name}: unknown text token [{name}]")

    values = definitions[name]
    if any(value >= 0x7F for value in values):
        is_control = values[0] == 0x80
        is_face_payload = name.startswith("FID_")
        if not is_control and not is_face_payload:
            raise GameCatalogError(
                f"{source_name}: non-UTF-8 printable token [{name}] has no "
                "modern replacement"
            )
    return bytes(values)


def encode_english_source_text(
    text: str,
    definitions: Mapping[str, Tuple[int, ...]],
    *,
    source_name: str,
) -> bytes:
    return _encode_preprocessed_english_text(
        _strip_comments(text, source_name=source_name),
        definitions,
        source_name=source_name,
    )


def _encode_preprocessed_english_text(
    text: str,
    definitions: Mapping[str, Tuple[int, ...]],
    *,
    source_name: str,
) -> bytes:
    text = text.replace("\r", "").replace("\n", "")
    payload = bytearray()
    position = 0
    for match in _TOKEN_RE.finditer(text):
        literal = text[position:match.start()]
        if "[" in literal or "]" in literal:
            raise GameCatalogError(f"{source_name}: malformed text token")
        if "\x00" in literal:
            raise GameCatalogError(f"{source_name}: literal text contains an embedded NUL")
        payload.extend(literal.encode("utf-8"))
        payload.extend(
            _encode_named_token(
                match.group(1), definitions, source_name=source_name
            )
        )
        position = match.end()

    literal = text[position:]
    if "[" in literal or "]" in literal:
        raise GameCatalogError(f"{source_name}: malformed text token")
    if "\x00" in literal:
        raise GameCatalogError(f"{source_name}: literal text contains an embedded NUL")
    payload.extend(literal.encode("utf-8"))

    data = bytes(payload)
    if not data.endswith(b"\x00"):
        raise GameCatalogError(f"{source_name}: message must end with [X]")
    try:
        tokenize_payload(data, source_name=source_name)
    except ControlStreamError as error:
        raise GameCatalogError(str(error)) from error
    return data


def _encode_preprocessed_native_english_text(
    text: str,
    definitions: Mapping[str, Tuple[int, ...]],
    *,
    source_name: str,
) -> bytes:
    """Encode English source bytes identically to textprocess.py (no CJK normalization)."""
    text = text.replace("\r", "").replace("\n", "")
    payload = bytearray()
    position = 0
    for match in _TOKEN_RE.finditer(text):
        literal = text[position:match.start()]
        if "[" in literal or "]" in literal:
            raise GameCatalogError(f"{source_name}: malformed text token")
        if "\x00" in literal:
            raise GameCatalogError(f"{source_name}: literal text contains an embedded NUL")
        payload.extend(literal.encode("utf-8"))
        name = match.group(1)
        if name not in definitions:
            raise GameCatalogError(f"{source_name}: unknown text token [{name}]")
        payload.extend(bytes(definitions[name]))
        position = match.end()

    literal = text[position:]
    if "[" in literal or "]" in literal:
        raise GameCatalogError(f"{source_name}: malformed text token")
    if "\x00" in literal:
        raise GameCatalogError(f"{source_name}: literal text contains an embedded NUL")
    payload.extend(literal.encode("utf-8"))

    data = bytes(payload)
    if not data.endswith(b"\x00"):
        raise GameCatalogError(f"{source_name}: message must end with [X]")
    try:
        tokenize_payload(data, source_name=source_name, native_english=True)
    except ControlStreamError as error:
        raise GameCatalogError(str(error)) from error
    return data


def load_native_english_source_entries(
    texts_path: Path,
    definitions_path: Path,
    *,
    target_count: int,
) -> Tuple[EnglishSourceEntry, ...]:
    """Load selected English messages with exact native textprocess.py byte payloads."""
    definitions = load_english_definitions(definitions_path)
    try:
        parsed = textprocess.order_messages(
            textprocess.parse_source_messages(texts_path, strict_directives=True),
            str(texts_path),
        )
    except (OSError, UnicodeError, ValueError) as error:
        raise GameCatalogError(f"{texts_path}: {error}") from error

    by_id: Dict[int, EnglishSourceEntry] = {}
    for message in parsed:
        source_name = (
            f"{message.file_path}:{message.line_number}: "
            f"message 0x{message.idx:04X}"
        )
        native = _encode_preprocessed_native_english_text(
            message.text, definitions, source_name=source_name
        )
        by_id[message.idx] = EnglishSourceEntry(
            target_id=message.idx,
            definition=message.definition,
            source_text=message.source_text,
            message_text=message.text,
            encoded_bytes=native,
            native_bytes=native,
        )

    expected = set(range(target_count))
    actual = set(by_id)
    if actual != expected:
        missing = sorted(expected - actual)
        extra = sorted(actual - expected)
        detail = []
        if missing:
            detail.append(
                "missing " + ", ".join(f"0x{value:04X}" for value in missing[:8])
            )
        if extra:
            detail.append(
                "extra " + ", ".join(f"0x{value:04X}" for value in extra[:8])
            )
        raise GameCatalogError(
            f"{texts_path}: English source IDs do not match target range: "
            + "; ".join(detail)
        )
    return tuple(by_id[target_id] for target_id in range(target_count))


_ENGLISH_SOURCE_CACHE: Dict[
    Tuple[str, str, int],
    Tuple[Tuple[Tuple[str, str], ...], Tuple[EnglishSourceEntry, ...]],
] = {}


def _sha256_file(path: Path) -> str | None:
    try:
        return hashlib.sha256(path.read_bytes()).hexdigest()
    except OSError:
        return None


def _preserved_abs_path(path: Path | str) -> str:
    """Anchor relative paths to cwd without collapsing '..' or resolving symlinks."""
    return os.path.join(os.getcwd(), os.fspath(path))


def load_english_source_entries(
    texts_path: Path,
    definitions_path: Path,
    *,
    target_count: int,
) -> Tuple[EnglishSourceEntry, ...]:
    cache_key = (
        _preserved_abs_path(texts_path),
        _preserved_abs_path(definitions_path),
        target_count,
    )
    cached = _ENGLISH_SOURCE_CACHE.get(cache_key)
    if cached is not None:
        dep_hashes, entries = cached
        if all(_sha256_file(Path(p)) == digest for p, digest in dep_hashes):
            return entries

    definitions = load_english_definitions(definitions_path)
    source_files: set[str] = {
        _preserved_abs_path(texts_path),
        _preserved_abs_path(definitions_path),
    }
    try:
        parsed = textprocess.order_messages(
            textprocess.parse_source_messages(
                texts_path,
                strict_directives=True,
                visited_files=source_files,
            ),
            str(texts_path),
        )
    except (OSError, UnicodeError, ValueError) as error:
        raise GameCatalogError(f"{texts_path}: {error}") from error

    by_id: Dict[int, EnglishSourceEntry] = {}
    for message in parsed:
        source_files.add(_preserved_abs_path(message.file_path))
        source_name = (
            f"{message.file_path}:{message.line_number}: "
            f"message 0x{message.idx:04X}"
        )
        by_id[message.idx] = EnglishSourceEntry(
            target_id=message.idx,
            definition=message.definition,
            source_text=message.source_text,
            message_text=message.text,
            encoded_bytes=_encode_preprocessed_english_text(
                message.text, definitions, source_name=source_name
            ),
        )

    expected = set(range(target_count))
    actual = set(by_id)
    if actual != expected:
        missing = sorted(expected - actual)
        extra = sorted(actual - expected)
        detail = []
        if missing:
            detail.append(
                "missing " + ", ".join(f"0x{value:04X}" for value in missing[:8])
            )
        if extra:
            detail.append(
                "extra " + ", ".join(f"0x{value:04X}" for value in extra[:8])
            )
        raise GameCatalogError(
            f"{texts_path}: English source IDs do not match target range: "
            + "; ".join(detail)
        )
    result = tuple(by_id[target_id] for target_id in range(target_count))
    dep_hashes_list: list[Tuple[str, str]] = []
    for fpath in sorted(source_files):
        digest = _sha256_file(Path(fpath))
        if digest is None:
            dep_hashes_list = []
            break
        dep_hashes_list.append((fpath, digest))
    if dep_hashes_list:
        if len(_ENGLISH_SOURCE_CACHE) >= 8:
            _ENGLISH_SOURCE_CACHE.clear()
        _ENGLISH_SOURCE_CACHE[cache_key] = (tuple(dep_hashes_list), result)
    return result


def _header_allocations(
    header_path: Path, source_names: set[str],
) -> Dict[str, Tuple[int, int]]:
    try:
        text = _mask_c_comments_and_strings(
            _strict_utf8_text(header_path).replace("\\\n", "")
        )
    except StructuralCompletionError as error:
        raise GameCatalogError(f"{header_path}: invalid allocation header: {error}") from error
    lines = list(enumerate(text.splitlines(), 1))
    nonempty = [(number, line) for number, line in lines if line.strip()]
    guard_start = None
    guard_name = None
    if len(nonempty) >= 2:
        guard = re.fullmatch(r"\s*(?:#|%:)\s*ifndef\s+([A-Za-z_]\w*)\s*", nonempty[0][1])
        definition = _HEADER_DIRECTIVE_RE.fullmatch(nonempty[1][1])
        if (
            guard is not None
            and definition is not None
            and definition.group(1) == "define"
            and definition.group(2) == guard.group(1)
            and not definition.group(3).strip()
        ):
            guard_start = nonempty[0][0]
            guard_name = guard.group(1)
    guard_open = False
    constants: Dict[str, Tuple[int, int]] = {}
    seen: set[str] = set()
    for line_number, line in lines:
        conditional = _HEADER_CONDITIONAL_RE.fullmatch(line)
        if conditional is not None:
            action, tail = conditional.groups()
            if line_number == guard_start:
                guard_open = True
            elif action == "endif" and guard_open and not tail.strip():
                guard_open = False
            else:
                raise GameCatalogError(
                    f"{header_path}:{line_number}: unsupported conditional allocation directive"
                )
            continue
        directive = _HEADER_DIRECTIVE_RE.fullmatch(line)
        if directive is None:
            if line.strip():
                raise GameCatalogError(
                    f"{header_path}:{line_number}: unsupported allocation header syntax"
                )
            continue
        action, name, tail = directive.groups()
        if action == "undef":
            raise GameCatalogError(
                f"{header_path}:{line_number}: gameplay allocation {name} cannot be undefined"
            )
        value = tail.strip()
        if not value and name not in source_names and name == (guard_name or "MSG_H"):
            continue
        if name in seen:
            raise GameCatalogError(
                f"{header_path}:{line_number}: gameplay allocation {name} is redefined"
            )
        while value.startswith("(") and value.endswith(")"):
            value = value[1:-1].strip()
        literal = None if tail.startswith("(") else _HEADER_INTEGER_RE.fullmatch(value)
        if literal is None:
            raise GameCatalogError(
                f"{header_path}:{line_number}: unsupported gameplay allocation directive {name}"
            )
        digits = literal.group(1)
        unsigned = digits.lstrip("-")
        base = 16 if unsigned.lower().startswith("0x") else (
            8 if len(unsigned) > 1 and unsigned.startswith("0") else 10
        )
        try:
            number = int(digits, base)
        except ValueError as error:
            raise GameCatalogError(
                f"{header_path}:{line_number}: invalid gameplay allocation literal {name}"
            ) from error
        seen.add(name)
        constants[name] = (number, line_number)
    if guard_open:
        raise GameCatalogError(f"{header_path}: unterminated allocation header guard")
    return constants


def validate_english_source_header(
    entries: Sequence[EnglishSourceEntry],
    header_path: Path,
) -> None:
    source_names = {
        entry.definition or f"MSG_{entry.target_id:03X}" for entry in entries
    }
    constants = _header_allocations(header_path, source_names)
    if "MSG_COUNT" not in constants:
        raise GameCatalogError(f"{header_path}: missing active MSG_COUNT allocation")
    if constants["MSG_COUNT"][0] != len(entries):
        raise GameCatalogError(f"{header_path}: MSG_COUNT differs from the active source")
    for entry in entries:
        name = entry.definition or f"MSG_{entry.target_id:03X}"
        binding = constants.get(name)
        if binding is None:
            raise GameCatalogError(f"{header_path}: missing gameplay message allocation {name}")
        if binding[0] != entry.target_id:
            raise GameCatalogError(
                f"{header_path}:{binding[1]}: {name} allocates 0x{binding[0]:04X}, "
                f"but the selected English source owns 0x{entry.target_id:04X}"
            )
    unowned = sorted(set(constants) - source_names - {"MSG_COUNT"})
    if unowned:
        name = unowned[0]
        raise GameCatalogError(
            f"{header_path}:{constants[name][1]}: {name} has no active English source owner"
        )
