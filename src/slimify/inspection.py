"""Inspect a built wheel for files that its users don't need."""

import configparser
import os
import re
import zipfile
import zlib
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from slimify._references import References, defines_tests, find_references, parse
from slimify._rules import Category, categorize, is_test_filename

__all__ = ["Category", "FlaggedFile", "InvalidWheelError", "Report", "inspect_wheel"]

LOCAL_HEADER_SIZE = 30
CENTRAL_HEADER_SIZE = 46


class InvalidWheelError(Exception):
    """The file can't be read as a wheel."""


@dataclass(frozen=True)
class FlaggedFile:
    """A file that looks unnecessary."""

    path: str
    category: Category
    size: int
    """Size once installed, in bytes."""
    savings: int
    """How much smaller the wheel gets without this file, in bytes."""


@dataclass(frozen=True)
class Report:
    """The result of inspecting a wheel."""

    wheel: Path
    size: int
    """Size of the wheel, in bytes."""
    flagged: tuple[FlaggedFile, ...]
    """Files that look unnecessary, largest savings first."""
    in_use: tuple[str, ...]
    """Files that look unnecessary by name, but that the package refers to."""

    @property
    def savings(self) -> int:
        """How much smaller the wheel gets without the flagged files, in bytes."""
        return sum(file.savings for file in self.flagged)

    @property
    def savings_percent(self) -> float:
        """The savings as a percentage of the size of the wheel."""
        return 100 * self.savings / self.size


def inspect_wheel(wheel: str | os.PathLike[str]) -> Report:
    """Find the files in a wheel that look unnecessary. The wheel is not changed.

    Raises `InvalidWheelError` if the file is not a wheel, and `OSError` if it
    can't be opened.
    """
    wheel = Path(wheel)
    try:
        with zipfile.ZipFile(wheel) as archive:
            return _inspect(wheel, archive)
    except (zipfile.BadZipFile, zlib.error, EOFError, RuntimeError) as error:
        # RuntimeError covers encrypted files and unknown compression methods.
        msg = f"not a readable wheel: {error}"
        raise InvalidWheelError(msg) from error


def _inspect(wheel: Path, archive: zipfile.ZipFile) -> Report:
    contents = _Contents(archive)
    in_use = contents.find_in_use()
    flagged = [
        FlaggedFile(
            path=info.filename,
            category=contents.candidates[info.filename],
            size=info.file_size,
            savings=_entry_size(info),
        )
        for info in contents.files.values()
        if info.filename in contents.candidates and info.filename not in in_use
    ]
    return Report(
        wheel=wheel,
        size=wheel.stat().st_size,
        flagged=tuple(sorted(flagged, key=lambda file: (-file.savings, file.path))),
        in_use=tuple(sorted(in_use)),
    )


def _entry_size(info: zipfile.ZipInfo) -> int:
    """Return the bytes that a file takes in the archive, including its two headers.

    Files in a zip are compressed one by one, so removing one saves exactly this.
    """
    name = len(info.filename.encode())
    return (
        info.compress_size
        + LOCAL_HEADER_SIZE
        + CENTRAL_HEADER_SIZE
        + 2 * name
        + len(info.extra)
        + len(info.comment)
    )


