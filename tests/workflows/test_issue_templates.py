"""Structural contract tests for repository GitHub issue forms and chooser.

Uses a strict stdlib-only YAML 1.2 subset parser (zero external dependencies,
preserving standalone local execution and the hash-locked host environment).
"""

from __future__ import annotations

import inspect
import re
import subprocess
import sys
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
TEMPLATE_ROOT = ROOT / ".github" / "ISSUE_TEMPLATE"
FEATURE = TEMPLATE_ROOT / "feature_request.yml"
BUG = TEMPLATE_ROOT / "bug_report.yml"
CONFIG = TEMPLATE_ROOT / "config.yml"
DISCUSSIONS_URL = "https://github.com/laqieer/fireemblem8-expansion/discussions"
ID_RE = re.compile(r"^[a-z][a-z0-9_]*$")
VALID_FIELD_TYPES = frozenset(
    {"markdown", "input", "textarea", "dropdown", "checkboxes", "upload"}
)
BLOCK_HEADER_RE = re.compile(
    r"^([|>])(?:([1-9])([-+])?|([-+])([1-9])?)?(?:[ \t]+#.*|[ \t]*)$"
)
INT_RE = re.compile(r"^[-+]?(?:0|[1-9][0-9]*)$")
FLOAT_RE = re.compile(
    r"^[-+]?(?:(?:[0-9]+\.[0-9]*|\.[0-9]+)(?:[eE][-+]?[0-9]+)?|[0-9]+[eE][-+]?[0-9]+)$"
)
FORBIDDEN_PLAIN_STARTS = frozenset("@`&*!%,]}?|>#")
FORBIDDEN_YAML_CHAR_RE = re.compile(
    r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x84\x86-\x9f\ud800-\udfff\ufffe\uffff]"
)
DOUBLE_ESCAPES = {
    "0": "\0",
    "a": "\a",
    "b": "\b",
    "t": "\t",
    "\t": "\t",
    "n": "\n",
    "v": "\v",
    "f": "\f",
    "r": "\r",
    "e": "\x1b",
    " ": " ",
    '"': '"',
    "/": "/",
    "\\": "\\",
    "N": "\u0085",
    "_": "\u00a0",
    "L": "\u2028",
    "P": "\u2029",
}


class YamlError(ValueError):
    """Raised when YAML input is syntactically invalid or repeats a key."""


def _is_document_marker(line: str, marker: str) -> bool:
    return line == marker or (
        line.startswith(marker) and line[3:4] in (" ", "\t")
    )


def _strip_inline_comment(text: str) -> tuple[str, bool]:
    for idx, ch in enumerate(text):
        if ch == "#" and (idx == 0 or text[idx - 1] in (" ", "\t")):
            return text[:idx].rstrip(" \t"), True
    return text.rstrip(" \t"), False


def _fold_flow_lines(text: str) -> str:
    def _replace(match: re.Match[str]) -> str:
        breaks = match.group(0).count("\n")
        return " " if breaks == 1 else "\n" * (breaks - 1)

    return re.sub(r"[ \t]*\n(?:[ \t]*\n)*[ \t]*", _replace, text)


def _resolve_plain_scalar(text: str) -> object:
    if text in ("", "null", "Null", "NULL", "~"):
        return None
    if text in ("true", "True", "TRUE"):
        return True
    if text in ("false", "False", "FALSE"):
        return False
    if INT_RE.fullmatch(text):
        return int(text)
    if FLOAT_RE.fullmatch(text):
        return float(text)
    return text


def _check_plain_scalar_syntax(
    text: str, lineno: int, *, first_line: bool = True
) -> None:
    if not text:
        return
    if first_line:
        if text[0] in FORBIDDEN_PLAIN_STARTS:
            raise YamlError(
                f"line {lineno}: invalid leading indicator {text[0]!r} in plain scalar"
            )
        if text[0] in (":", "-") and (len(text) == 1 or text[1] in (" ", "\t")):
            raise YamlError(
                f"line {lineno}: invalid leading indicator {text[0]!r} in plain scalar"
            )
    for idx, ch in enumerate(text):
        if ch == ":" and (idx + 1 == len(text) or text[idx + 1] in (" ", "\t")):
            raise YamlError(
                f"line {lineno}: unquoted ': ' is not valid inside a plain scalar"
            )


def _scan_single_quoted(text: str, start: int, lineno: int) -> tuple[str, int]:
    idx = start + 1
    out: list[str] = []
    n = len(text)
    while idx < n:
        ch = text[idx]
        if ch == "'":
            if idx + 1 < n and text[idx + 1] == "'":
                out.append("'")
                idx += 2
                continue
            return "".join(out), idx + 1
        if ch == "\n":
            while out and out[-1] in (" ", "\t"):
                out.pop()
            breaks = 0
            while idx < n:
                if text[idx] == "\n":
                    breaks += 1
                    idx += 1
                elif text[idx] in (" ", "\t"):
                    idx += 1
                else:
                    break
            out.append(" " if breaks == 1 else "\n" * (breaks - 1))
            continue
        out.append(ch)
        idx += 1
    raise YamlError(f"line {lineno}: unterminated single-quoted string")


def _scan_double_quoted(text: str, start: int, lineno: int) -> tuple[str, int]:
    idx = start + 1
    out: list[str] = []
    plain_ws_run = 0
    n = len(text)
    while idx < n:
        ch = text[idx]
        if ch == '"':
            return "".join(out), idx + 1
        if ch == "\n":
            if plain_ws_run:
                del out[-plain_ws_run:]
                plain_ws_run = 0
            breaks = 0
            while idx < n:
                if text[idx] == "\n":
                    breaks += 1
                    idx += 1
                elif text[idx] in (" ", "\t"):
                    idx += 1
                else:
                    break
            out.append(" " if breaks == 1 else "\n" * (breaks - 1))
            continue
        if ch == "\\":
            plain_ws_run = 0
            idx += 1
            if idx >= n:
                raise YamlError(f"line {lineno}: unterminated escape sequence")
            esc = text[idx]
            if esc in DOUBLE_ESCAPES:
                out.append(DOUBLE_ESCAPES[esc])
                idx += 1
            elif esc == "\n":
                idx += 1
                while idx < n and text[idx] in (" ", "\t"):
                    idx += 1
                if idx < n and text[idx] == "\n":
                    extra_breaks = 0
                    while idx < n:
                        if text[idx] == "\n":
                            extra_breaks += 1
                            idx += 1
                        elif text[idx] in (" ", "\t"):
                            idx += 1
                        else:
                            break
                    out.append("\n" * extra_breaks)
            elif esc in ("x", "u", "U"):
                width = {"x": 2, "u": 4, "U": 8}[esc]
                hex_part = text[idx + 1 : idx + 1 + width]
                if len(hex_part) != width or not all(
                    c in "0123456789abcdefABCDEF" for c in hex_part
                ):
                    raise YamlError(
                        f"line {lineno}: invalid \\{esc} unicode escape"
                    )
                cp = int(hex_part, 16)
                if not (0 <= cp <= 0x10FFFF) or 0xD800 <= cp <= 0xDFFF:
                    raise YamlError(
                        f"line {lineno}: invalid unicode code point U+{cp:04X} in \\{esc} escape"
                    )
                out.append(chr(cp))
                idx += 1 + width
            else:
                raise YamlError(
                    f"line {lineno}: unknown escape sequence '\\{esc}'"
                )
            continue
        out.append(ch)
        if ch in (" ", "\t"):
            plain_ws_run += 1
        else:
            plain_ws_run = 0
        idx += 1
    raise YamlError(f"line {lineno}: unterminated double-quoted string")


def _check_trailing_comment(rest: str, lineno: int) -> None:
    stripped = rest.lstrip(" \t")
    if not stripped:
        return
    if stripped.startswith("#") and rest[0] in (" ", "\t"):
        return
    raise YamlError(f"line {lineno}: unexpected trailing content {stripped!r}")


def _split_mapping_entry(content: str, lineno: int) -> tuple[str, str] | None:
    if not content or content[0] in ("[", "{"):
        return None
    if content[0] == "'":
        try:
            key, pos = _scan_single_quoted(content, 0, lineno)
        except YamlError as exc:
            if "unterminated" in str(exc):
                return None
            raise
        while pos < len(content) and content[pos] in (" ", "\t"):
            pos += 1
        if pos < len(content) and content[pos] == ":" and (
            pos + 1 == len(content) or content[pos + 1] in (" ", "\t")
        ):
            return key, content[pos + 1 :]
        return None
    if content[0] == '"':
        try:
            key, pos = _scan_double_quoted(content, 0, lineno)
        except YamlError as exc:
            if "unterminated" in str(exc):
                return None
            raise
        while pos < len(content) and content[pos] in (" ", "\t"):
            pos += 1
        if pos < len(content) and content[pos] == ":" and (
            pos + 1 == len(content) or content[pos + 1] in (" ", "\t")
        ):
            return key, content[pos + 1 :]
        return None
    if content[0] in FORBIDDEN_PLAIN_STARTS or content[0] == ":":
        return None
    for idx, ch in enumerate(content):
        if ch == "#" and idx > 0 and content[idx - 1] in (" ", "\t"):
            return None
        if ch == ":" and (idx + 1 == len(content) or content[idx + 1] in (" ", "\t")):
            key = content[:idx].rstrip(" \t")
            if not key:
                raise YamlError(f"line {lineno}: empty mapping key")
            return key, content[idx + 1 :]
    return None


def _is_seq_content(content: str) -> bool:
    return content == "-" or (content.startswith("-") and content[1] in (" ", "\t"))


def _fold_block_lines(lines: list[str]) -> str:
    if not lines:
        return ""
    parts: list[str] = []
    prev_more_indented = False
    empty_run = 0
    for line in lines:
        if line == "":
            empty_run += 1
            continue
        more_indented = line[0] in (" ", "\t")
        if parts:
            if prev_more_indented or more_indented:
                parts.append("\n" * (1 + empty_run))
            elif empty_run > 0:
                parts.append("\n" * empty_run)
            else:
                parts.append(" ")
        elif empty_run > 0:
            parts.append("\n" * empty_run)
        parts.append(line)
        prev_more_indented = more_indented
        empty_run = 0
    if empty_run > 0:
        parts.append("\n" * empty_run)
    return "".join(parts)


