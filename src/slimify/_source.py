"""Remove comments and docstrings from the source of a module.

Code is never regenerated. The exact characters to remove are cut from the source,
and every line keeps its number, so tracebacks still match the repository.
"""

import ast
import io
import re
import tokenize
import warnings
from collections.abc import Iterator

from slimify._references import parse
from slimify._trim import trim_docstring
from slimify.settings import Docstrings

CODING = re.compile(r"^[ \t\f]*#.*?coding[:=]")
LICENCE = re.compile(r"copyright|licen[cs]e|spdx-|\(c\)\s*\d{4}|©", re.IGNORECASE)
DIRECTIVE = re.compile(r"#\s*slimify:\s*(keep|skip-file)\b")
# Click and Typer show the docstrings of these functions as help.
COMMAND_DECORATORS = frozenset({"callback", "command", "group"})

Documented = ast.Module | ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef


class CannotSlimError(Exception):
    """The source can't be changed safely, so it has to stay as it is."""


def slim_source(source: bytes, *, comments: bool, docstrings: Docstrings) -> bytes:
    """Return the source without comments, docstrings or both.

    Raises `CannotSlimError` if the result would not be the same program.

    >>> slim_source(b"x = 1  # one", comments=True, docstrings=Docstrings.KEEP)
    b'x = 1'
    """
    tree = parse(source)
    if tree is None:
        msg = "this Python version can't parse it"
        raise CannotSlimError(msg)
    try:
        encoding, _ = tokenize.detect_encoding(io.BytesIO(source).readline)
        text = source.decode(encoding)
        if "\r" in text.replace("\r\n", "\n"):
            msg = "it has old Mac line endings"
            raise CannotSlimError(msg)
        lines = text.split("\n")
        found = list(_find_comments(text))
        directives = {
            line: match[1]
            for line, column in found
            if (match := DIRECTIVE.match(lines[line - 1][column:]))
        }
        if "skip-file" in directives.values():
            return source

        if comments:
            _remove_comments(lines, found, kept=set(directives))
        if docstrings is not Docstrings.KEEP:
            _edit_docstrings(lines, tree, docstrings, protected=set(directives))
        result = "\n".join(lines).encode(encoding)
        if not is_same_program(source, result, docstrings=docstrings):
            msg = "the result would not be the same program"
            raise CannotSlimError(msg)
    except (SyntaxError, tokenize.TokenError, UnicodeError, RecursionError) as error:
        msg = f"it can't be read: {error}"
        raise CannotSlimError(msg) from error
    return result


def split_source(source: bytes) -> tuple[bytes, bytes, bytes] | None:
    """Return the source, without comments, and without docstrings either.

    This is for measuring, so it takes every comment and docstring out, also the ones
    that slimming would keep. Returns None for source that can't be parsed.

    >>> split_source(b"'Doc.'; x = 1  # one")
    (b"'Doc.'; x = 1  # one", b"'Doc.'; x = 1", b'; x = 1')
    """
    tree = parse(source)
    if tree is None:
        return None
    try:
        encoding, _ = tokenize.detect_encoding(io.BytesIO(source).readline)
        text = source.decode(encoding)
        if "\r" in text.replace("\r\n", "\n"):
            return None
        lines = text.split("\n")
        for number, column in _find_comments(text):
            lines[number - 1] = lines[number - 1][:column].rstrip()
        without_comments = "\n".join(lines).encode(encoding)
        docstrings = filter(None, map(_get_docstring, _documented_nodes(tree)))
        for node in sorted(docstrings, key=lambda node: -node.lineno):
            first, last = node.lineno - 1, (node.end_lineno or 0) - 1
            before = lines[first][: _column(lines[first], node.col_offset)]
            after = lines[last][_column(lines[last], node.end_col_offset or 0) :]
            lines[first : last + 1] = [before + after]
        return source, without_comments, "\n".join(lines).encode(encoding)
    except (SyntaxError, tokenize.TokenError, UnicodeError, RecursionError):
        return None


def is_same_program(before: bytes, after: bytes, *, docstrings: Docstrings) -> bool:
    """Tell whether two sources have the same syntax tree, on the same lines.

    Differences in docstrings are ignored, unless `docstrings` says to keep them.
    """
    old, new = parse(before), parse(after)
    if old is None or new is None:
        return False
    if docstrings is Docstrings.KEEP:
        return ast.dump(old, include_attributes=True) == ast.dump(
            new, include_attributes=True
        )
    try:
        # Finds what the parser lets through, such as a late __future__ import.
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            compile(after, "<slimmed>", "exec", dont_inherit=True)
    except (SyntaxError, ValueError):
        return False
    for tree in (old, new):
        for node in _documented_nodes(tree):
            _drop_docstring(node)
    return ast.dump(old) == ast.dump(new) and _line_numbers(old) == _line_numbers(new)


def _find_comments(text: str) -> Iterator[tuple[int, int]]:
    """Yield the line, counted from 1, and column where each comment starts."""
    for token in tokenize.generate_tokens(io.StringIO(text).readline):
        if token.type == tokenize.COMMENT:
            yield token.start