class _Contents:
    """The files of a wheel, and which of them are candidates for removal."""

    def __init__(self, archive: zipfile.ZipFile) -> None:
        self.archive = archive
        self.files = {i.filename: i for i in archive.infolist() if not i.is_dir()}
        if not any(re.match(r"[^/]+\.dist-info/", name) for name in self.files):
            msg = "not a wheel: it has no .dist-info directory"
            raise InvalidWheelError(msg)

        # Where each file is installed, relative to site-packages.
        self.installed = dict(_installed_paths(self.files))
        self.modules = {
            _module_name(path): name
            for name, path in self.installed.items()
            if path.suffix == ".py"
        }
        self.candidates = dict(self._find_candidates())

    def _find_candidates(self) -> Iterator[tuple[str, Category]]:
        siblings = frozenset(str(path) for path in self.installed.values())
        for name, path in self.installed.items():
            category = categorize(path, siblings)
            if category is None and is_test_filename(path):
                tree = parse(self.archive.read(name))
                if tree is not None and defines_tests(tree):
                    category = Category.TESTS
            if category is not None:
                yield name, category

    def find_in_use(self) -> set[str]:
        """Return the candidates that the rest of the package refers to.

        Starts from every module that is not a candidate, and follows imports from
        there. A candidate that is reached is needed, and so is what it refers to.
        """
        if not self.candidates:
            return set()

        reached: set[str] = set()
        path_parts: set[str] = set()
        queue = [name for name in self.modules.values() if name not in self.candidates]
        queue += self._resolve(self._entry_points())
        while queue:
            while queue:
                name = queue.pop()
                if name in reached:
                    continue
                reached.add(name)
                if name.endswith(".py"):
                    references = self._references(name)
                    path_parts |= references.path_parts
                    queue += self._resolve(references.modules)
            packages = {
                self.installed[name].parent
                for name in reached & self.candidates.keys()
                if name.endswith("/__init__.py")
            }
            # Packages that compile code for their users, such as Cython.
            compilers = {
                self.installed[name].parts[0]
                for name in reached
                if self.candidates.get(name) is Category.SOURCES
            }
            queue = [
                name
                for name, category in self.candidates.items()
                if name not in reached
                and (
                    self._is_likely_in_use(name, packages, path_parts)
                    or (
                        category is Category.SOURCES
                        and self.installed[name].parts[0] in compilers
                    )
                )
            ]
        return reached & self.candidates.keys()

    def _references(self, name: str) -> References:
        tree = parse(self.archive.read(name))
        if tree is None:
            return References()
        path = self.installed[name]
        return find_references(tree, ".".join(path.parts[:-1]))

    def _resolve(self, dotted_names: Iterable[str]) -> list[str]:
        """Return the files that run when these names are imported, parents included."""
        found = []
        for dotted_name in dotted_names:
            parts = dotted_name.split(".")
            prefixes = (".".join(parts[:end]) for end in range(1, len(parts) + 1))
            found += [self.modules[p] for p in prefixes if p in self.modules]
        return found

    def _is_likely_in_use(
        self, name: str, packages: set[PurePosixPath], path_parts: set[str]
    ) -> bool:
        """Tell whether a candidate may be needed although no import leads to it.

        `packages` are the directories of candidates that are in use, and `path_parts`
        the words that code in use has in its strings.
        """
        category = self.candidates[name]
        path = self.installed[name]
        if category is Category.BYTECODE:
            return False
        if category in {Category.TESTS, Category.DOCS} and not packages.isdisjoint(
            path.parents
        ):
            # Test modules are run one by one, so one that is in use says nothing
            # about the next. Its data can't be told apart, so all of it is kept.
            return category is Category.DOCS or path.suffix != ".py"
        if category is Category.TESTS:
            # "test" is too common a word to look for in strings.
            return False
        return not path_parts.isdisjoint(_telling_parts(path, category))

    def _entry_points(self) -> list[str]:
        """Return the modules that the wheel's commands and plugins load."""
        found = []
        for name in self.files:
            if re.fullmatch(r"[^/]+\.dist-info/entry_points\.txt", name):
                parser = configparser.ConfigParser(
                    delimiters=("=",), interpolation=None, strict=False
                )
                try:
                    parser.read_string(self.archive.read(name).decode(errors="replace"))
                except configparser.Error:
                    continue
                found += [
                    re.split(r"[:\[]", value)[0].strip()
                    for section in parser.sections()
                    for value in parser[section].values()
                ]
        return found


def _telling_parts(path: PurePosixPath, category: Category) -> set[str]:
    """Return the parts of a path that code has to mention to open the file."""
    if category is Category.DOCS:
        return set(path.parts[1:])
    return {path.name}


def _installed_paths(names: Iterable[str]) -> Iterator[tuple[str, PurePosixPath]]:
    """Map files to their place in site-packages, leaving out all other files.

    Metadata is needed by installers. Scripts, headers and data files are put
    elsewhere by an explicit choice of the author, so they are left alone too.
    """
    for name in names:
        path = PurePosixPath(name)
        top = path.parts[0]
        if top.endswith(".dist-info"):
            continue
        if top.endswith(".data"):
            if path.parts[1] in {"purelib", "platlib"}:
                yield name, PurePosixPath(*path.parts[2:])
            continue
        yield name, path


def _module_name(path: PurePosixPath) -> str:
    parts = path.with_suffix("").parts
    return ".".join(parts[:-1] if parts[-1] == "__init__" and len(parts) > 1 else parts)
