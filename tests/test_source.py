"""Tests for the removal of single comments and docstrings."""

import ast
import io
import sysconfig
import tokenize
from pathlib import Path

import pytest
from hypothesis import given
from hypothesis import strategies as st

from slimify._source import CannotSlimError, is_same_program, slim_source
from slimify.settings import Docstrings


def without_comments(source: str) -> str:
    """Remove comments only."""
    return slim_source(
        source.encode(), comments=True, docstrings=Docstrings.KEEP
    ).decode()


def without_docstrings(source: str) -> str:
    """Remove docstrings only."""
    return slim_source(
        source.encode(), comments=False, docstrings=Docstrings.REMOVE
    ).decode()


def trimmed(source: str) -> str:
    """Trim docstrings only."""
    return slim_source(
        source.encode(), comments=False, docstrings=Docstrings.TRIM
    ).decode()


@pytest.mark.parametrize(
    ("before", "after"),
    [
        pytest.param("# note\nx = 1\n", "\nx = 1\n", id="own line"),
        pytest.param("x = 1  # note\n", "x = 1\n", id="end of line"),
        pytest.param("x = 1  # note", "x = 1", id="no newline at the end"),
        pytest.param("if x:\n    # note\n    y\n", "if x:\n\n    y\n", id="indented"),
        pytest.param("if x:\n# note\n    y\n", "if x:\n\n    y\n", id="outdented"),
        pytest.param("x = [\n    1,  # one\n]\n", "x = [\n    1,\n]\n", id="in a list"),
        pytest.param("import os  # noqa: F401\n", "import os\n", id="noqa"),
        pytest.param("x = f()  # type: ignore\n", "x = f()\n", id="type: ignore"),
        pytest.param("x = 1  # pragma: no cover\n", "x = 1\n", id="pragma"),
        pytest.param("# %%\nx\n", "\nx\n", id="cell marker"),
        pytest.param("# only\n", "\n", id="nothing but a comment"),
        pytest.param("x = 'é'  # note\n", "x = 'é'\n", id="after wide characters"),
        pytest.param("x  # a # b\n", "x\n", id="hash in a comment"),
        pytest.param("x = 1\n\n\n# end\n", "x = 1\n\n\n\n", id="end of file"),
    ],
)
def test_removes_comment(before: str, after: str) -> None:
    """The comment is gone, and nothing else is."""
    assert without_comments(before) == after


@pytest.mark.parametrize(
    "source",
    [
        pytest.param("x = '# not a comment'\n", id="string"),
        pytest.param('x = """\n# not a comment\n"""\n', id="multiline string"),
        pytest.param("x = f'{y} # {z}'\n", id="f-string"),
        pytest.param("x = '''a\\\n# b'''\n", id="escaped newline"),
        pytest.param("#!/usr/bin/env python\nx\n", id="shebang"),
        pytest.param("# -*- coding: utf-8 -*-\nx\n", id="encoding"),
        pytest.param("#!/bin/python\n# coding: utf-8\nx\n", id="encoding on line 2"),
        pytest.param("# Copyright 2026 Ada\n\n# All rights.\nx\n", id="copyright"),
        pytest.param("# SPDX-License-Identifier: MIT\nx\n", id="SPDX"),
        pytest.param("x\n\n# Taken from y,\n# BSD licence.\nz\n", id="vendored code"),
        pytest.param("# slimify: skip-file\nx  # note\n", id="skipped file"),
        pytest.param("x  # slimify: keep\n", id="kept line"),
        pytest.param("", id="empty file"),
    ],
)
def test_leaves_alone(source: str) -> None:
    """What is not a comment stays, and so does what a file can't do without."""
    assert without_comments(source) == source


def test_licence_does_not_protect_other_comments() -> None:
    """Only the notice stays."""
    source = "# Copyright Ada\nx\n# note\ny\n"
    assert without_comments(source) == "# Copyright Ada\nx\n\ny\n"


