"""Run every example in the documentation, and compare what it shows.

The .console files hold commands with their output. Run the tests with the variable
UPDATE_EXAMPLES set to write the current output to them.
"""

import argparse
import os
import re
import shlex
from collections.abc import Iterator
from pathlib import Path

import pytest

from slimify import cli
from slimify._source import slim_source
from slimify.settings import KEYS, Docstrings, Level, load_settings
from tests.usage.files import prepare

HERE = Path(__file__).parent
ROOT = HERE.parent.parent
DOCS = ROOT / "docs"
EXAMPLES = sorted(HERE.glob("*.console"))

# Sizes differ a little between versions of the library that compresses.
NUMBER = re.compile(r"\d+(?:\.\d+)?(?= k?B\b|%| in )")


def run(command: str, capsys: pytest.CaptureFixture[str]) -> str:
    """Run a command such as `NAME=value slimify slim ...` and return its output."""
    words = shlex.split(command)
    with pytest.MonkeyPatch.context() as patch:
        while "=" in words[0]:
            patch.setenv(*words.pop(0).split("=", 1))
        assert words.pop(0) == "slimify"
        cli.main(words)
    captured = capsys.readouterr()
    return (captured.out + captured.err).replace("\\", "/")


def compare(shown: str, actual: str) -> None:
    """Compare output, and allow a small difference in sizes."""
    assert re.sub(r" +", " ", NUMBER.sub("N", actual)) == re.sub(
        r" +", " ", NUMBER.sub("N", shown)
    )
    numbers = [[float(n) for n in NUMBER.findall(text)] for text in (shown, actual)]
    assert numbers[1] == pytest.approx(numbers[0], rel=0.05, abs=1)


def split(text: str) -> Iterator[tuple[str, str]]:
    """Yield each command with the output that follows it."""
    for part in re.split(r"^\$ ", text, flags=re.MULTILINE)[1:]:
        command, _, output = part.partition("\n")
        yield command, output


def check(text: str, capsys: pytest.CaptureFixture[str]) -> str:
    """Run the commands in a text, and return the text with their real output."""
    results = [(command, shown, run(command, capsys)) for command, shown in split(text)]
    if "UPDATE_EXAMPLES" not in os.environ:
        for _, shown, actual in results:
            compare(shown.strip(), actual.strip())
    return "\n".join(f"$ {command}\n{actual}" for command, _, actual in results)


@pytest.mark.parametrize("example", EXAMPLES, ids=lambda path: path.stem)
def test_console_example(
    example: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """The commands work, and print what the documentation says."""
    prepare(tmp_path)
    monkeypatch.chdir(tmp_path)
    text = example.read_text(encoding="utf-8")
    actual = check(text, capsys)
    if "UPDATE_EXAMPLES" in os.environ:
        example.write_text(actual, encoding="utf-8", newline="\n")


def test_readme(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """The README can't include files, so its own text is run."""
    prepare(tmp_path)
    monkeypatch.chdir(tmp_path)
    text = (ROOT / "README.md").read_text(encoding="utf-8")
    blocks = re.findall(r"```console\n(.*?)```", text, flags=re.DOTALL)
    assert blocks
    for block in blocks:
        check(block, capsys)


def test_readme_links_work_on_pypi() -> None:
    """Relative links break there."""
    text = (ROOT / "README.md").read_text(encoding="utf-8")
    links = re.findall(r"\]\(([^)]+)\)", text)
    assert links
    assert all(link.startswith("https://") for link in links)


def test_configuration_examples(tmp_path: Path) -> None:
    """Both files hold the same settings, and show every key."""
    for name in ("slimify.toml", "pyproject.toml"):
        prepare(tmp_path / name, name)
    one, other = (
        load_settings(directory=tmp_path / name, environ={})
        for name in ("slimify.toml", "pyproject.toml")
    )
    assert one == other
    assert one.level is Level.COMMENTS
    text = (HERE / "slimify.toml").read_text(encoding="utf-8")
    assert re.findall(r"^[\w-]+", text, flags=re.MULTILINE) == list(KEYS)


@pytest.mark.parametrize("docstrings", Docstrings)
def test_code_examples(docstrings: Docstrings) -> None:
    """The code after slimming is what slimify makes of the original."""
    source = (HERE / "docstrings" / "original.txt").read_text(encoding="utf-8")
    result = slim_source(source.encode(), comments=True, docstrings=docstrings)
    path = HERE / "docstrings" / f"{docstrings}.txt"
    if "UPDATE_EXAMPLES" in os.environ:
        path.write_text(result.decode(), encoding="utf-8", newline="\n")
    assert result.decode() == path.read_text(encoding="utf-8")


def test_every_example_is_shown() -> None:
    """An example that no page includes is not worth keeping."""
    pages = "\n".join(path.read_text(encoding="utf-8") for path in DOCS.glob("*.md"))
    included = set(re.findall(r'--8<-- "tests/usage/([^":]+)', pages))
    files = {path.relative_to(HERE).as_posix() for path in HERE.rglob("*.console")}
    files |= {path.relative_to(HERE).as_posix() for path in HERE.rglob("*.toml")}
    files |= {
        path.relative_to(HERE).as_posix() for path in HERE.glob("docstrings/*.txt")
    }
    assert files <= included
    assert all((HERE / name).exists() for name in included)


def test_every_option_is_documented() -> None:
    """The reference has a section for each command, with all of its options."""
    text = (DOCS / "reference.md").read_text(encoding="utf-8")
    sections = dict(
        re.findall(r"^## `slimify (\w+)`\n(.*?)(?=^## |\Z)", text, re.M | re.S)
    )
    parser = cli.build_parser()
    [commands] = [
        action
        for action in parser._actions
        if isinstance(action, argparse._SubParsersAction)
    ]
    assert list(sections) == list(commands.choices)
    for name, command in commands.choices.items():
        options = {o for action in command._actions for o in action.option_strings}
        documented = set(re.findall(r"`(--?[a-z][a-z-]*)", sections[name]))
        assert documented == options - {"-h", "--help"}, name


def test_every_setting_is_documented() -> None:
    """Each key has a row with its variable."""
    text = (DOCS / "configuration.md").read_text(encoding="utf-8")
    for key, name in KEYS.items():
        assert f"| `{key}` | `SLIMIFY_{name.upper()}` |" in text
