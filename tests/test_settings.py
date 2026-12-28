"""Tests for reading settings."""

from pathlib import Path

import pytest

from slimify.settings import (
    Docstrings,
    Level,
    Settings,
    SettingsError,
    load_settings,
    parse_size,
)


def write(path: Path, text: str) -> Path:
    """Write a configuration file."""
    path.write_text(text, encoding="utf-8")
    return path


def test_defaults(tmp_path: Path) -> None:
    """Without settings, only files are removed."""
    settings = load_settings(directory=tmp_path, environ={})
    assert settings == Settings(Level.FILES, Docstrings.KEEP, (), (), None)


@pytest.mark.parametrize(
    ("name", "header"),
    [("slimify.toml", ""), (".slimify.toml", ""), ("pyproject.toml", "[tool.slimify]")],
)
def test_reads_every_key_from_a_file(tmp_path: Path, name: str, header: str) -> None:
    """All files take the same keys."""
    write(
        tmp_path / name,
        f'{header}\nlevel = "comments"\ndocstrings = "trim"\nkeep = ["a/*"]\n'
        'remove = ["b", "c"]\nmax-size = "1.5 MB"\n',
    )
    assert load_settings(directory=tmp_path, environ={}) == Settings(
        Level.COMMENTS, Docstrings.TRIM, ("a/*",), ("b", "c"), 1_500_000
    )


def test_reads_every_key_from_the_environment(tmp_path: Path) -> None:
    """Lists are separated by commas."""
    environ = {
        "SLIMIFY_LEVEL": "comments",
        "SLIMIFY_DOCSTRINGS": "remove",
        "SLIMIFY_KEEP": "a/*, b",
        "SLIMIFY_REMOVE": "c",
        "SLIMIFY_MAX_SIZE": "500kB",
    }
    assert load_settings(directory=tmp_path, environ=environ) == Settings(
        Level.COMMENTS, Docstrings.REMOVE, ("a/*", "b"), ("c",), 500_000
    )


def test_options_win_over_environment_over_file(tmp_path: Path) -> None:
    """Each source only replaces what it sets."""
    write(
        tmp_path / "slimify.toml", 'level = "files"\ndocstrings = "trim"\nkeep = ["a"]'
    )
    settings = load_settings(
        {"level": "comments"},
        directory=tmp_path,
        environ={"SLIMIFY_LEVEL": "files", "SLIMIFY_DOCSTRINGS": "remove"},
    )
    assert settings == Settings(Level.COMMENTS, Docstrings.REMOVE, ("a",))


def test_uses_the_first_file_only(tmp_path: Path) -> None:
    """Files are not merged, and one without settings for slimify does not count."""
    write(tmp_path / "pyproject.toml", '[project]\nname = "x"\n')
    assert load_settings(directory=tmp_path, environ={}) == Settings()
    write(tmp_path / "pyproject.toml", '[tool.slimify]\nkeep = ["a"]\n')
    write(tmp_path / ".slimify.toml", 'level = "comments"\n')
    settings = load_settings(directory=tmp_path, environ={})
    assert settings == Settings(Level.COMMENTS)


def test_config_replaces_the_search(tmp_path: Path) -> None:
    """The file can have any name."""
    write(tmp_path / "slimify.toml", 'level = "comments"')
    other = write(tmp_path / "other.toml", 'docstrings = "trim"')
    settings = load_settings(config=other, directory=tmp_path, environ={})
    assert settings == Settings(docstrings=Docstrings.TRIM)
    with pytest.raises(FileNotFoundError):
        load_settings(config=tmp_path / "missing.toml", environ={})


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ('levle = "files"', "unknown setting 'levle', use level, docstrings"),
        ('level = "all"', "level: 'all' is not one of files, comments"),
        ("level = 1", "level: expected a string, not 1"),
        ('keep = "a"', "keep: expected a list of patterns, not 'a'"),
        ("remove = [1]", "remove: expected a list"),
        ('max-size = "big"', "'big' is not a size"),
        ("max-size = true", "max-size: expected a size"),
        ("level = ", "slimify.toml: "),
    ],
)
def test_explains_mistakes(tmp_path: Path, text: str, message: str) -> None:
    """A mistake never passes in silence, and the message says where it is."""
    write(tmp_path / "slimify.toml", text)
    with pytest.raises(SettingsError, match="slimify.toml") as error:
        load_settings(directory=tmp_path, environ={})
    assert message in str(error.value)


def test_explains_mistakes_in_the_environment(tmp_path: Path) -> None:
    """The message names the variable."""
    with pytest.raises(SettingsError, match="SLIMIFY_LEVEL: 'x' is not one of"):
        load_settings(directory=tmp_path, environ={"SLIMIFY_LEVEL": "x"})


@pytest.mark.parametrize("text", ["", "kB", "-1", "1 TB", "1,5 MB"])
def test_rejects_sizes(text: str) -> None:
    """Only decimal units are understood."""
    with pytest.raises(ValueError, match="is not a size"):
        parse_size(text)