class _FlowParser:
    def __init__(self, text: str, lineno: int) -> None:
        self.text = text
        self.lineno = lineno
        self.pos = 0
        self.n = len(text)

    def _skip_ws_and_comments(self) -> None:
        while self.pos < self.n:
            ch = self.text[self.pos]
            if ch in (" ", "\t", "\n"):
                if ch == "\n":
                    self.lineno += 1
                self.pos += 1
            elif ch == "#" and (
                self.pos == 0 or self.text[self.pos - 1] in (" ", "\t", "\n")
            ):
                while self.pos < self.n and self.text[self.pos] != "\n":
                    self.pos += 1
            else:
                break

    def parse(self) -> tuple[object, int]:
        value = self._parse_value()
        return value, self.pos

    def _parse_value(self) -> object:
        self._skip_ws_and_comments()
        if self.pos >= self.n:
            raise YamlError(f"line {self.lineno}: unexpected end of flow value")
        ch = self.text[self.pos]
        if ch == "[":
            return self._parse_seq()
        if ch == "{":
            return self._parse_map()
        if ch == "'":
            start = self.pos
            val, self.pos = _scan_single_quoted(self.text, self.pos, self.lineno)
            self.lineno += self.text[start : self.pos].count("\n")
            return val
        if ch == '"':
            start = self.pos
            val, self.pos = _scan_double_quoted(self.text, self.pos, self.lineno)
            self.lineno += self.text[start : self.pos].count("\n")
            return val
        return self._parse_plain()

    def _parse_seq(self) -> list[object]:
        start_line = self.lineno
        self.pos += 1
        items: list[object] = []
        self._skip_ws_and_comments()
        if self.pos < self.n and self.text[self.pos] == "]":
            self.pos += 1
            return items
        while True:
            self._skip_ws_and_comments()
            if self.pos >= self.n:
                raise YamlError(f"line {start_line}: unclosed flow sequence '['")
            if self.text[self.pos] in (",", "]"):
                raise YamlError(
                    f"line {self.lineno}: unexpected {self.text[self.pos]!r} in flow sequence"
                )
            items.append(self._parse_value())
            self._skip_ws_and_comments()
            if self.pos >= self.n:
                raise YamlError(f"line {start_line}: unclosed flow sequence '['")
            ch = self.text[self.pos]
            if ch == ",":
                self.pos += 1
                self._skip_ws_and_comments()
                if self.pos < self.n and self.text[self.pos] == "]":
                    self.pos += 1
                    return items
            elif ch == "]":
                self.pos += 1
                return items
            else:
                raise YamlError(
                    f"line {self.lineno}: expected ',' or ']' in flow sequence, got {ch!r}"
                )

    def _parse_map(self) -> dict[object, object]:
        start_line = self.lineno
        self.pos += 1
        mapping: dict[object, object] = {}
        self._skip_ws_and_comments()
        if self.pos < self.n and self.text[self.pos] == "}":
            self.pos += 1
            return mapping
        while True:
            self._skip_ws_and_comments()
            if self.pos >= self.n:
                raise YamlError(f"line {start_line}: unclosed flow mapping '{{'")
            if self.text[self.pos] in (",", "}"):
                raise YamlError(
                    f"line {self.lineno}: unexpected {self.text[self.pos]!r} in flow mapping"
                )
            key = self._parse_value()
            if isinstance(key, (list, dict)):
                raise YamlError(f"line {self.lineno}: unhashable flow mapping key")
            self._skip_ws_and_comments()
            if self.pos >= self.n or self.text[self.pos] != ":":
                raise YamlError(f"line {self.lineno}: expected ':' in flow mapping")
            self.pos += 1
            self._skip_ws_and_comments()
            if self.pos < self.n and self.text[self.pos] in (",", "}"):
                val = None
            else:
                val = self._parse_value()
            if key in mapping:
                raise YamlError(
                    f"line {self.lineno}: duplicate mapping key {key!r}"
                )
            mapping[key] = val
            self._skip_ws_and_comments()
            if self.pos >= self.n:
                raise YamlError(f"line {start_line}: unclosed flow mapping '{{'")
            ch = self.text[self.pos]
            if ch == ",":
                self.pos += 1
                self._skip_ws_and_comments()
                if self.pos < self.n and self.text[self.pos] == "}":
                    self.pos += 1
                    return mapping
            elif ch == "}":
                self.pos += 1
                return mapping
            else:
                raise YamlError(
                    f"line {self.lineno}: expected ',' or '}}' in flow mapping, got {ch!r}"
                )

    def _parse_plain(self) -> object:
        start = self.pos
        while self.pos < self.n:
            ch = self.text[self.pos]
            if ch in (",", "]", "}", "[", "{"):
                break
            if ch == "#" and self.pos > start and self.text[self.pos - 1] in (
                " ",
                "\t",
                "\n",
            ):
                break
            if ch == ":" and (
                self.pos + 1 == self.n
                or self.text[self.pos + 1] in (" ", "\t", "\n", ",", "]", "}", "[", "{")
            ):
                break
            if ch == "\n":
                self.lineno += 1
            self.pos += 1
        raw = self.text[start : self.pos].strip(" \t\n")
        if not raw:
            raise YamlError(f"line {self.lineno}: expected value in flow collection")
        if raw[0] in FORBIDDEN_PLAIN_STARTS or (
            raw[0] == "-" and (len(raw) == 1 or raw[1] in (" ", "\t", "\n"))
        ):
            raise YamlError(
                f"line {self.lineno}: invalid indicator {raw[0]!r} in flow scalar"
            )
        raw = _fold_flow_lines(raw)
        return _resolve_plain_scalar(raw)


class _YamlParser:
    def __init__(self, text: str) -> None:
        normalized = text.replace("\r\n", "\n")
        if "\r" in normalized:
            raise YamlError("bare carriage return is not allowed in YAML")
        bad_char = FORBIDDEN_YAML_CHAR_RE.search(normalized)
        if bad_char is not None:
            lineno = normalized.count("\n", 0, bad_char.start()) + 1
            cp = ord(bad_char.group(0))
            raise YamlError(
                f"line {lineno}: forbidden non-printable character U+{cp:04X} in YAML"
            )
        self.ended_with_newline = normalized.endswith("\n")
        self.lines = (
            normalized[:-1].split("\n")
            if self.ended_with_newline
            else normalized.split("\n")
        )
        self.n = len(self.lines)
        self.pos = 0

    def _indent_of(self, line: str, lineno: int) -> int:
        indent = len(line) - len(line.lstrip(" "))
        if indent < len(line) and line[indent] == "\t":
            raise YamlError(
                f"line {lineno}: tab character is not allowed in indentation"
            )
        return indent

    def _skip_blank_and_comments(self) -> None:
        while self.pos < self.n:
            line = self.lines[self.pos]
            if not line.strip(" \t"):
                self.pos += 1
                continue
            indent = self._indent_of(line, self.pos + 1)
            if line[indent] == "#":
                self.pos += 1
                continue
            break

    def parse_document(self) -> object:
        self._skip_blank_and_comments()
        if self.pos >= self.n:
            raise YamlError("empty YAML document")
        first = self.lines[self.pos]
        if _is_document_marker(first, "---"):
            _check_trailing_comment(first[3:], self.pos + 1)
            self.pos += 1
            self._skip_blank_and_comments()
            if self.pos >= self.n:
                raise YamlError("empty YAML document after '---'")
        if _is_document_marker(self.lines[self.pos], "..."):
            raise YamlError("empty YAML document before '...'")
        root_indent = self._indent_of(self.lines[self.pos], self.pos + 1)
        result = self._parse_block_node(root_indent)
        self._skip_blank_and_comments()
        if self.pos < self.n and _is_document_marker(self.lines[self.pos], "..."):
            _check_trailing_comment(self.lines[self.pos][3:], self.pos + 1)
            self.pos += 1
            self._skip_blank_and_comments()
        if self.pos < self.n:
            raise YamlError(
                f"line {self.pos + 1}: unexpected trailing content {self.lines[self.pos]!r}"
            )
        return result

    def _parse_block_node(self, indent: int, parent_indent: int = -1) -> object:
        line = self.lines[self.pos]
        lineno = self.pos + 1
        content = line[indent:]
        if _is_seq_content(content):
            return self._parse_block_sequence(indent)
        if content[0] in ("[", "{"):
            self.pos += 1
            return self._parse_flow_from(content, lineno, parent_indent)
        if _split_mapping_entry(content, lineno) is not None:
            return self._parse_block_mapping(indent)
        self.pos += 1
        return self._parse_inline_value(
            content, lineno, parent_indent=parent_indent, allow_same_indent_seq=False
        )

    def _parse_block_mapping(
        self, indent: int, first_entry: tuple[str, str, int] | None = None
    ) -> dict[str, object]:
        mapping: dict[str, object] = {}
        if first_entry is not None:
            key, raw_val, lineno = first_entry
            mapping[key] = self._parse_inline_value(
                raw_val, lineno, parent_indent=indent, allow_same_indent_seq=True
            )
        while True:
            self._skip_blank_and_comments()
            if self.pos >= self.n:
                break
            line = self.lines[self.pos]
            lineno = self.pos + 1
            if _is_document_marker(line, "...") or _is_document_marker(line, "---"):
                break
            cur_indent = self._indent_of(line, lineno)
            if cur_indent < indent:
                break
            if cur_indent > indent:
                raise YamlError(
                    f"line {lineno}: unexpected indentation (expected {indent}, got {cur_indent})"
                )
            content = line[cur_indent:]
            if _is_seq_content(content):
                break
            entry = _split_mapping_entry(content, lineno)
            if entry is None:
                raise YamlError(
                    f"line {lineno}: expected mapping entry 'key: value'"
                )
            key, raw_val = entry
            if key in mapping:
                raise YamlError(f"line {lineno}: duplicate mapping key {key!r}")
            self.pos += 1
            mapping[key] = self._parse_inline_value(
                raw_val, lineno, parent_indent=indent, allow_same_indent_seq=True
            )
        return mapping

    def _parse_block_sequence(self, indent: int) -> list[object]:
        items: list[object] = []
        while True:
            self._skip_blank_and_comments()
            if self.pos >= self.n:
                break
            line = self.lines[self.pos]
            lineno = self.pos + 1
            if _is_document_marker(line, "...") or _is_document_marker(line, "---"):
                break
            cur_indent = self._indent_of(line, lineno)
            if cur_indent < indent:
                break
            if cur_indent > indent:
                raise YamlError(
                    f"line {lineno}: unexpected indentation in sequence (expected {indent}, got {cur_indent})"
                )
            content = line[cur_indent:]
            if not _is_seq_content(content):
                break
            after_dash = content[1:]
            self.pos += 1
            stripped = after_dash.lstrip(" \t")
            if not stripped or stripped.startswith("#"):
                self._skip_blank_and_comments()
                if self.pos >= self.n:
                    items.append(None)
                    continue
                next_line = self.lines[self.pos]
                next_lineno = self.pos + 1
                if _is_document_marker(next_line, "...") or _is_document_marker(
                    next_line, "---"
                ):
                    items.append(None)
                    continue
                next_indent = self._indent_of(next_line, next_lineno)
                if next_indent > indent:
                    items.append(
                        self._parse_block_node(next_indent, parent_indent=indent)
                    )
                else:
                    items.append(None)
                continue
            if "\t" in after_dash[: len(after_dash) - len(stripped)]:
                raise YamlError(
                    f"line {lineno}: tab character is not allowed after '-'"
                )
            item_indent = cur_indent + 1 + (len(after_dash) - len(stripped))
            if _is_seq_content(stripped):
                nested = self._parse_inline_nested_seq(stripped, item_indent, lineno)
                items.append(nested)
                continue
            entry = _split_mapping_entry(stripped, lineno)
            if entry is not None:
                key, raw_val = entry
                items.append(
                    self._parse_block_mapping(
                        item_indent, first_entry=(key, raw_val, lineno)
                    )
                )
            else:
                items.append(
                    self._parse_inline_value(
                        stripped,
                        lineno,
                        parent_indent=cur_indent,
                        allow_same_indent_seq=False,
                    )
                )
        return items

    def _parse_inline_nested_seq(
        self, content: str, item_indent: int, lineno: int
    ) -> list[object]:
        # Synthetic line rewind so nested `- - item` uses the standard sequence parser.
        saved = self.lines[self.pos - 1]
        self.pos -= 1
        self.lines[self.pos] = (" " * item_indent) + content
        try:
            return self._parse_block_sequence(item_indent)
        finally:
            self.lines[lineno - 1] = saved

    def _parse_inline_value(
        self,
        raw_val: str,
        lineno: int,
        *,
        parent_indent: int,
        allow_same_indent_seq: bool,
    ) -> object:
        val = raw_val.lstrip(" \t")
        if not val or val.startswith("#"):
            self._skip_blank_and_comments()
            if self.pos >= self.n:
                return None
            next_line = self.lines[self.pos]
            next_lineno = self.pos + 1
            if _is_document_marker(next_line, "...") or _is_document_marker(
                next_line, "---"
            ):
                return None
            next_indent = self._indent_of(next_line, next_lineno)
            if (
                allow_same_indent_seq
                and next_indent == parent_indent
                and _is_seq_content(next_line[next_indent:])
            ):
                return self._parse_block_sequence(next_indent)
            if next_indent > parent_indent:
                return self._parse_block_node(next_indent, parent_indent=parent_indent)
            return None

        if val[0] in ("|", ">"):
            match = BLOCK_HEADER_RE.fullmatch(val)
            if match is None:
                raise YamlError(
                    f"line {lineno}: invalid block scalar header {val!r}"
                )
            style = match.group(1)
            indent_str = match.group(2) or match.group(5)
            chomp = match.group(3) or match.group(4)
            return self._parse_block_scalar(
                style,
                int(indent_str) if indent_str else None,
                chomp,
                parent_indent,
                lineno,
            )

        if val[0] in ("[", "{"):
            return self._parse_flow_from(val, lineno, parent_indent)

        if val[0] in ("'", '"'):
            return self._parse_quoted_scalar(val, lineno, parent_indent)

        first, has_comment = _strip_inline_comment(val)
        _check_plain_scalar_syntax(first, lineno, first_line=True)
        parts = [first]
        empty_breaks = 0
        while not has_comment and self.pos < self.n:
            peek = self.lines[self.pos]
            if not peek.strip(" \t"):
                empty_breaks += 1
                self.pos += 1
                continue
            if _is_document_marker(peek, "...") or _is_document_marker(peek, "---"):
                break
            peek_indent = self._indent_of(peek, self.pos + 1)
            if peek[peek_indent] == "#":
                break
            if peek_indent <= parent_indent:
                break
            cont = peek[peek_indent:]
            cont_clean, has_comment = _strip_inline_comment(cont)
            _check_plain_scalar_syntax(cont_clean, self.pos + 1, first_line=False)
            if empty_breaks > 0:
                parts.append("\n" * empty_breaks + cont_clean)
            else:
                parts.append(" " + cont_clean)
            empty_breaks = 0
            self.pos += 1
        combined = "".join(parts)
        return _resolve_plain_scalar(combined)

    def _parse_quoted_scalar(
        self, first: str, lineno: int, parent_indent: int
    ) -> str:
        quote = first[0]
        scanner = _scan_single_quoted if quote == "'" else _scan_double_quoted
        chunks = [first]
        while True:
            buf = "\n".join(chunks)
            try:
                value, end = scanner(buf, 0, lineno)
                _check_trailing_comment(buf[end:], lineno + len(chunks) - 1)
                return value
            except YamlError as exc:
                if "unterminated" not in str(exc) or self.pos >= self.n:
                    raise
                next_line = self.lines[self.pos]
                if _is_document_marker(next_line, "...") or _is_document_marker(
                    next_line, "---"
                ):
                    raise
                if next_line.strip(" \t"):
                    next_indent = self._indent_of(next_line, self.pos + 1)
                    if next_indent <= parent_indent:
                        raise
                chunks.append(next_line)
                self.pos += 1

    def _parse_flow_from(
        self, first: str, lineno: int, parent_indent: int
    ) -> object:
        # Gather enough lines to balance flow brackets while honoring quotes/comments.
        chunks = [first]
        while True:
            joined = "\n".join(chunks)
            parser = _FlowParser(joined, lineno)
            try:
                value, end = parser.parse()
                _check_trailing_comment(joined[end:], parser.lineno)
                return value
            except YamlError as exc:
                msg = str(exc)
                if (
                    "unclosed" not in msg
                    and "unexpected end" not in msg
                    and "unterminated" not in msg
                ):
                    raise
                if self.pos >= self.n:
                    raise
                next_line = self.lines[self.pos]
                if _is_document_marker(next_line, "...") or _is_document_marker(
                    next_line, "---"
                ):
                    raise
                if next_line.strip(" \t"):
                    next_indent = self._indent_of(next_line, self.pos + 1)
                    if next_indent < parent_indent:
                        raise
                chunks.append(next_line)
                self.pos += 1

    def _parse_block_scalar(
        self,
        style: str,
        indent_indicator: int | None,
        chomp: str | None,
        parent_indent: int,
        header_lineno: int,
    ) -> str:
        if indent_indicator is not None:
            block_indent = max(parent_indent, 0) + indent_indicator
        else:
            block_indent = None
            max_blank_spaces = 0
            scan = self.pos
            while scan < self.n:
                raw = self.lines[scan]
                if _is_document_marker(raw, "...") or _is_document_marker(raw, "---"):
                    break
                if raw.strip(" ") == "":
                    if len(raw) > max_blank_spaces:
                        max_blank_spaces = len(raw)
                    scan += 1
                    continue
                leading = len(raw) - len(raw.lstrip(" "))
                if leading <= parent_indent:
                    break
                block_indent = leading
                if max_blank_spaces > block_indent:
                    raise YamlError(
                        f"line {header_lineno}: leading blank line in block scalar "
                        "has more spaces than first content line"
                    )
                break

        raw_entries: list[tuple[bool, str]] = []
        if block_indent is None:
            while self.pos < self.n and self.lines[self.pos].strip(" ") == "":
                raw_entries.append((True, ""))
                self.pos += 1
        else:
            prefix = " " * block_indent
            while self.pos < self.n:
                raw = self.lines[self.pos]
                if _is_document_marker(raw, "...") or _is_document_marker(raw, "---"):
                    break
                if raw.strip(" ") == "":
                    if len(raw) <= block_indent:
                        raw_entries.append((True, ""))
                    else:
                        raw_entries.append((False, raw[block_indent:]))
                    self.pos += 1
                elif raw.startswith(prefix):
                    raw_entries.append((False, raw[block_indent:]))
                    self.pos += 1
                else:
                    break

        trailing_empty = 0
        while raw_entries and raw_entries[-1][0]:
            raw_entries.pop()
            trailing_empty += 1

        if not raw_entries:
            return "\n" * trailing_empty if chomp == "+" else ""

        content_lines = [text for _, text in raw_entries]
        if style == "|":
            body = "\n".join(content_lines)
        else:
            body = _fold_block_lines(content_lines)

        has_final_break = (
            self.pos < self.n or self.ended_with_newline or trailing_empty > 0
        )
        if chomp == "-":
            return body
        if chomp == "+":
            trailing = trailing_empty - (
                0 if (self.pos < self.n or self.ended_with_newline) else 1
            )
            return body + "\n" * ((1 if has_final_break else 0) + max(0, trailing))
        return body + ("\n" if has_final_break else "")