def _remove_comments(
    lines: list[str], found: list[tuple[int, int]], kept: set[int]
) -> None:
    kept = kept | _licence_lines(lines, found)
    for number, column in found:
        line = lines[number - 1]
        if (
            number in kept
            or (number == 1 and line.startswith("#!"))
            or (number <= 2 and CODING.match(line))
        ):
            continue
        ending = "\r" if line.endswith("\r") else ""
        lines[number - 1] = line[:column].rstrip() + ending


def _licence_lines(lines: list[str], found: list[tuple[int, int]]) -> set[int]:
    """Return the lines of comments that hold a licence or copyright notice.

    A notice at the top of a file often has several paragraphs, so everything up to
    the first line of code belongs to it.
    """
    alone = {n for n, column in found if not lines[n - 1][:column].strip()}
    blocks: list[list[int]] = []
    for number, _ in found:
        follows = blocks and blocks[-1][-1] == number - 1
        if follows and {number, number - 1} <= alone:
            blocks[-1].append(number)
        else:
            blocks.append([number])

    header = []
    for number, line in enumerate(lines, 1):
        if number in alone:
            header.append(number)
        elif line.strip():
            break
    blocks.append(header)
    return {
        number
        for block in blocks
        if LICENCE.search("\n".join(lines[n - 1] for n in block))
        for number in block
    }


def _edit_docstrings(
    lines: list[str], tree: ast.Module, docstrings: Docstrings, protected: set[int]
) -> None:
    uses_own_docstring = any(
        isinstance(node, ast.Name) and node.id == "__doc__" for node in ast.walk(tree)
    )
    edits = []
    for node in _documented_nodes(tree):
        docstring = _get_docstring(node)
        if docstring is None or (isinstance(node, ast.Module) and uses_own_docstring):
            continue
        if not isinstance(node, ast.Module):
            header = range(node.lineno, docstring.lineno + 1)
            if _is_command(node) or not protected.isdisjoint(header):
                continue
        if protected & {docstring.lineno, docstring.end_lineno}:
            continue
        edits.append((docstring, _can_be_cut(node)))

    # From the end, so that an edit doesn't move the ones that are still to come.
    for docstring, can_be_cut in sorted(edits, key=lambda edit: -edit[0].lineno):
        _edit_docstring(lines, docstring, docstrings, can_be_cut=can_be_cut)


def _edit_docstring(
    lines: list[str], docstring: ast.stmt, docstrings: Docstrings, *, can_be_cut: bool
) -> None:
    first, last = docstring.lineno - 1, (docstring.end_lineno or 0) - 1
    crlf = lines[first].endswith("\r")
    block = "\n".join(line.removesuffix("\r") for line in lines[first : last + 1])
    start = _column(lines[first], docstring.col_offset)
    tail = lines[last].removesuffix("\r")
    after = tail[_column(tail, docstring.end_col_offset or 0) :]
    before, literal = block[:start], block[start : len(block) - len(after)]

    # Nothing else than a comment may follow, or the next statement would move.
    alone = not after.strip() or after.lstrip().startswith("#")
    if docstrings is Docstrings.TRIM:
        replacement = trim_docstring(literal) if alone else literal
    elif alone and can_be_cut and not before.strip():
        replacement, after = "", after.lstrip()
    else:
        replacement = "pass" if alone or first == last else literal
    if replacement == literal:
        return

    new = f"{before}{replacement}{after}".rstrip().split("\n")
    new += [""] * (last - first + 1 - len(new))
    lines[first : last + 1] = [line + "\r" for line in new] if crlf else new


def _column(line: str, offset: int) -> int:
    """Turn the offset that `ast` gives, in UTF-8 bytes, into one in characters."""
    return len(line.encode()[:offset].decode())


def _documented_nodes(tree: ast.Module) -> Iterator[Documented]:
    for node in ast.walk(tree):
        if isinstance(node, Documented):
            yield node


def _is_string(node: ast.stmt) -> bool:
    return (
        isinstance(node, ast.Expr)
        and isinstance(node.value, ast.Constant)
        and isinstance(node.value.value, str)
    )


def _get_docstring(node: Documented) -> ast.stmt | None:
    return node.body[0] if node.body and _is_string(node.body[0]) else None


def _can_be_cut(node: Documented) -> bool:
    """Tell whether the docstring can go without leaving `pass` in its place.

    A second string would become the new docstring, and a function needs a body.
    """
    if len(node.body) == 1:
        return isinstance(node, ast.Module)
    return not _is_string(node.body[1])


def _is_command(node: ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef) -> bool:
    for decorator in node.decorator_list:
        target = decorator.func if isinstance(decorator, ast.Call) else decorator
        name = target.attr if isinstance(target, ast.Attribute) else None
        name = target.id if isinstance(target, ast.Name) else name
        if name in COMMAND_DECORATORS:
            return True
    return False


def _drop_docstring(node: Documented) -> None:
    if _get_docstring(node):
        del node.body[0]
    while node.body and isinstance(node.body[0], ast.Pass):
        del node.body[0]


def _line_numbers(tree: ast.Module) -> list[int]:
    return [node.lineno for node in ast.walk(tree) if isinstance(node, ast.stmt)]