@pytest.mark.parametrize(
    ("before", "after"),
    [
        pytest.param('"""Doc."""\nx = 1\n', "\nx = 1\n", id="module"),
        pytest.param('"""Doc."""\n', "\n", id="module with nothing else"),
        pytest.param(
            'def f():\n    """Doc."""\n    return 1\n',
            "def f():\n\n    return 1\n",
            id="function",
        ),
        pytest.param(
            'async def f():\n    """Doc."""\n    return 1\n',
            "async def f():\n\n    return 1\n",
            id="async function",
        ),
        pytest.param(
            "class A:\n    'Doc.'\n    x = 1\n",
            "class A:\n\n    x = 1\n",
            id="class",
        ),
        pytest.param(
            'def f():\n    """Doc.\n\n    More.\n    """\n    return 1\n',
            "def f():\n\n\n\n\n    return 1\n",
            id="several lines",
        ),
        pytest.param(
            'def f():\n    """Doc."""\n', "def f():\n    pass\n", id="only a docstring"
        ),
        pytest.param(
            'def f():\n    """Doc.\n    """\n\nx\n',
            "def f():\n    pass\n\n\nx\n",
            id="only a docstring of several lines",
        ),
        pytest.param('def f(): "Doc."\n', "def f(): pass\n", id="on one line"),
        pytest.param(
            'def f(): "Doc."; return 1\n', "def f(): pass; return 1\n", id="semicolon"
        ),
        pytest.param(
            'def f():\n    "Doc."\n    "Other."\n',
            'def f():\n    pass\n    "Other."\n',
            id="the next string does not become the docstring",
        ),
        pytest.param(
            'def f():\n    ("A"\n     "B")\n    return 1\n',
            "def f():\n\n\n    return 1\n",
            id="in parentheses",
        ),
        pytest.param(
            'def f():\n    """Doc."""  # note\n    return 1\n',
            "def f():\n    # note\n    return 1\n",
            id="with a comment behind it",
        ),
        pytest.param(
            '"""Doc."""\nfrom __future__ import annotations\n',
            "\nfrom __future__ import annotations\n",
            id="before a future import",
        ),
        pytest.param(
            'def é(): "É"; return "é"\n', 'def é(): pass; return "é"\n', id="wide"
        ),
    ],
)
def test_removes_docstring(before: str, after: str) -> None:
    """The docstring is gone, and every other line keeps its number."""
    assert without_docstrings(before) == after
    assert after.count("\n") == before.count("\n")


@pytest.mark.parametrize(
    "source",
    [
        pytest.param('x = """Not a docstring."""\n', id="assigned string"),
        pytest.param('x = 1\n"""About x."""\n', id="string after an attribute"),
        pytest.param('def f():\n    f"""{x}"""\n', id="f-string"),
        pytest.param('def f():\n    b"""x"""\n', id="bytes"),
        pytest.param(
            '"""Usage: x"""\nprint(__doc__)\n', id="module that shows its own"
        ),
        pytest.param(
            '@click.command()\ndef f():\n    """Help."""\n    run()\n', id="click"
        ),
        pytest.param(
            '@app.command\ndef f():\n    """Help."""\n    run()\n', id="typer"
        ),
        pytest.param(
            'def f():  # slimify: keep\n    """Doc."""\n    run()\n', id="kept item"
        ),
        pytest.param(
            'def f():\n    """Doc."""  # slimify: keep\n    run()\n',
            id="kept docstring",
        ),
        pytest.param('def f():\n    """a\n    b"""; run()\n', id="would move code"),
    ],
)
def test_keeps_docstring(source: str) -> None:
    """Other strings stay, and so do docstrings that the package shows."""
    assert without_docstrings(source) == source


def test_trims_docstring_in_place() -> None:
    """The sections go, and the code after the docstring keeps its line."""
    before = (
        "def f(a):\n"
        '    """Do it.\n'
        "\n"
        "    Args:\n"
        "        a: One.\n"
        '    """\n'
        "    return a\n"
    )
    after = 'def f(a):\n    """Do it."""\n\n\n\n\n    return a\n'
    assert trimmed(before) == after