def parse_yaml(text: str) -> object:
    """Parse a YAML 1.2 document strictly, rejecting malformed syntax and duplicate keys."""
    return _YamlParser(text).parse_document()


# ---------------------------------------------------------------------------
# Structural GitHub Issue Form & Chooser Contract Validators
# ---------------------------------------------------------------------------


def _is_non_empty_str(value: object) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _validate_common_form(data: object) -> tuple[dict[str, dict[str, object]], list[str]]:
    errors: list[str] = []
    fields_by_id: dict[str, dict[str, object]] = {}
    if not isinstance(data, dict):
        return fields_by_id, ["form root must be a YAML mapping"]

    if not _is_non_empty_str(data.get("name")):
        errors.append("top-level 'name' must be a non-empty string")
    if not _is_non_empty_str(data.get("description")):
        errors.append("top-level 'description' must be a non-empty string")

    labels = data.get("labels")
    if not isinstance(labels, list) or not labels or not all(
        _is_non_empty_str(item) for item in labels
    ):
        errors.append("top-level 'labels' must be a non-empty sequence of strings")

    body = data.get("body")
    if not isinstance(body, list) or not body:
        errors.append("top-level 'body' must be a non-empty sequence of field mappings")
        return fields_by_id, errors

    seen_ids: set[str] = set()
    for idx, item in enumerate(body):
        if not isinstance(item, dict):
            errors.append(f"body[{idx}] must be a mapping")
            continue
        field_type = item.get("type")
        if not isinstance(field_type, str) or field_type not in VALID_FIELD_TYPES:
            errors.append(
                f"body[{idx}] has invalid or missing type {field_type!r}"
            )
            continue
        attributes = item.get("attributes")
        if not isinstance(attributes, dict):
            errors.append(f"body[{idx}] must define an 'attributes' mapping")
            continue

        if field_type == "markdown":
            if not _is_non_empty_str(attributes.get("value")):
                errors.append(f"body[{idx}] markdown block needs non-empty attributes.value")
            if "validations" in item:
                errors.append(f"body[{idx}] markdown block must not define 'validations'")
            if "id" in item and item["id"] is not None:
                field_id = item["id"]
                if not isinstance(field_id, str) or not ID_RE.fullmatch(field_id):
                    errors.append(f"body[{idx}] has invalid id {field_id!r}")
                elif field_id in seen_ids:
                    errors.append(f"duplicate field id {field_id!r}")
                else:
                    seen_ids.add(field_id)
                    fields_by_id[field_id] = item
            continue

        field_id = item.get("id")
        if not isinstance(field_id, str) or not ID_RE.fullmatch(field_id):
            errors.append(
                f"body[{idx}] ({field_type}) must define a valid snake_case id, got {field_id!r}"
            )
            continue
        if field_id in seen_ids:
            errors.append(f"duplicate field id {field_id!r}")
        else:
            seen_ids.add(field_id)
            fields_by_id[field_id] = item

        if not _is_non_empty_str(attributes.get("label")):
            errors.append(f"field {field_id!r} must define a non-empty attributes.label")

        if "validations" in item and item["validations"] is not None:
            validations = item["validations"]
            if not isinstance(validations, dict):
                errors.append(f"field {field_id!r} validations must be a mapping")
            elif "required" in validations and not isinstance(
                validations["required"], bool
            ):
                errors.append(
                    f"field {field_id!r} validations.required must be a boolean"
                )

        if field_type == "checkboxes":
            options = attributes.get("options")
            if not isinstance(options, list) or not options:
                errors.append(
                    f"checkboxes field {field_id!r} must define non-empty attributes.options"
                )
            else:
                for opt_idx, option in enumerate(options):
                    if not isinstance(option, dict):
                        errors.append(
                            f"field {field_id!r} option[{opt_idx}] must be a mapping"
                        )
                        continue
                    if not _is_non_empty_str(option.get("label")):
                        errors.append(
                            f"field {field_id!r} option[{opt_idx}] needs non-empty label"
                        )
                    if "required" in option and not isinstance(
                        option["required"], bool
                    ):
                        errors.append(
                            f"field {field_id!r} option[{opt_idx}].required must be a boolean"
                        )

    return fields_by_id, errors


_NON_REPLACE_RE = re.compile(
    r"\b(?:"
    r"(?:(?:does|do|did|must|should|can|will|is|are)\s+not"
    r"|(?:doesn't|don't|didn't|mustn't|shouldn't|cannot|can't|won't|isn't|aren't)"
    r"|never|without|rather\s+than|instead\s+of)\s+replac(?:e|es|ing)"
    r"|not\s+replacing"
    r"|not\s+a\s+replacement\s+for"
    r")\b(?:(?!\b(?:and|but|while|whereas|replac(?:e|es|ing|ed))\b|\n\s*\n)[^.;:!?]){0,60}\breproduction\b"
    r"|\breproduction\b(?:(?!\b(?:and|but|while|whereas|replac(?:e|es|ing|ed))\b|\n\s*\n)[^.;:!?]){0,60}\b(?:"
    r"(?:must|should|will|is|are)\s+not\s+be\s+replaced"
    r"|(?:mustn't|shouldn't|won't|isn't|aren't)\s+be\s+replaced"
    r"|not\s+replaced"
    r")\b"
)


