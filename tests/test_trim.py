"""Tests for trimming docstrings."""

import inspect

import pytest

from slimify._trim import trim_docstring, trim_text

SECTIONS = {
    "google": """
        Args:
            name: Who to greet,
                on two lines.

            language: After a blank line.

        Returns:
            The greeting.
    """,
    "numpy": """
        Parameters
        ----------
        name : str
            Who to greet.

        Returns
        -------
        str
            The greeting.
    """,
    "sphinx": """
        :param name: Who to greet,
            on two lines.
        :param str language: A code.
        :type name: str
        :returns: The greeting.
        :raises ValueError: Sometimes.
    """,
}


@pytest.mark.parametrize("style", SECTIONS)
def test_removes_api_sections(style: str) -> None:
    """The description stays, and each style of section goes."""
    text = f"Greet someone.\n\n        In a friendly way.\n{SECTIONS[style]}"
    assert trim_text(text) == "Greet someone.\n\n        In a friendly way."


@pytest.mark.parametrize("style", ["google", "sphinx"])
def test_keeps_text_after_sections(style: str) -> None:
    """Trimming goes on where the section ends, not at the end of the docstring."""
    example = "        Example:\n            greet('Ada')"
    text = f"Greet someone.\n{SECTIONS[style].rstrip()}\n\n{example}\n"
    assert trim_text(text) == f"Greet someone.\n\n{example}"


def test_keeps_other_numpy_sections() -> None:
    """Notes and examples help in an editor."""
    text = inspect.cleandoc(
        """Greet.

        Returns
        -------
        str

        Notes
        -----
        Friendly.
        """
    )
    assert trim_text(text) == "Greet.\n\nNotes\n-----\nFriendly."


@pytest.mark.parametrize(
    "text",
    [
        "Greet someone.",
        "Greet someone.\n\n    With more text.\n    ",
        "Returns:\n    On the first line it is the summary.",
        "Greet.\n\nArgs:\n\nNothing is indented here.",
        "Greet.\n\nReturns: a greeting, in a sentence.",
        "Greet.\n\nThe returns\nare great.",
        "Greet.\n\n    Example:\n        greet()",
    ],
)
def test_leaves_other_text_alone(text: str) -> None:
    """Without a section, not even whitespace changes."""
    assert trim_text(text) == text


@pytest.mark.parametrize("quotes", ['"""', "'''", 'r"""'])
def test_keeps_the_quotes(quotes: str) -> None:
    """A literal stays a literal of the same kind."""
    literal = f"{quotes}Do.\n\nArgs:\n    a: One.\n{quotes[-3:]}"
    assert trim_docstring(literal) == f"{quotes}Do.{quotes[-3:]}"


@pytest.mark.parametrize(
    "literal",
    [
        pytest.param('"Do.\\n\\nArgs:\\n    a: One."', id="single quotes"),
        pytest.param('"""Do "it"\n\nArgs:\n    a: One.\n"""', id="ends in a quote"),
        pytest.param('"""Do.\\n\nArgs:\n    a.\\nb\n"""', id="escaped newlines"),
        pytest.param('"""Do."""\n"""\nArgs:\n    a: One.\n"""', id="two literals"),
    ],
)
def test_leaves_difficult_literals_alone(literal: str) -> None:
    """If cutting the source could change the text that stays, it is not cut."""
    assert trim_docstring(literal) == literal
