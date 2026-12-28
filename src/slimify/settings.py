"""Settings, and where they come from: options, the environment or a file."""

import enum
import os
import re
import tomllib
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path

__all__ = ["Docstrings", "Level", "Settings", "SettingsError", "load_settings"]

CONFIG_FILES = ("slimify.toml", ".slimify.toml", "pyproject.toml")
UNITS = {"b": 1, "kb": 1000, "mb": 1000**2, "gb": 1000**3}


class SettingsError(Exception):
    """A setting has a value that slimify doesn't understand."""


class Level(enum.StrEnum):
    """How far to go. Each level includes the ones before it."""

    FILES = "files"
    """Remove unnecessary files, and leave all code as it is."""
    COMMENTS = "comments"
    """Remove comments too, except licence notices."""


class Docstrings(enum.StrEnum):
    """What to do with docstrings."""

    KEEP = "keep"
    TRIM = "trim"
    """Remove sections such as `Args` and `Returns`, and keep the rest."""
    REMOVE = "remove"


@dataclass(frozen=True)
class Settings:
    """What to remove from a wheel. The defaults only remove unnecessary files."""

    level: Level = Level.FILES
    docstrings: Docstrings = Docstrings.KEEP
    keep: tuple[str, ...] = ()
    """Patterns of files to leave alone, such as `demo/tests/public/*`."""
    remove: tuple[str, ...] = ()
    """Patterns of extra files to remove."""
    max_size: int | None = field(default=None)
    """The largest size that `slimify check` accepts, in bytes."""


KEYS = {
    "level": "level",
    "docstrings": "docstrings",
    "keep": "keep",
    "remove": "remove",
    "max-size": "max_size",
}


def load_settings(
    options: Mapping[str, object] | None = None,
    *,
    config: str | os.PathLike[str] | None = None,
    directory: str | os.PathLike[str] = ".",
    environ: Mapping[str, str] | None = None,
) -> Settings:
    """Combine settings. Options win over the environment, which wins over the file.

    `options` uses the same keys as the file, such as `max-size`. Without `config`,
    the first file in `directory` that has settings for slimify is used.

    Raises `SettingsError` for a value or key that is not understood, and `OSError`
    if `config` can't be opened.
    """
    environ = os.environ if environ is None else environ
    values: dict[str, object] = {}

    path = Path(config) if config is not None else _find_config(Path(directory))
    if path is not None:
        for key, value in (_read_config(path) or {}).items():
            if key not in KEYS:
                msg = f"{path.name}: unknown setting {key!r}, use {_choices(KEYS)}"
                raise SettingsError(msg)
            values[KEYS[key]] = _convert(key, value, f"{path.name}: {key}")

    for key, name in KEYS.items():
        variable = f"SLIMIFY_{name.upper()}"
        if text := environ.get(variable):
            value = _split(text) if key in {"keep", "remove"} else text
            values[name] = _convert(key, value, variable)

    for key, value in (options or {}).items():
        values[KEYS[key]] = _convert(key, value, f"--{key}")
    return Settings(**values)  # type: ignore[arg-type]


def parse_size(text: str) -> int:
    """Return a number of bytes, from a size in the decimal units that PyPI uses.

    >>> parse_size("500 kB"), parse_size("1.5MB"), parse_size("2000")
    (500000, 1500000, 2000)
    """
    found = re.fullmatch(r"(\d+(?:\.\d+)?)\s*([kmg]?b)?", text.strip().lower())
    if found is None:
        msg = f"{text!r} is not a size, use for example 500kB or 2MB"
        raise ValueError(msg)
    return int(float(found[1]) * UNITS[found[2] or "b"])


def _find_config(directory: Path) -> Path | None:
    for name in CONFIG_FILES:
        path = directory / name
        if path.is_file() and _read_config(path) is not None:
            return path
    return None


def _read_config(path: Path) -> dict[str, object] | None:
    """Return the settings in a file, or None for a `pyproject.toml` without any."""
    try:
        content = tomllib.loads(path.read_text(encoding="utf-8"))
    except (tomllib.TOMLDecodeError, UnicodeDecodeError) as error:
        msg = f"{path.name}: {error}"
        raise SettingsError(msg) from error
    if path.name != "pyproject.toml":
        return content
    table = content.get("tool", {}).get("slimify")
    if table is not None and not isinstance(table, dict):
        msg = f"{path.name}: tool.slimify is not a table"
        raise SettingsError(msg)
    return table


def _convert(key: str, value: object, origin: str) -> object:
    match key, value:
        case "level", str():
            kinds: type[Level | Docstrings] = Level
        case "docstrings", str():
            kinds = Docstrings
        case "keep" | "remove", list() if all(isinstance(v, str) for v in value):
            return tuple(value)
        case "max-size", int() if not isinstance(value, bool) and value >= 0:
            return value
        case "max-size", str():
            try:
                return parse_size(value)
            except ValueError as error:
                msg = f"{origin}: {error}"
                raise SettingsError(msg) from error
        case _:
            wanted = {
                "keep": "a list of patterns",
                "remove": "a list of patterns",
                "max-size": "a size",
            }.get(key, "a string")
            msg = f"{origin}: expected {wanted}, not {value!r}"
            raise SettingsError(msg)
    try:
        return kinds(value)
    except ValueError as error:
        msg = f"{origin}: {value!r} is not one of {_choices(kinds)}"
        raise SettingsError(msg) from error


def _split(text: str) -> list[str]:
    return [part.strip() for part in text.split(",") if part.strip()]


def _choices(values: object) -> str:
    return ", ".join(str(value) for value in values)  # type: ignore[attr-defined]