def _require_fields(
    fields_by_id: dict[str, dict[str, object]],
    required_ids: tuple[str, ...],
    errors: list[str],
) -> None:
    for field_id in required_ids:
        field = fields_by_id.get(field_id)
        if field is None:
            errors.append(f"missing required field {field_id!r}")
            continue
        if field.get("type") == "markdown":
            errors.append(
                f"required field {field_id!r} must be a user-input field, not 'markdown'"
            )
            continue
        validations = field.get("validations")
        if not isinstance(validations, dict) or validations.get("required") is not True:
            errors.append(
                f"field {field_id!r} must set validations.required to boolean true"
            )


def _require_submission_checks(
    fields_by_id: dict[str, dict[str, object]],
    errors: list[str],
    *,
    is_bug: bool,
) -> None:
    field = fields_by_id.get("submission_checks")
    if field is None:
        errors.append("missing required field 'submission_checks'")
        return
    if field.get("type") != "checkboxes":
        errors.append("field 'submission_checks' must have type 'checkboxes'")
        return
    options = field.get("attributes", {}).get("options")
    if not isinstance(options, list) or not options:
        errors.append("field 'submission_checks' must define non-empty options")
        return

    required_labels: list[str] = []
    for idx, option in enumerate(options):
        if not isinstance(option, dict):
            continue
        if option.get("required") is not True:
            errors.append(
                f"submission_checks option[{idx}] must set required to boolean true"
            )
            continue
        label = option.get("label")
        if isinstance(label, str):
            required_labels.append(label.lower())

    if not any(
        re.search(r"\broms?\b", label) and re.search(r"\bcopyright", label)
        for label in required_labels
    ):
        errors.append(
            "submission_checks must include a required option prohibiting ROMs and copyrighted assets"
        )
    if is_bug:
        if not any(
            re.search(r"\bregression\s+case\b", label)
            and _NON_REPLACE_RE.search(label)
            for label in required_labels
        ):
            errors.append(
                "bug submission_checks must include a required option affirming a regression case without replacing reproduction"
            )
    else:
        if not any(
            re.search(r"\bcase\b", label)
            and re.search(r"\bautomat(?:ion|ed)\b", label)
            and re.search(r"\bmanual[- ]only\b", label)
            for label in required_labels
        ):
            errors.append(
                "feature submission_checks must include a required option affirming tester-facing case and automation/manual-only mapping"
            )


def _validate_case_procedure_field(
    fields_by_id: dict[str, dict[str, object]],
    field_id: str,
    errors: list[str],
    *,
    is_bug: bool,
) -> None:
    field = fields_by_id.get(field_id)
    if field is None:
        return
    if field.get("type") != "textarea":
        errors.append(f"field {field_id!r} must have type 'textarea'")
    attributes = field.get("attributes")
    if not isinstance(attributes, dict):
        return
    description = attributes.get("description")
    if not _is_non_empty_str(description):
        errors.append(f"field {field_id!r} must define a non-empty attributes.description")
        return
    placeholder = attributes.get("placeholder")
    guidance = description
    if isinstance(placeholder, str):
        guidance = f"{description}\n{placeholder}"
    text = guidance.lower()

    checks: list[tuple[str, bool]] = [
        (
            "stable case ID",
            bool(re.search(r"\bstable\b", text) and re.search(r"\bcase\s+ids?\b", text)),
        ),
        (
            "supported configuration/profile",
            bool(
                re.search(
                    r"\b(?:supported\b[^.\n]*\b(?:configurations?|profiles?)"
                    r"|(?:configurations?|profiles?)\s*(?:/|or)\s*(?:profiles?|configurations?|artifacts?))\b",
                    text,
                )
            ),
        ),
        (
            "prerequisites and starting state",
            bool(
                re.search(r"\bprerequisit(?:e|es)\b", text)
                and re.search(r"\b(?:(?:clean\s+)?starting|initial)\s+state\b", text)
            ),
        ),
        (
            "exact actions and inputs",
            bool(re.search(r"\bactions?\b", text) and re.search(r"\binputs?\b", text)),
        ),
        (
            "observable result",
            bool(
                re.search(r"\bobservable\b", text)
                and re.search(r"\b(?:results?|outcomes?)\b", text)
            ),
        ),
        (
            "negative control",
            bool(re.search(r"\bnegative\s+controls?\b", text)),
        ),
        (
            "dependencies",
            bool(re.search(r"\bdependenc(?:y|ies)\b", text)),
        ),
        (
            "conflicts",
            bool(re.search(r"\bconflicts?\b", text)),
        ),
        (
            "interactions",
            bool(re.search(r"\binteractions?\b", text)),
        ),
        (
            "save expectations",
            bool(re.search(r"\bsaves?\b", text)),
        ),
        (
            "deterministic automation mapping",
            bool(
                re.search(r"\bautomat(?:ion|ed)\b", text)
                and re.search(r"\b(?:mapping|deterministic|host|rom)\b", text)
            ),
        ),
        (
            "manual-only visual/audio/UX boundary",
            bool(
                re.search(r"\bmanual[- ]only\b", text)
                and re.search(r"\bvisual\b", text)
                and re.search(r"\baudio\b", text)
                and re.search(r"\bux\b", text)
            ),
        ),
        (
            "reset and cleanup",
            bool(
                re.search(r"\breset\b", text)
                and re.search(r"\bclean[- ]?up\b", text)
            ),
        ),
        (
            "limitations and unsupported configurations",
            bool(
                re.search(r"\blimitations?\b", text)
                and re.search(r"\bunsupported\b", text)
            ),
        ),
        (
            "canonical catalog reference (#54)",
            bool(re.search(r"(?:\bissue\s+#54\b|\bissues/54\b|(?<!\w)#54\b)", text)),
        ),
    ]
    if is_bug:
        checks.append(("pre-fix negative control", bool(re.search(r"\bpre[- ]?fix\b", text))))
        checks.append(
            (
                "complements rather than replaces reproduction",
                bool(_NON_REPLACE_RE.search(text)),
            )
        )

    for name, passed in checks:
        if not passed:
            errors.append(
                f"field {field_id!r} guidance must cover {name}"
            )


def validate_feature_form_text(text: str) -> list[str]:
    try:
        data = parse_yaml(text)
    except YamlError as exc:
        return [f"malformed YAML: {exc}"]
    fields_by_id, errors = _validate_common_form(data)
    if isinstance(data, dict) and isinstance(data.get("labels"), list):
        if "enhancement" not in data["labels"]:
            errors.append("feature form labels must include 'enhancement'")
    _require_fields(
        fields_by_id,
        (
            "feature_description",
            "request_reason",
            "use_cases",
            "dependencies_conflicts",
            "configuration",
            "acceptance_criteria",
            "tester_cases",
        ),
        errors,
    )
    _require_submission_checks(fields_by_id, errors, is_bug=False)
    _validate_case_procedure_field(fields_by_id, "tester_cases", errors, is_bug=False)
    return errors


def validate_bug_form_text(text: str) -> list[str]:
    try:
        data = parse_yaml(text)
    except YamlError as exc:
        return [f"malformed YAML: {exc}"]
    fields_by_id, errors = _validate_common_form(data)
    if isinstance(data, dict) and isinstance(data.get("labels"), list):
        if "bug" not in data["labels"]:
            errors.append("bug form labels must include 'bug'")
    _require_fields(
        fields_by_id,
        (
            "commit",
            "build_config",
            "environment",
            "reproduction",
            "expected",
            "actual",
            "regression_case",
            "screenshots",
        ),
        errors,
    )
    screenshots = fields_by_id.get("screenshots")
    if screenshots is not None and screenshots.get("type") != "upload":
        errors.append("field 'screenshots' must have type 'upload'")
    _require_submission_checks(fields_by_id, errors, is_bug=True)
    _validate_case_procedure_field(fields_by_id, "regression_case", errors, is_bug=True)
    return errors


def validate_chooser_text(text: str) -> list[str]:
    try:
        data = parse_yaml(text)
    except YamlError as exc:
        return [f"malformed YAML: {exc}"]
    if not isinstance(data, dict):
        return ["template chooser root must be a YAML mapping"]

    errors: list[str] = []
    if data.get("blank_issues_enabled") is not False:
        errors.append("blank_issues_enabled must be boolean false")

    links = data.get("contact_links")
    if not isinstance(links, list) or not links:
        errors.append("contact_links must be a non-empty sequence of mappings")
        return errors

    has_discussions = False
    for idx, link in enumerate(links):
        if not isinstance(link, dict):
            errors.append(f"contact_links[{idx}] must be a mapping")
            continue
        for key in ("name", "url", "about"):
            if not _is_non_empty_str(link.get(key)):
                errors.append(f"contact_links[{idx}].{key} must be a non-empty string")
        url = link.get("url")
        if isinstance(url, str) and url.rstrip("/") == DISCUSSIONS_URL:
            has_discussions = True
    if not has_discussions:
        errors.append(
            f"contact_links must include a Discussions link to {DISCUSSIONS_URL}"
        )
    return errors


# ---------------------------------------------------------------------------
# Independent Test-Owned YAML Fixtures (decoupled from committed form spelling)
# ---------------------------------------------------------------------------

FEATURE_FIXTURE = """\
name: Feature request
description: Propose a reusable framework capability.
title: "[Feature]: "
labels: ["enhancement"]
assignees: []
body:
  - type: markdown
    attributes:
      value: |
        Describe a reusable framework capability and link https://github.com/laqieer/fireemblem8-expansion/issues/54.
  - type: textarea
    id: feature_description
    attributes:
      label: Detailed feature description
      description: Explain the behavior and integration surface.
    validations:
      required: true
  - type: textarea
    id: request_reason
    attributes:
      label: Request reason
      description: Explain why the framework should own this capability.
    validations:
      required: true
  - type: textarea
    id: use_cases
    attributes:
      label: Reusable use cases
      description: Give at least two plausible project uses.
    validations:
      required: true
  - type: textarea
    id: dependencies_conflicts
    attributes:
      label: Dependencies and conflicts
      description: List dependencies, dependents, conflicts, and shared seams.
    validations:
      required: true
  - type: textarea
    id: configuration
    attributes:
      label: Configuration and compatibility
      description: Describe default behavior, optional flags, and compatibility impact.
    validations:
      required: true
  - type: textarea
    id: acceptance_criteria
    attributes:
      label: Observable acceptance criteria
      description: List measurable outcomes and proving evidence.
    validations:
      required: true
  - type: textarea
    id: tester_cases
    attributes:
      label: Proposed tester-facing cases
      description: >
        Define at least one stable case ID linked to this issue. Include the supported
        configuration/profile or artifact; prerequisites and clean starting state; exact
        actions/inputs; observable expected result; default/disabled negative control;
        dependencies, conflicts, interactions, and save expectations;
        deterministic host/ROM automation mapping or a precise manual-only visual/audio/UX
        reason; reset/cleanup; limitations and unsupported configurations. Tracked by issue #54.
      placeholder: |
        Case ID: TC-AREA-001
        Limitations/unsupported configurations:
    validations:
      required: true
  - type: textarea
    id: non_goals
    attributes:
      label: Non-goals
      description: State related behavior outside this request.
  - type: checkboxes
    id: submission_checks
    attributes:
      label: Submission checks
      options:
        - label: I searched existing issues for duplicates.
          required: true
        - label: I proposed a stable tester-facing case with automation or manual-only mapping.
          required: true
        - label: I did not attach ROMs or copyrighted assets.
          required: true
"""

