"""Tests for measuring what a wheel is made of."""

import zlib
from pathlib import Path

import pytest

from slimify._source import split_source
from slimify.inspection import Category
from slimify.makeup import Kind, Part, measure_wheel
from slimify.settings import Settings
from tests.demo import build_wheel


def parts_of(wheel: Path, settings: Settings | None = None) -> dict[str, Part]:
    """Return the parts by name."""
    return {part.kind.value: part for part in measure_wheel(wheel, settings).parts}


def test_parts_add_up_to_the_wheel(tmp_path: Path) -> None:
    """Every byte is counted once."""
    wheel = build_wheel(tmp_path)
    makeup = measure_wheel(wheel)
    assert makeup.size == wheel.stat().st_size
    assert sum(part.size for part in makeup.parts) == makeup.size
    assert sum(part.installed_size for part in makeup.parts) == makeup.installed_size
    assert all(part.size >= 0 for part in makeup.parts)
    sizes = [part.size for part in makeup.parts]
    assert sizes == sorted(sizes, reverse=True)


@pytest.mark.parametrize(
    ("path", "kind"),
    [
        ("greetings/fast.cpython-312-x86_64-linux-gnu.so", Kind.COMPILED),
        ("greetings.libs/libx-1a2b.so.3", Kind.COMPILED),
        ("greetings/fast.pyd", Kind.COMPILED),
        ("greetings/core.pyi", Kind.STUBS),
        ("greetings/model.bin", Kind.DATA),
        ("greetings-1.0.data/scripts/run.py", Kind.DATA),
        ("greetings-1.0.dist-info/licenses/LICENSE.py", Kind.METADATA),
        ("greetings/tests/more.csv", Category.TESTS),
        ("greetings/__pycache__/core.pyc", Category.BYTECODE),
    ],
)
def test_counts_a_file_as_one_kind(
    tmp_path: Path, path: str, kind: Kind | Category
) -> None:
    """A file adds its size to one part, and one file to its count."""
    data = bytes(range(256)) * 20
    before = parts_of(build_wheel(tmp_path / "a"))
    after = parts_of(build_wheel(tmp_path / "b", {path: data}))
    count = before[kind].files if kind in before else 0
    size = before[kind].installed_size if kind in before else 0
    assert after[kind].files == count + 1
    assert after[kind].installed_size - size >= len(data)


def test_divides_code(tmp_path: Path) -> None:
    """A module counts for its code, its comments and its docstrings."""
    text = "a b c d e f g h i j k l m n o p q r s t u v w x y z " * 3
    source = f'"""{text}"""\nx = 1  # {text[::-1]}\n'
    before = parts_of(build_wheel(tmp_path / "a"))
    after = parts_of(build_wheel(tmp_path / "b", {"greetings/new.py": source}))
    growth = {
        kind: after[kind].installed_size - before[kind].installed_size
        for kind in (Kind.CODE, Kind.COMMENTS, Kind.DOCSTRINGS)
    }
    assert growth == {
        Kind.CODE: len("\nx = 1\n"),
        Kind.COMMENTS: len(f"  # {text[::-1]}"),
        Kind.DOCSTRINGS: len(f'"""{text}"""'),
    }


def test_follows_the_settings(tmp_path: Path) -> None:
    """What the user keeps is not unnecessary."""
    wheel = build_wheel(tmp_path)
    assert Category.TESTS in parts_of(wheel)
    kept = parts_of(wheel, Settings(keep=("greetings/tests",)))
    assert Category.TESTS not in kept


def test_lists_the_largest_files(tmp_path: Path) -> None:
    """Five at most, largest first."""
    wheel = build_wheel(tmp_path, {"greetings/big.bin": bytes(range(256)) * 90})
    largest = measure_wheel(wheel).largest
    assert len(largest) == 5
    sizes = [file.size for file in largest]
    assert sizes == sorted(sizes, reverse=True)
    assert "greetings/big.bin" in [file.path for file in largest]


@pytest.mark.parametrize("source", [b"print 'hello'  # x", b"x = 1\ry = 2  # x"])
def test_counts_code_that_can_not_be_parsed_as_code(
    tmp_path: Path, source: bytes
) -> None:
    """It can't be divided, but it is counted."""
    assert split_source(source) is None
    before = parts_of(build_wheel(tmp_path / "a"))[Kind.CODE]
    wheel = build_wheel(tmp_path / "b", {"greetings/old.py": source})
    after = parts_of(wheel)[Kind.CODE]
    assert after.installed_size == before.installed_size + len(source)


def test_split_keeps_only_code() -> None:
    """Licences and help of commands count too, although slimming keeps them."""
    source = (
        b"# Copyright Ada\n"
        b'"""Doc."""\r\n'
        b"@app.command\n"
        b"def \xc3\xa9():\n"
        b'    """Help\n    text."""; x = "# no"\n'
    )
    split = split_source(source)
    assert split is not None
    assert b"Copyright" not in split[1]
    assert b"Help" in split[1]
    assert split[2].split() == b'@app.command def \xc3\xa9(): ; x = "# no"'.split()
    assert len(zlib.compress(split[2])) < len(zlib.compress(split[1]))
