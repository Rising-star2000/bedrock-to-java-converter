"""JSONC (JSON with Comments and Trailing Commas) parser for Bedrock addon files."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any


class JsoncParseError(ValueError):
    """Raised when a Bedrock JSON/JSONC file cannot be parsed."""

    def __init__(self, message: str, source: str = "<string>") -> None:
        super().__init__(f"{source}: {message}")
        self.source = source


def strip_jsonc(text: str) -> str:
    """Strip BOM, // line comments, /* */ block comments, and trailing commas.

    Preserves string literals accurately so URLs (e.g. "https://...") and
    escaped quotes inside strings are untouched.
    """
    if text.startswith("\ufeff"):
        text = text[1:]

    out: list[str] = []
    i = 0
    n = len(text)
    in_string = False
    escape = False

    while i < n:
        ch = text[i]
        nxt = text[i + 1] if i + 1 < n else ""

        if in_string:
            out.append(ch)
            if escape:
                escape = False
            elif ch == "\\":
                escape = True
            elif ch == '"':
                in_string = False
            i += 1
            continue

        if ch == '"':
            in_string = True
            out.append(ch)
            i += 1
        elif ch == "/" and nxt == "/":
            i += 2
            while i < n and text[i] not in ("\n", "\r"):
                i += 1
        elif ch == "/" and nxt == "*":
            i += 2
            while i + 1 < n and not (text[i] == "*" and text[i + 1] == "/"):
                if text[i] == "\n":
                    out.append("\n")
                i += 1
            i += 2
        else:
            out.append(ch)
            i += 1

    # Second pass: remove trailing commas before '}' or ']' outside strings.
    cleaned = "".join(out)
    result: list[str] = []
    i = 0
    m = len(cleaned)
    in_string = False
    escape = False
    while i < m:
        ch = cleaned[i]
        if in_string:
            result.append(ch)
            if escape:
                escape = False
            elif ch == "\\":
                escape = True
            elif ch == '"':
                in_string = False
            i += 1
            continue

        if ch == '"':
            in_string = True
            result.append(ch)
            i += 1
        elif ch == ",":
            j = i + 1
            while j < m and cleaned[j] in (" ", "\t", "\r", "\n"):
                j += 1
            if j < m and cleaned[j] in ("}", "]"):
                i += 1
                continue
            result.append(ch)
            i += 1
        else:
            result.append(ch)
            i += 1

    return "".join(result)


def parse_jsonc(text: str, source: str = "<string>") -> Any:
    """Parse a JSONC string into Python data structures."""
    stripped = strip_jsonc(text)
    if not stripped.strip():
        raise JsoncParseError("Empty JSON content", source=source)
    try:
        return json.loads(stripped)
    except json.JSONDecodeError as exc:
        raise JsoncParseError(
            f"JSON decode error at line {exc.lineno}, column {exc.colno}: {exc.msg}",
            source=source,
        ) from exc


def load_jsonc_file(path: Path) -> Any:
    """Read and parse a JSONC file from disk using UTF-8 (with latin-1 fallback)."""
    try:
        raw = path.read_text(encoding="utf-8-sig")
    except UnicodeDecodeError:
        raw = path.read_text(encoding="latin-1")
    return parse_jsonc(raw, source=str(path))