BUG_FIXTURE = """\
name: Bug report
description: Report a reproducible defect or regression.
title: "[Bug]: "
labels: ["bug"]
assignees: []
body:
  - type: markdown
    attributes:
      value: |
        Preserve failing evidence and propose a post-fix regression case tracked by
        https://github.com/laqieer/fireemblem8-expansion/issues/54.
  - type: input
    id: commit
    attributes:
      label: Commit
      description: Provide the full commit ID.
    validations:
      required: true
  - type: textarea
    id: build_config
    attributes:
      label: Detailed build configuration
      description: Include configure flags, Make overrides, locales, and feature flags.
    validations:
      required: true
  - type: textarea
    id: environment
    attributes:
      label: Environment and tools
      description: Include host OS, compiler versions, and emulator/debugger details.
    validations:
      required: true
  - type: textarea
    id: reproduction
    attributes:
      label: Reproduction steps
      description: Give the smallest deterministic sequence to the failure.
    validations:
      required: true
  - type: textarea
    id: expected
    attributes:
      label: Expected behavior
      description: State the intended observable result.
    validations:
      required: true
  - type: textarea
    id: actual
    attributes:
      label: Actual behavior
      description: State what happened instead.
    validations:
      required: true
  - type: textarea
    id: regression_case
    attributes:
      label: Proposed tester-facing regression case
      description: >
        Define a stable case ID linked to this issue. Include the supported
        configuration/profile or artifact; prerequisites and clean starting state; exact
        actions/inputs; observable post-fix result; pre-fix behavior as the negative
        control; dependencies, conflicts, interactions, and save expectations;
        deterministic host/ROM automation mapping or a precise manual-only
        visual/audio/UX reason; reset/cleanup; limitations and unsupported
        configurations. This complements rather than replaces the reproduction above.
        Tracked by issue #54.
      placeholder: |
        Case ID: TC-AREA-001
        Limitations/unsupported configurations:
    validations:
      required: true
  - type: upload
    id: screenshots
    attributes:
      label: Game screenshots
      description: Upload screenshots showing the defect.
    validations:
      required: true
  - type: textarea
    id: logs
    attributes:
      label: Logs and diagnostic evidence
      description: Add logs or debugger observations without restricted ROM data.
  - type: checkboxes
    id: submission_checks
    attributes:
      label: Submission checks
      options:
        - label: I reproduced this from a clean checkout.
          required: true
        - label: I proposed a stable post-fix regression case without replacing the deterministic reproduction.
          required: true
        - label: I did not attach ROMs or copyrighted assets.
          required: true
"""

CHOOSER_FIXTURE = """\
blank_issues_enabled: false
contact_links:
  - name: General project discussion
    url: https://github.com/laqieer/fireemblem8-expansion/discussions
    about: Use Discussions for questions and design exploration.
"""


