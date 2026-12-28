"""Trim the parts of docstrings that API documentation is made from."""

import ast
import re

NAMES = (
    r"args|arguments|parameters|params|other parameters|keyword args|"
    r"keyword arguments|attributes|returns?|yields?|receives|raises|warns"
)
GOOGLE_SECTION = re.compile(rf"\s*({NAMES})\s*:\s*", re.IGNORECASE)
NUMPY_SECTION = re.compile(rf"\s*({NAMES})\s*", re.IGNORECASE)
UNDERLINE = re.compile(r"\s*-{3,}\s*")
SPHINX_FIELD = re.compile(
    r"\s*:(param|parameter|arg|argument|key|keyword|type|returns?|rtype|raises?|"
    r"except|exception|yields?|ytype|var|ivar|cvar|vartype)\b[^:]*:.*"
)


def trim_docstring(literal: str) -> str:
    """Trim a docstring that is written as a string literal, quotes included.

    The literal is returned as it is when there is nothing to trim, or when trimming
    the source and trimming the string that it stands for don't agree.
    """
    quotes = re.match(r"[rRuU]?(\"\"\"|''')", literal)
    if quotes is None:
        return literal
    body = literal[quotes.end() : -3]
    trimmed = trim_text(body)
    if trimmed == body:
        return literal
    result = f"{quotes[0]}{trimmed}{quotes[1]}"
    try:
        if ast.literal_eval(result) != trim_text(ast.literal_eval(literal)):
            return literal
    except (SyntaxError, ValueError):
        return literal
    return result


def trim_text(text: str) -> str:
    """Remove sections in Google, NumPy and Sphinx style from the text of a docstring.

    >>> trim_text("Add numbers.\\n\\nArgs:\\n    a: One.\\n\\nExample:\\n    add(1)")
    'Add numbers.\\n\\nExample:\\n    add(1)'
    """
    lines = text.split("\n")
    kept = lines[:1]
    index = 1
    while index < len(lines):
        end = _section_end(lines, index)
        if end is None:
            kept.append(lines[index])
            index += 1
        else:
            index = end
    return text if len(kept) == len(lines) else "\n".join(kept).rstrip()


def _section_end(lines: list[str], start: int) -> int | None:
    """Return the line after the section that starts here, or None if none does."""
    line = lines[start]
    if (
        NUMPY_SECTION.fullmatch(line)
        and start + 1 < len(lines)
        and UNDERLINE.fullmatch(lines[start + 1])
    ):
        for index in range(start + 2, len(lines)):
            title = lines[index - 1].strip()
            if UNDERLINE.fullmatch(lines[index]) and title:
                return index - 1
        return len(lines)

    is_field = SPHINX_FIELD.fullmatch(line) is not None
    if not is_field and not GOOGLE_SECTION.fullmatch(line):
        return None
    index = start + 1
    while index < len(lines) and (
        not lines[index].strip() or _indent(lines[index]) > _indent(line)
    ):
        index += 1
    has_content = any(entry.strip() for entry in lines[start + 1 : index])
    return index if is_field or has_content else None


def _indent(line: str) -> int:
    return len(line) - len(line.lstrip())