@pytest.mark.parametrize("docstrings", Docstrings)
@pytest.mark.parametrize("encoding", ["utf-8", "utf-8-sig", "latin-1"])
@pytest.mark.parametrize("newline", ["\n", "\r\n"])
def test_keeps_encoding_and_line_endings(
    docstrings: Docstrings, encoding: str, newline: str
) -> None:
    """A file is written back the way that it was read."""
    name = "latin-1" if encoding == "latin-1" else "utf-8"
    text = (
        f"# coding: {name}\n"
        "def f(a):\n"
        '    """É.\n\n    Args:\n        a: One.\n    """\n'
        "    return 'é'  # é\n"
    )
    source = text.replace("\n", newline).encode(encoding)
    result = slim_source(source, comments=True, docstrings=docstrings)
    decoded = result.decode(encoding)
    assert len(result) < len(source)
    assert result.startswith(b"\xef\xbb\xbf") == (encoding == "utf-8-sig")
    assert decoded.count(newline) == text.count("\n") == decoded.count("\n")
    assert decoded.endswith(f"    return 'é'{newline}")


@pytest.mark.parametrize("source", [b"print 'hello'\n", b"x = 1\ry = 2\n", b"\xff = 1"])
def test_refuses_what_it_does_not_understand(source: bytes) -> None:
    """Such a file has to stay as it is."""
    with pytest.raises(CannotSlimError):
        slim_source(source, comments=True, docstrings=Docstrings.REMOVE)


@pytest.mark.parametrize(
    ("before", "after"),
    [
        pytest.param(b"x = 1", b"x = 2", id="other value"),
        pytest.param(b"x = 1\ny = 2", b"x = 1\n\ny = 2", id="other line"),
        pytest.param(b"x = 1", b"x = (", id="broken"),
        pytest.param(b"def f():\n 'a'\n 'b'", b"def f():\n\n 'b'", id="new docstring"),
        pytest.param(
            b"'a'; from __future__ import annotations",
            b"pass; from __future__ import annotations",
            id="late future import",
        ),
    ],
)
def test_notices_another_program(before: bytes, after: bytes) -> None:
    """The check behind every change is not fooled."""
    assert is_same_program(before, before, docstrings=Docstrings.REMOVE)
    assert not is_same_program(before, after, docstrings=Docstrings.REMOVE)


STATEMENTS = st.sampled_from(
    [
        "x = 1",
        "x = '# no'",
        'x = """\n  # no\n"""',
        "x = [\n    1,\n  2]",
        "def f(a):\n    '''Doc # no.'''\n    return a",
        "class A:\n    'Doc.'",
        "if x:\n\ty = f'{x}#'",
        "x = 1 + \\\n    2",
    ]
)
COMMENTS = st.text(
    st.characters(exclude_categories=["C", "Zl", "Zp"]), max_size=12
).map("  #{}".format)


@given(st.lists(st.tuples(STATEMENTS, COMMENTS, COMMENTS)), st.sampled_from(Docstrings))
def test_any_program_stays_the_same(
    parts: list[tuple[str, str, str]], docstrings: Docstrings
) -> None:
    """Whatever is combined, comments go and the program stays."""
    source = "\n".join(
        f"{alone.strip()}\n{code}{behind}" for code, alone, behind in parts
    )
    result = slim_source(source.encode(), comments=True, docstrings=docstrings)
    assert is_same_program(source.encode(), result, docstrings=docstrings)
    assert slim_source(result, comments=True, docstrings=docstrings) == result
    left = [
        token.string
        for token in tokenize.generate_tokens(io.StringIO(result.decode()).readline)
        if token.type == tokenize.COMMENT
    ]
    assert not [text for text in left if "slimify" not in text and text.isascii()]


STDLIB = sorted(Path(sysconfig.get_paths()["stdlib"]).glob("*.py"))


@pytest.mark.parametrize("docstrings", [Docstrings.TRIM, Docstrings.REMOVE])
def test_standard_library_stays_the_same(docstrings: Docstrings) -> None:
    """Real code of every style is slimmed without falling back to the original."""
    assert len(STDLIB) > 100
    before = after = 0
    for path in STDLIB:
        source = path.read_bytes()
        result = slim_source(source, comments=True, docstrings=docstrings)
        assert result.count(b"\n") == source.count(b"\n"), path
        ast.parse(result)
        before += len(source)
        after += len(result)
    assert after < before * 0.9