class IssueTemplateTests(unittest.TestCase):
    def test_forms_have_required_top_level_shape_and_unique_ids(self):
        for path in (FEATURE, BUG):
            with self.subTest(path=path):
                data = parse_yaml(path.read_text(encoding="utf-8"))
                fields_by_id, errors = _validate_common_form(data)
                self.assertEqual(errors, [])
                self.assertTrue(fields_by_id)

    def test_feature_form_requires_review_contract(self):
        text = FEATURE.read_text(encoding="utf-8")
        self.assertEqual(validate_feature_form_text(text), [])

    def test_bug_form_requires_triage_evidence_and_screenshots(self):
        text = BUG.read_text(encoding="utf-8")
        self.assertEqual(validate_bug_form_text(text), [])

    def test_template_chooser_routes_unstructured_requests_to_discussions(self):
        text = CONFIG.read_text(encoding="utf-8")
        self.assertEqual(validate_chooser_text(text), [])

    def test_owned_fixtures_satisfy_contracts(self):
        self.assertEqual(validate_feature_form_text(FEATURE_FIXTURE), [])
        self.assertEqual(validate_bug_form_text(BUG_FIXTURE), [])
        self.assertEqual(validate_chooser_text(CHOOSER_FIXTURE), [])

    def test_optional_tester_cases_fails_even_with_required_true_in_placeholder(self):
        text = FEATURE_FIXTURE
        target = (
            "        Limitations/unsupported configurations:\n"
            "    validations:\n"
            "      required: true\n"
        )
        mutated = text.replace(
            target,
            (
                "        Limitations/unsupported configurations:\n"
                "        required: true\n"
                "    validations:\n"
                "      required: false\n"
            ),
            1,
        )
        self.assertNotEqual(mutated, text)
        errors = validate_feature_form_text(mutated)
        self.assertTrue(
            any("tester_cases" in err and "validations.required" in err for err in errors),
            errors,
        )

        string_true = text.replace(
            target,
            (
                "        Limitations/unsupported configurations:\n"
                "    validations:\n"
                '      required: "true"\n'
            ),
            1,
        )
        self.assertNotEqual(string_true, text)
        string_errors = validate_feature_form_text(string_true)
        self.assertTrue(
            any("tester_cases" in err and "boolean" in err for err in string_errors),
            string_errors,
        )

    def test_quoted_duplicate_field_id_fails(self):
        duplicate_block = (
            "  - type: textarea\n"
            "    id: 'non_goals'\n"
            "    attributes:\n"
            "      label: Duplicate non-goals\n"
        )
        feature_mutated = FEATURE_FIXTURE + duplicate_block
        errors = validate_feature_form_text(feature_mutated)
        self.assertTrue(
            any("duplicate field id 'non_goals'" in err for err in errors),
            errors,
        )

        bug_duplicate = (
            "  - type: textarea\n"
            '    id: "logs"\n'
            "    attributes:\n"
            "      label: Duplicate logs\n"
        )
        bug_mutated = BUG_FIXTURE + bug_duplicate
        bug_errors = validate_bug_form_text(bug_mutated)
        self.assertTrue(
            any("duplicate field id 'logs'" in err for err in bug_errors),
            bug_errors,
        )

    def test_enabled_blank_issues_fails_even_with_false_in_comment(self):
        text = CHOOSER_FIXTURE
        mutated = text.replace(
            "blank_issues_enabled: false",
            "blank_issues_enabled: true # blank_issues_enabled: false",
            1,
        )
        self.assertNotEqual(mutated, text)
        errors = validate_chooser_text(mutated)
        self.assertTrue(
            any("blank_issues_enabled" in err for err in errors),
            errors,
        )

        string_false = text.replace(
            "blank_issues_enabled: false",
            'blank_issues_enabled: "false"',
            1,
        )
        self.assertNotEqual(string_false, text)
        self.assertTrue(
            any("blank_issues_enabled" in err for err in validate_chooser_text(string_false))
        )

        missing_discussions = text.replace(
            DISCUSSIONS_URL,
            "https://github.com/laqieer/fireemblem8-expansion/issues",
            1,
        )
        self.assertNotEqual(missing_discussions, text)
        self.assertTrue(
            any("Discussions" in err for err in validate_chooser_text(missing_discussions))
        )

    def test_malformed_yaml_and_duplicate_mapping_keys_fail_explicitly(self):
        feature_text = FEATURE_FIXTURE
        bug_text = BUG_FIXTURE
        config_text = CHOOSER_FIXTURE

        malformed_feature_cases = {
            "unclosed_flow_seq": feature_text.replace(
                'labels: ["enhancement"]', 'labels: ["enhancement"', 1
            ),
            "unterminated_quote": feature_text.replace(
                'title: "[Feature]: "', 'title: "[Feature]: ', 1
            ),
            "tab_indentation": feature_text.replace(
                "    validations:\n", "\tvalidations:\n", 1
            ),
            "bad_dedent": feature_text.replace(
                "    validations:\n      required: true\n",
                "    validations:\n     required: true\n      extra: false\n",
                1,
            ),
            "duplicate_validation_key": feature_text.replace(
                "    validations:\n      required: true\n",
                "    validations:\n      required: true\n      required: false\n",
                1,
            ),
            "duplicate_flow_key": feature_text.replace(
                "    validations:\n      required: true\n",
                "    validations: {required: true, required: false}\n",
                1,
            ),
            "unescaped_colon_in_plain_scalar": feature_text.replace(
                "name: Feature request", "name: Feature: request", 1
            ),
        }
        for case_name, mutated in malformed_feature_cases.items():
            with self.subTest(surface="feature", case=case_name):
                self.assertNotEqual(mutated, feature_text)
                with self.assertRaises(YamlError):
                    parse_yaml(mutated)
                errors = validate_feature_form_text(mutated)
                self.assertTrue(
                    any(err.startswith("malformed YAML:") for err in errors),
                    errors,
                )

        malformed_bug = bug_text.replace(
            'labels: ["bug"]', 'labels: ["bug" "extra"]', 1
        )
        self.assertNotEqual(malformed_bug, bug_text)
        with self.assertRaises(YamlError):
            parse_yaml(malformed_bug)
        self.assertTrue(
            any(err.startswith("malformed YAML:") for err in validate_bug_form_text(malformed_bug))
        )

        duplicate_chooser = "blank_issues_enabled: false\n" + config_text
        with self.assertRaises(YamlError):
            parse_yaml(duplicate_chooser)
        self.assertTrue(
            any(err.startswith("malformed YAML:") for err in validate_chooser_text(duplicate_chooser))
        )

        self.assertTrue(
            any("mapping" in err for err in validate_feature_form_text("- not-a-mapping\n"))
        )
        self.assertTrue(
            any("mapping" in err for err in validate_chooser_text("- not-a-mapping\n"))
        )

    def test_missing_required_field_fails_on_feature_and_bug_forms(self):
        feature_text = FEATURE_FIXTURE
        missing_acceptance = re.sub(
            r"(?ms)^  - type: textarea\n    id: acceptance_criteria\n.*?(?=^  - type: )",
            "",
            feature_text,
            count=1,
        )
        self.assertNotEqual(missing_acceptance, feature_text)
        feature_errors = validate_feature_form_text(missing_acceptance)
        self.assertTrue(
            any("missing required field 'acceptance_criteria'" in err for err in feature_errors),
            feature_errors,
        )

        bug_text = BUG_FIXTURE
        missing_screenshots = re.sub(
            r"(?ms)^  - type: upload\n    id: screenshots\n.*?(?=^  - type: )",
            "",
            bug_text,
            count=1,
        )
        self.assertNotEqual(missing_screenshots, bug_text)
        bug_errors = validate_bug_form_text(missing_screenshots)
        self.assertTrue(
            any("missing required field 'screenshots'" in err for err in bug_errors),
            bug_errors,
        )

    def test_non_required_bug_regression_case_and_checkbox_option_fail(self):
        bug_text = BUG_FIXTURE
        target = (
            "        Limitations/unsupported configurations:\n"
            "    validations:\n"
            "      required: true\n"
        )
        optional_regression = bug_text.replace(
            target,
            (
                "        Limitations/unsupported configurations:\n"
                "        required: true\n"
                "    validations:\n"
                "      required: false # required: true\n"
            ),
            1,
        )
        self.assertNotEqual(optional_regression, bug_text)
        errors = validate_bug_form_text(optional_regression)
        self.assertTrue(
            any("regression_case" in err and "validations.required" in err for err in errors),
            errors,
        )

        optional_option = bug_text.replace(
            "        - label: I proposed a stable post-fix regression case without replacing the deterministic reproduction.\n"
            "          required: true\n",
            "        - label: I proposed a stable post-fix regression case without replacing the deterministic reproduction.\n"
            "          required: false # required: true\n",
            1,
        )
        self.assertNotEqual(optional_option, bug_text)
        option_errors = validate_bug_form_text(optional_option)
        self.assertTrue(
            any("submission_checks option" in err for err in option_errors),
            option_errors,
        )

        feature_text = FEATURE_FIXTURE
        feature_optional_option = feature_text.replace(
            "        - label: I proposed a stable tester-facing case with automation or manual-only mapping.\n"
            "          required: true\n",
            "        - label: I proposed a stable tester-facing case with automation or manual-only mapping.\n"
            "          required: false # required: true\n",
            1,
        )
        self.assertNotEqual(feature_optional_option, feature_text)
        self.assertTrue(
            any(
                "submission_checks option" in err
                for err in validate_feature_form_text(feature_optional_option)
            )
        )

    def test_weakened_case_procedure_guidance_or_screenshot_type_fails(self):
        feature_text = FEATURE_FIXTURE
        stripped_feature = re.sub(
            r"(?ms)^  - type: textarea\n    id: tester_cases\n.*?(?=^  - type: textarea\n    id: non_goals)",
            (
                "  - type: textarea\n"
                "    id: tester_cases\n"
                "    attributes:\n"
                "      label: Proposed tester-facing cases\n"
                "      description: Write test ideas here.\n"
                "      # negative control, issue #54, manual-only visual/audio/UX\n"
                "    validations:\n"
                "      required: true\n"
            ),
            feature_text,
            count=1,
        )
        self.assertNotEqual(stripped_feature, feature_text)
        feature_errors = validate_feature_form_text(stripped_feature)
        self.assertTrue(
            any("negative control" in err for err in feature_errors),
            feature_errors,
        )
        self.assertTrue(
            any("#54" in err for err in feature_errors),
            feature_errors,
        )

        bug_text = BUG_FIXTURE
        no_complement = bug_text.replace(
            "This complements rather than replaces the reproduction above.",
            "",
            1,
        )
        self.assertNotEqual(no_complement, bug_text)
        complement_errors = validate_bug_form_text(no_complement)
        self.assertTrue(
            any("complements rather than replaces reproduction" in err for err in complement_errors),
            complement_errors,
        )

        wrong_screenshot_type = bug_text.replace(
            "  - type: upload\n    id: screenshots\n",
            "  - type: textarea\n    id: screenshots\n",
            1,
        )
        self.assertNotEqual(wrong_screenshot_type, bug_text)
        self.assertTrue(
            any("screenshots" in err and "upload" in err for err in validate_bug_form_text(wrong_screenshot_type))
        )

        no_prefix_control = bug_text.replace("pre-fix", "default").replace("Pre-fix", "Default")
        self.assertNotEqual(no_prefix_control, bug_text)
        self.assertTrue(
            any("pre-fix" in err for err in validate_bug_form_text(no_prefix_control))
        )

        wrong_feature_label = feature_text.replace('labels: ["enhancement"]', 'labels: ["docs"]', 1)
        self.assertNotEqual(wrong_feature_label, feature_text)
        self.assertTrue(
            any("enhancement" in err for err in validate_feature_form_text(wrong_feature_label))
        )

        wrong_bug_label = bug_text.replace('labels: ["bug"]', 'labels: ["enhancement"]', 1)
        self.assertNotEqual(wrong_bug_label, bug_text)
        self.assertTrue(
            any("bug" in err for err in validate_bug_form_text(wrong_bug_label))
        )

    def test_case_procedure_requires_dependencies_conflicts_interactions_and_saves_independently(
        self,
    ):
        phrase = "dependencies, conflicts, interactions, and save expectations"
        topic_removals = {
            "dependencies": ("conflicts, interactions, and save expectations", ("dependencies",)),
            "conflicts": ("dependencies, interactions, and save expectations", ("conflicts",)),
            "interactions": ("dependencies, conflicts, and save expectations", ("interactions",)),
            "save_expectations": (
                "dependencies, conflicts, and interactions",
                ("save expectations",),
            ),
            "only_interactions": (
                "interactions and save expectations",
                ("dependencies", "conflicts"),
            ),
        }
        surfaces = (
            ("feature", FEATURE_FIXTURE, "tester_cases", validate_feature_form_text),
            ("bug", BUG_FIXTURE, "regression_case", validate_bug_form_text),
        )
        for surface, fixture, field_id, validator in surfaces:
            for case_name, (replacement, expected_missing) in topic_removals.items():
                with self.subTest(surface=surface, case=case_name):
                    mutated = fixture.replace(phrase, replacement, 1)
                    self.assertNotEqual(mutated, fixture)
                    errors = validator(mutated)
                    for topic in expected_missing:
                        self.assertTrue(
                            any(field_id in err and topic in err for err in errors),
                            errors,
                        )
                    self.assertEqual(len(errors), len(expected_missing), errors)

            with self.subTest(surface=surface, case="equivalent_singular_and_hyphenated"):
                reworded = fixture.replace(
                    phrase,
                    "dependency, conflict, and feature-interaction notes with saves",
                    1,
                )
                self.assertNotEqual(reworded, fixture)
                self.assertEqual(validator(reworded), [])

    def test_equivalent_yaml_formatting_and_equivalent_wording_pass(self):
        feature_text = FEATURE_FIXTURE
        reformatted_feature = (
            feature_text.replace('labels: ["enhancement"]', "labels: [enhancement]", 1)
            .replace("    id: tester_cases\n", "    'id': \"tester_cases\"\n", 1)
            .replace(
                "    validations:\n      required: true\n",
                "    validations: { required: true } # mandatory\n",
                1,
            )
        )
        self.assertIn("labels: [enhancement]", reformatted_feature)
        self.assertIn("validations: { required: true } # mandatory", reformatted_feature)
        self.assertEqual(validate_feature_form_text(reformatted_feature), [])

        reworded_feature = re.sub(
            r"(?ms)(^  - type: textarea\n    id: tester_cases\n    attributes:\n      label: Proposed tester-facing cases\n).*?(^    validations:\n      required: true\n)",
            (
                r"\1"
                "      description: >-\n"
                "        Provide at least one stable case ID linked to this issue.\n"
                "        State the supported build profile or artifact, clean starting state and\n"
                "        prerequisites, exact inputs and actions, observable expected outcome,\n"
                "        disabled negative control, dependencies, conflicts, interactions and save\n"
                "        compatibility, automated host/ROM test mapping or a specific manual-only\n"
                "        visual, audio, or UX justification, cleanup and reset steps, and known\n"
                "        limitations or unsupported build profiles.\n"
                "        Canonical catalog: https://github.com/laqieer/fireemblem8-expansion/issues/54.\n"
                r"\2"
            ),
            feature_text,
            count=1,
        )
        self.assertNotEqual(reworded_feature, feature_text)
        self.assertEqual(validate_feature_form_text(reworded_feature), [])

        bug_text = BUG_FIXTURE
        reformatted_bug = bug_text.replace(
            'labels: ["bug"]',
            "labels:\n- 'bug' # bug triage label",
            1,
        ).replace(
            "This complements rather than replaces the reproduction above.",
            "This is in addition to and does not replace the reproduction steps above.",
            1,
        )
        self.assertNotEqual(reformatted_bug, bug_text)
        self.assertEqual(validate_bug_form_text(reformatted_bug), [])

        config_text = CHOOSER_FIXTURE
        reformatted_config = (
            "---\n"
            + config_text.replace(
                "blank_issues_enabled: false",
                "'blank_issues_enabled': false # enforce forms",
                1,
            ).replace(
                f"url: {DISCUSSIONS_URL}",
                f'url: "{DISCUSSIONS_URL}/"',
                1,
            )
            + "...\n"
        )
        self.assertEqual(validate_chooser_text(reformatted_config), [])

    def test_next_line_values_explicit_block_indents_and_json_root_parse_and_validate(self):
        cases = {
            "next_line_bool": ("blank_issues_enabled:\n  false\n", {"blank_issues_enabled": False}),
            "next_line_seq_item": ("labels:\n  -\n    enhancement\n", {"labels": ["enhancement"]}),
            "next_line_block_scalar": (
                "description:\n  |\n    hello\n    world\n",
                {"description": "hello\nworld\n"},
            ),
            "explicit_indent_mapping": (
                "description:\n  |2\n  hello\n  world\n",
                {"description": "hello\nworld\n"},
            ),
            "explicit_indent_leading_spaces": (
                "description:\n  |2\n    hello\n    world\n",
                {"description": "  hello\n  world\n"},
            ),
            "explicit_indent_nested_mapping": (
                "x:\n  description:\n    |2\n    hello\n",
                {"x": {"description": "hello\n"}},
            ),
            "explicit_indent_next_line_seq": (
                "labels:\n  -\n    |2\n    hello\n",
                {"labels": ["hello\n"]},
            ),
            "explicit_indent_root": ("|2\n  hello\n", "hello\n"),
            "next_line_flow_seq": (
                'labels:\n  ["enhancement"]\n',
                {"labels": ["enhancement"]},
            ),
            "next_line_quoted": ('title:\n  "[Feature]: "\n', {"title": "[Feature]: "}),
            "next_line_flow_map": (
                "validations:\n  { required: true }\n",
                {"validations": {"required": True}},
            ),
        }
        for name, (doc, expected) in cases.items():
            with self.subTest(case=name):
                self.assertEqual(parse_yaml(doc), expected)

        feature_text = FEATURE_FIXTURE
        next_line_feature = (
            feature_text.replace('labels: ["enhancement"]', "labels:\n  -\n    enhancement", 1)
            .replace('title: "[Feature]: "', 'title:\n  "[Feature]: "', 1)
            .replace(
                "description: Propose a reusable framework capability.",
                "description:\n  |\n    Propose a reusable\n    framework capability.",
                1,
            )
            .replace(
                "    validations:\n      required: true\n",
                "    validations:\n      { required: true }\n",
                1,
            )
        )
        self.assertNotEqual(next_line_feature, feature_text)
        self.assertEqual(validate_feature_form_text(next_line_feature), [])

        next_line_flow_feature = feature_text.replace(
            'labels: ["enhancement"]', 'labels:\n  ["enhancement"]', 1
        )
        self.assertNotEqual(next_line_flow_feature, feature_text)
        self.assertEqual(validate_feature_form_text(next_line_flow_feature), [])

        config_text = CHOOSER_FIXTURE
        next_line_config = config_text.replace(
            "blank_issues_enabled: false", "blank_issues_enabled:\n  false", 1
        )
        self.assertNotEqual(next_line_config, config_text)
        self.assertEqual(validate_chooser_text(next_line_config), [])

        json_chooser_single = (
            '{"blank_issues_enabled": false, "contact_links": ['
            '{"name": "General project discussion", '
            f'"url": "{DISCUSSIONS_URL}", '
            '"about": "Use Discussions for questions."}]}\n'
        )
        self.assertEqual(validate_chooser_text(json_chooser_single), [])

        json_chooser_multiline = (
            "{\n"
            '  "blank_issues_enabled": false,\n'
            '  "contact_links": [\n'
            "    {\n"
            '      "name": "General project discussion",\n'
            f'      "url": "{DISCUSSIONS_URL}",\n'
            '      "about": "Use Discussions for questions."\n'
            "    }\n"
            "  ]\n"
            "}\n"
        )
        self.assertEqual(validate_chooser_text(json_chooser_multiline), [])

    def test_multiline_sequence_items_parse_cleanly(self):
        cases = {
            "block_scalar_item": (
                "labels:\n  - |-\n    enhancement\n",
                {"labels": ["enhancement"]},
            ),
            "explicit_indent_seq_item": (
                "labels:\n  - |2\n    enhancement\n",
                {"labels": ["enhancement\n"]},
            ),
            "multiline_plain_item": (
                "items:\n  - hello\n    world\n",
                {"items": ["hello world"]},
            ),
            "multiline_double_quoted_item": (
                'items:\n  - "hello\n    world"\n',
                {"items": ["hello world"]},
            ),
            "multiline_single_quoted_item": (
                "items:\n  - 'hello\n    world'\n",
                {"items": ["hello world"]},
            ),
            "escaped_newline_double_quoted_item": (
                'items:\n  - "enhance\\\n    ment"\n',
                {"items": ["enhancement"]},
            ),
            "next_line_multiline_double_quoted": (
                'title:\n  "hello\n  world"\n',
                {"title": "hello world"},
            ),
        }
        for name, (doc, expected) in cases.items():
            with self.subTest(case=name):
                self.assertEqual(parse_yaml(doc), expected)

        mutated = FEATURE_FIXTURE.replace(
            'labels: ["enhancement"]', "labels:\n  - |-\n    enhancement", 1
        )
        self.assertNotEqual(mutated, FEATURE_FIXTURE)
        self.assertEqual(validate_feature_form_text(mutated), [])

    def test_invalid_comment_continuations_and_forbidden_indicators_raise_yaml_error(self):
        invalid_docs = {
            "comment_terminated_mapping_scalar": (
                "name: Feature request # comment\n  garbage_invalid_yaml\n"
            ),
            "comment_terminated_seq_mapping_scalar": (
                "contact_links:\n"
                "  - name: General project discussion # c\n"
                "      garbage_invalid_yaml\n"
            ),
            "comment_on_plain_continuation": "description: Foo\n  bar # comment\n  baz\n",
            "leading_pipe_key_root": "|bogus: 1\n",
            "leading_gt_key_root": ">bogus: 1\n",
            "leading_pipe_key_mapping": "name: ok\n|bogus: 1\n",
            "leading_gt_key_mapping": "name: ok\n>bogus: 1\n",
            "flow_leading_pipe": 'labels: ["enhancement", |]\n',
            "flow_leading_gt": "[>]\n",
            "flow_leading_pipe_word": "[|bogus]\n",
            "flow_map_leading_pipe": "{|bogus: 1}\n",
            "flow_leading_dash_space": 'labels: ["enhancement", - bogus]\n',
            "flow_bare_dash": 'labels: ["enhancement", -]\n',
            "flow_dash_newline": 'labels: ["enhancement", -\n  bogus]\n',
        }
        for name, doc in invalid_docs.items():
            with self.subTest(case=name):
                with self.assertRaises(YamlError):
                    parse_yaml(doc)

        bad_feature = FEATURE_FIXTURE.replace(
            "name: Feature request",
            "name: Feature request # comment\n  garbage_invalid_yaml",
            1,
        )
        self.assertNotEqual(bad_feature, FEATURE_FIXTURE)
        self.assertTrue(
            any(err.startswith("malformed YAML:") for err in validate_feature_form_text(bad_feature))
        )

        bad_config = CHOOSER_FIXTURE.replace(
            "name: General project discussion",
            "name: General project discussion # c\n      garbage_invalid_yaml",
            1,
        )
        self.assertNotEqual(bad_config, CHOOSER_FIXTURE)
        self.assertTrue(
            any(err.startswith("malformed YAML:") for err in validate_chooser_text(bad_config))
        )

        self.assertEqual(
            parse_yaml("labels: [-1, -2.5, -flag]\n"),
            {"labels": [-1, -2.5, "-flag"]},
        )

    def test_comments_require_preceding_whitespace_in_block_and_flow_contexts(self):
        invalid_docs = {
            "block_double_quoted_no_space": 'title: "[Feature]: "# comment\n',
            "block_single_quoted_no_space": "title: '[Feature]: '# comment\n",
            "block_seq_quoted_no_space": 'labels:\n  - "enhancement"# comment\n',
            "block_multiline_quoted_no_space": 'title: "hello\n  world"# comment\n',
            "block_after_flow_seq_no_space": 'labels: ["enhancement"]# comment\n',
            "block_after_flow_map_no_space": "validations: {required: true}# comment\n",
            "flow_seq_after_double_quoted": 'labels: ["enhancement"# comment\n]\n',
            "flow_seq_after_single_quoted": "labels: ['enhancement'# comment\n]\n",
            "flow_seq_after_open_bracket": 'labels: [# comment\n"enhancement"]\n',
            "flow_seq_after_comma": 'labels: ["enhancement",# comment\n"bug"]\n',
            "flow_seq_after_nested_seq": "labels: [[1]# comment\n]\n",
            "flow_seq_after_nested_map": "labels: [{a: 1}# comment\n]\n",
            "flow_seq_hash_plain": "labels: [#fff]\n",
            "flow_map_after_open_brace": "{# comment\na: 1}\n",
            "flow_map_after_quoted_key": '{"a"# comment\n: 1}\n',
            "flow_map_after_plain_colon": "{a:# comment\n1}\n",
            "flow_map_after_colon": '{"a":# comment\n1}\n',
            "flow_map_after_quoted_value": '{"a": "b"# comment\n}\n',
            "flow_map_after_comma": '{"a": "b",# comment\n"c": "d"}\n',
            "flow_map_after_nested_seq": '{"a": [1]# comment\n}\n',
        }
        for name, doc in invalid_docs.items():
            with self.subTest(case=name):
                with self.assertRaises(YamlError):
                    parse_yaml(doc)

        bad_title_form = FEATURE_FIXTURE.replace(
            'title: "[Feature]: "', 'title: "[Feature]: "# comment', 1
        )
        self.assertNotEqual(bad_title_form, FEATURE_FIXTURE)
        self.assertTrue(
            any(
                err.startswith("malformed YAML:")
                for err in validate_feature_form_text(bad_title_form)
            )
        )

        bad_flow_form = FEATURE_FIXTURE.replace(
            'labels: ["enhancement"]', 'labels: ["enhancement"# comment\n]', 1
        )
        self.assertNotEqual(bad_flow_form, FEATURE_FIXTURE)
        self.assertTrue(
            any(
                err.startswith("malformed YAML:")
                for err in validate_feature_form_text(bad_flow_form)
            )
        )

        valid_docs = {
            "block_double_quoted_space": (
                'title: "[Feature]: " # comment\n',
                {"title": "[Feature]: "},
            ),
            "block_double_quoted_tab": (
                'title: "[Feature]: "\t# comment\n',
                {"title": "[Feature]: "},
            ),
            "block_single_quoted_space": (
                "title: '[Feature]: ' # comment\n",
                {"title": "[Feature]: "},
            ),
            "block_after_flow_seq_space": (
                'labels: ["enhancement"] # comment\n',
                {"labels": ["enhancement"]},
            ),
            "block_after_flow_map_space": (
                "validations: {required: true} # comment\n",
                {"validations": {"required": True}},
            ),
            "flow_seq_space_comment": (
                'labels: ["enhancement" # comment\n]\n',
                {"labels": ["enhancement"]},
            ),
            "flow_seq_tab_comment": (
                'labels: ["enhancement"\t# comment\n]\n',
                {"labels": ["enhancement"]},
            ),
            "flow_seq_newline_comment": (
                'labels: ["enhancement"\n# comment\n]\n',
                {"labels": ["enhancement"]},
            ),
            "flow_seq_open_and_comma_space_comments": (
                'labels: [ # open\n"enhancement", # comma\n]\n',
                {"labels": ["enhancement"]},
            ),
            "flow_map_space_comments": (
                'validations: { # open\n"required": true # value\n}\n',
                {"validations": {"required": True}},
            ),
            "plain_hash_in_flow": (
                "labels: [foo#bar]\n",
                {"labels": ["foo#bar"]},
            ),
            "plain_hash_in_block": (
                "title: foo#bar\n",
                {"title": "foo#bar"},
            ),
        }
        for name, (doc, expected) in valid_docs.items():
            with self.subTest(case=name):
                self.assertEqual(parse_yaml(doc), expected)

        good_title_form = FEATURE_FIXTURE.replace(
            'title: "[Feature]: "', 'title: "[Feature]: " # comment', 1
        )
        self.assertEqual(validate_feature_form_text(good_title_form), [])

        good_flow_form = FEATURE_FIXTURE.replace(
            'labels: ["enhancement"]', 'labels: ["enhancement" # comment\n]', 1
        )
        self.assertEqual(validate_feature_form_text(good_flow_form), [])

    def test_raw_forbidden_control_characters_rejected_while_escapes_preserved(self):
        for ch in ("\x00", "\x01", "\x1f"):
            with self.subTest(surface="feature", codepoint=f"U+{ord(ch):04X}"):
                bad_feature = FEATURE_FIXTURE.replace(
                    "name: Feature request", f"name: Feature{ch}request", 1
                )
                self.assertNotEqual(bad_feature, FEATURE_FIXTURE)
                with self.assertRaises(YamlError):
                    parse_yaml(bad_feature)
                errors = validate_feature_form_text(bad_feature)
                self.assertTrue(
                    any(err.startswith("malformed YAML:") for err in errors),
                    errors,
                )

            with self.subTest(surface="bug", codepoint=f"U+{ord(ch):04X}"):
                bad_bug = BUG_FIXTURE.replace(
                    "name: Bug report", f"name: Bug{ch}report", 1
                )
                self.assertNotEqual(bad_bug, BUG_FIXTURE)
                with self.assertRaises(YamlError):
                    parse_yaml(bad_bug)
                errors = validate_bug_form_text(bad_bug)
                self.assertTrue(
                    any(err.startswith("malformed YAML:") for err in errors),
                    errors,
                )

            with self.subTest(surface="chooser", codepoint=f"U+{ord(ch):04X}"):
                bad_chooser = CHOOSER_FIXTURE.replace(
                    "name: General project discussion",
                    f"name: General{ch}discussion",
                    1,
                )
                self.assertNotEqual(bad_chooser, CHOOSER_FIXTURE)
                with self.assertRaises(YamlError):
                    parse_yaml(bad_chooser)
                errors = validate_chooser_text(bad_chooser)
                self.assertTrue(
                    any(err.startswith("malformed YAML:") for err in errors),
                    errors,
                )

        forbidden_samples = (
            "\x00",
            "\x01",
            "\x08",
            "\x0b",
            "\x0c",
            "\x0e",
            "\x1f",
            "\x7f",
            "\x80",
            "\x84",
            "\x86",
            "\x9f",
            "\ud800",
            "\udfff",
            "\ufffe",
            "\uffff",
        )
        for ch in forbidden_samples:
            with self.subTest(raw_char=f"U+{ord(ch):04X}"):
                with self.assertRaises(YamlError):
                    parse_yaml(f"name: a{ch}b\n")
                with self.assertRaises(YamlError):
                    parse_yaml(f'title: "a{ch}b"\n')
                with self.assertRaises(YamlError):
                    parse_yaml(f"description: |\n  a{ch}b\n")
                with self.assertRaises(YamlError):
                    parse_yaml(f"name: ok # {ch}\n")

        self.assertEqual(
            parse_yaml('title: "\\0\\x01\\u001f"\n'),
            {"title": "\x00\x01\x1f"},
        )
        escaped_feature = FEATURE_FIXTURE.replace(
            'title: "[Feature]: "', 'title: "[Feature]: \\0\\x01\\u001f"', 1
        )
        self.assertNotEqual(escaped_feature, FEATURE_FIXTURE)
        self.assertEqual(validate_feature_form_text(escaped_feature), [])

        self.assertEqual(
            parse_yaml("title: \"a\tb\u0085c\u00a0d\ud7ffe\ue000f\ufffdg\U0010ffff\"\n"),
            {"title": "a\tb\u0085c\u00a0d\ud7ffe\ue000f\ufffdg\U0010ffff"},
        )

    def test_out_of_range_and_surrogate_unicode_escapes_raise_yaml_error(self):
        for escape in ("\\U00110000", "\\UFFFFFFFF", "\\uD800", "\\uDFFF", "\\U0000D800"):
            with self.subTest(escape=escape):
                with self.assertRaises(YamlError):
                    parse_yaml(f'title: "{escape}"\n')

        bad_unicode = FEATURE_FIXTURE.replace(
            'title: "[Feature]: "', 'title: "\\U00110000"', 1
        )
        self.assertNotEqual(bad_unicode, FEATURE_FIXTURE)
        errors = validate_feature_form_text(bad_unicode)
        self.assertTrue(
            any(err.startswith("malformed YAML:") for err in errors),
            errors,
        )

        self.assertEqual(
            parse_yaml('title: "\\x41\\u0042\\uD7FF\\uE000\\U0001F600\\U0010FFFF"\n'),
            {"title": "AB\ud7ff\ue000\U0001f600\U0010ffff"},
        )

    def test_flow_multiline_scalars_blank_line_folding_and_plain_continuations(self):
        cases = {
            "flow_escaped_newline_quoted": (
                'labels: [\n  "enhance\\\n  ment"\n]\n',
                {"labels": ["enhancement"]},
            ),
            "flow_multiline_double_quoted": (
                'labels: [\n  "hello\n  world"\n]\n',
                {"labels": ["hello world"]},
            ),
            "flow_multiline_single_quoted": (
                "labels: [\n  'hello\n  world'\n]\n",
                {"labels": ["hello world"]},
            ),
            "flow_plain_blank_line": (
                "labels: [\n  foo\n\n  bar\n]\n",
                {"labels": ["foo\nbar"]},
            ),
            "flow_plain_two_blank_lines": (
                "labels: [\n  foo   \n\n\n  bar\n]\n",
                {"labels": ["foo\n\nbar"]},
            ),
            "block_double_quoted_trailing_ws_before_blank": (
                'a: "hello   \n\n  world"\n',
                {"a": "hello\nworld"},
            ),
            "block_single_quoted_trailing_ws_before_blank": (
                "a: 'hello   \n\n  world'\n",
                {"a": "hello\nworld"},
            ),
            "flow_double_quoted_trailing_ws_before_blank": (
                'labels: [\n  "hello   \n\n  world"\n]\n',
                {"labels": ["hello\nworld"]},
            ),
            "double_quoted_escaped_trailing_space": (
                'a: "hello\\ \n  world"\n',
                {"a": "hello  world"},
            ),
            "double_quoted_escaped_space_plus_plain_space": (
                'a: "hello\\  \n  world"\n',
                {"a": "hello  world"},
            ),
            "double_quoted_escaped_backslash_before_space": (
                'a: "hello\\\\ \n  world"\n',
                {"a": "hello\\ world"},
            ),
            "double_quoted_escaped_space_before_blank_line": (
                'a: "hello\\ \n\n  world"\n',
                {"a": "hello \nworld"},
            ),
            "double_quoted_blank_line_after_escaped_newline": (
                'a: "foo\\\n\n  bar"\n',
                {"a": "foo\nbar"},
            ),
            "double_quoted_ws_blank_line_after_escaped_newline": (
                'a: "foo\\\n  \n  bar"\n',
                {"a": "foo\nbar"},
            ),
            "double_quoted_two_blank_lines_after_escaped_newline": (
                'a: "foo\\\n\n\n  bar"\n',
                {"a": "foo\n\nbar"},
            ),
            "double_quoted_spaces_before_escaped_newline": (
                'a: "foo  \\\n  bar"\n',
                {"a": "foo  bar"},
            ),
            "flow_blank_line_after_escaped_newline": (
                'labels: [\n  "foo\\\n\n  bar"\n]\n',
                {"labels": ["foo\nbar"]},
            ),
            "plain_continuation_leading_percent": (
                "description: Achieve\n  %100 coverage\n",
                {"description": "Achieve %100 coverage"},
            ),
            "plain_continuation_leading_dash_space": (
                "description: Foo\n  - bar\n",
                {"description": "Foo - bar"},
            ),
        }
        for name, (doc, expected) in cases.items():
            with self.subTest(case=name):
                self.assertEqual(parse_yaml(doc), expected)

        with self.assertRaises(YamlError):
            parse_yaml("description: Foo\n  bar: baz\n")
        with self.assertRaises(YamlError):
            parse_yaml("description: Foo\n  : bar\n")

        flow_feature = FEATURE_FIXTURE.replace(
            'labels: ["enhancement"]',
            'labels: [\n  "enhance\\\n  ment"\n]',
            1,
        )
        self.assertNotEqual(flow_feature, FEATURE_FIXTURE)
        self.assertEqual(validate_feature_form_text(flow_feature), [])

    def test_markdown_block_cannot_have_validations_or_satisfy_required_field(self):
        feature_text = FEATURE_FIXTURE
        markdown_acceptance = re.sub(
            r"(?ms)^  - type: textarea\n    id: acceptance_criteria\n.*?(?=^  - type: )",
            (
                "  - type: markdown\n"
                "    id: acceptance_criteria\n"
                "    attributes:\n"
                "      value: Provide observable acceptance criteria.\n"
                "    validations:\n"
                "      required: true\n"
            ),
            feature_text,
            count=1,
        )
        self.assertNotEqual(markdown_acceptance, feature_text)
        errors = validate_feature_form_text(markdown_acceptance)
        self.assertTrue(
            any("markdown block must not define 'validations'" in err for err in errors),
            errors,
        )
        self.assertTrue(
            any("acceptance_criteria" in err and "markdown" in err for err in errors),
            errors,
        )

        markdown_without_validations = re.sub(
            r"(?ms)^  - type: textarea\n    id: acceptance_criteria\n.*?(?=^  - type: )",
            (
                "  - type: markdown\n"
                "    id: acceptance_criteria\n"
                "    attributes:\n"
                "      value: Provide observable acceptance criteria.\n"
            ),
            feature_text,
            count=1,
        )
        no_val_errors = validate_feature_form_text(markdown_without_validations)
        self.assertTrue(
            any("acceptance_criteria" in err and "markdown" in err for err in no_val_errors),
            no_val_errors,
        )

        intro_with_validations = feature_text.replace(
            "  - type: markdown\n    attributes:\n",
            "  - type: markdown\n    validations:\n      required: true\n    attributes:\n",
            1,
        )
        self.assertNotEqual(intro_with_validations, feature_text)
        intro_errors = validate_feature_form_text(intro_with_validations)
        self.assertTrue(
            any("markdown block must not define 'validations'" in err for err in intro_errors),
            intro_errors,
        )

    def test_case_procedure_plurals_issue_54_boundary_and_local_non_replacement(self):
        feature_text = FEATURE_FIXTURE
        plural_feature = re.sub(
            r"(?ms)(^  - type: textarea\n    id: tester_cases\n    attributes:\n      label: Proposed tester-facing cases\n).*?(^    validations:\n      required: true\n)",
            (
                r"\1"
                "      description: >-\n"
                "        Define stable case IDs linked to this issue. Include supported configurations\n"
                "        and supported profiles, prerequisites and initial state, exact actions and inputs,\n"
                "        observable outcomes, disabled negative controls, dependencies, conflicts,\n"
                "        interactions, and save expectations,\n"
                "        deterministic automation mapping or a manual-only visual, audio, and UX boundary,\n"
                "        reset and cleanup, and limitations with unsupported profiles.\n"
                "        Canonical catalog: https://github.com/laqieer/fireemblem8-expansion/issues/54.\n"
                r"\2"
            ),
            feature_text,
            count=1,
        )
        self.assertNotEqual(plural_feature, feature_text)
        self.assertEqual(validate_feature_form_text(plural_feature), [])

        issue_540_url = plural_feature.replace(
            "Canonical catalog: https://github.com/laqieer/fireemblem8-expansion/issues/54.",
            "Canonical catalog: https://github.com/laqieer/fireemblem8-expansion/issues/540.",
            1,
        )
        self.assertNotEqual(issue_540_url, plural_feature)
        url_errors = validate_feature_form_text(issue_540_url)
        self.assertTrue(any("#54" in err for err in url_errors), url_errors)

        issue_540_hash = feature_text.replace("issue #54.", "issue #540.", 1)
        self.assertNotEqual(issue_540_hash, feature_text)
        hash_errors = validate_feature_form_text(issue_540_hash)
        self.assertTrue(any("#54" in err for err in hash_errors), hash_errors)

        bug_text = BUG_FIXTURE
        for valid_clause in (
            "This must not replace the reproduction above.",
            "Do not replace the reproduction steps above.",
        ):
            with self.subTest(valid_clause=valid_clause):
                mutated = bug_text.replace(
                    "This complements rather than replaces the reproduction above.",
                    valid_clause,
                    1,
                )
                self.assertNotEqual(mutated, bug_text)
                self.assertEqual(validate_bug_form_text(mutated), [])

        for invalid_clause in (
            "This replaces the reproduction above and sits alongside expected behavior.",
            "This must not replace the logs. It replaces the reproduction above.",
            "Do not replace screenshots, and replace the reproduction above.",
        ):
            with self.subTest(invalid_clause=invalid_clause):
                mutated = bug_text.replace(
                    "This complements rather than replaces the reproduction above.",
                    invalid_clause,
                    1,
                )
                self.assertNotEqual(mutated, bug_text)
                errors = validate_bug_form_text(mutated)
                self.assertTrue(
                    any("complements rather than replaces reproduction" in err for err in errors),
                    errors,
                )

    def test_module_runs_standalone_without_third_party_yaml(self):
        script = inspect.cleandoc(
            """
            import importlib.abc
            import sys

            repo_root = sys.argv[1]

            class BlockYaml(importlib.abc.MetaPathFinder):
                def find_spec(self, fullname, path=None, target=None):
                    if fullname == "yaml" or fullname.startswith("yaml."):
                        raise ModuleNotFoundError("yaml dependency blocked")
                    return None

            sys.modules.pop("yaml", None)
            sys.meta_path.insert(0, BlockYaml())
            sys.path = [repo_root] + [entry for entry in sys.path if entry]

            import tests.workflows.test_issue_templates as mod

            assert mod.validate_feature_form_text(mod.FEATURE.read_text(encoding="utf-8")) == []
            assert mod.validate_bug_form_text(mod.BUG.read_text(encoding="utf-8")) == []
            assert mod.validate_chooser_text(mod.CONFIG.read_text(encoding="utf-8")) == []
            print("STDLIB_OK")
            """
        )
        completed = subprocess.run(
            [sys.executable, "-I", "-S", "-c", script, str(ROOT)],
            check=False,
            capture_output=True,
            text=True,
        )
        self.assertEqual(completed.returncode, 0, completed.stderr)
        self.assertEqual(completed.stdout, "STDLIB_OK\n")


if __name__ == "__main__":
    unittest.main()

