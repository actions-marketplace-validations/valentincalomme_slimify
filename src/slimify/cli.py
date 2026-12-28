"""The command line interface."""

import argparse
import glob
import json
import sys
from collections.abc import Callable, Iterable, Sequence
from pathlib import Path
from typing import TypeVar

from slimify import __version__
from slimify.badge import badge_json, badge_markdown
from slimify.inspection import (
    Category,
    FlaggedFile,
    InvalidWheelError,
    Report,
    inspect_wheel,
)
from slimify.settings import (
    KEYS,
    Docstrings,
    Level,
    Settings,
    SettingsError,
    load_settings,
)
from slimify.slimming import SlimReport, slim_wheel
from slimify.verification import verify_wheel

Result = TypeVar("Result")

SHOWN_PER_CATEGORY = 10
KILOBYTE = 1000

TITLES = {
    Category.TESTS: "Tests",
    Category.DOCS: "Documentation, examples and benchmarks",
    Category.SOURCES: "Sources of compiled code",
    Category.BYTECODE: "Bytecode",
    Category.LEFTOVERS: "Development leftovers",
    Category.CHOSEN: "Files you chose to remove",
}


def main(argv: Sequence[str] | None = None) -> int:
    """Run the command line interface and return the exit code."""
    options = build_parser().parse_args(argv)
    given = {
        key: getattr(options, name, None)
        for key, name in KEYS.items()
        if getattr(options, name, None) is not None
    }
    try:
        settings = load_settings(given, config=getattr(options, "config", None))
        return int(options.run(options, settings))
    except (SettingsError, InvalidWheelError) as error:
        return _fail(str(error))
    except OSError as error:
        name = f"{error.filename}: " if error.filename else ""
        return _fail(f"{name}{error.strerror or error}")


def build_parser() -> argparse.ArgumentParser:
    """Describe the commands and their options."""
    parser = argparse.ArgumentParser(
        prog="slimify", description="Keep Python wheels tidy and small."
    )
    parser.add_argument("--version", action="version", version=__version__)
    commands = parser.add_subparsers(dest="command", required=True)

    files = argparse.ArgumentParser(add_help=False)
    group = files.add_argument_group("settings")
    group.add_argument(
        "--config",
        metavar="FILE",
        help="read settings from this file, instead of slimify.toml, .slimify.toml "
        "or pyproject.toml in the current directory",
    )
    group.add_argument(
        "--keep",
        action="append",
        metavar="PATTERN",
        help="leave these files alone, for example 'demo/tests/public/*'; "
        "can be repeated",
    )
    group.add_argument(
        "--remove",
        action="append",
        metavar="PATTERN",
        help="remove these files too; can be repeated",
    )
    code = argparse.ArgumentParser(add_help=False, parents=[files])
    group = code.add_argument_group("settings for code")
    group.add_argument(
        "--level",
        choices=[level.value for level in Level],
        help="what to remove: only unnecessary files (the default), or comments too",
    )
    group.add_argument(
        "--docstrings",
        choices=[choice.value for choice in Docstrings],
        help="keep docstrings (the default), trim sections such as Args and Returns, "
        "or remove them",
    )

    inspect = commands.add_parser(
        "inspect",
        parents=[files],
        help="list unnecessary files in built wheels and estimate the savings",
        description="List the files in built wheels that look unnecessary, and "
        "estimate how much smaller each wheel would be without them. "
        "The wheels are not changed.",
    )
    inspect.set_defaults(run=_inspect)
    inspect.add_argument("wheels", nargs="+", metavar="WHEEL", help="a .whl file")
    _add_output_options(inspect)

    slim = commands.add_parser(
        "slim",
        parents=[code],
        help="write smaller wheels",
        description="Write smaller copies of wheels, under the same names.",
    )
    slim.set_defaults(run=_slim)
    slim.add_argument("wheels", nargs="+", metavar="WHEEL", help="a .whl file")
    destination = slim.add_mutually_exclusive_group(required=True)
    destination.add_argument(
        "-o", "--output", metavar="DIRECTORY", help="where to write the new wheels"
    )
    destination.add_argument(
        "--in-place", action="store_true", help="replace the wheels"
    )
    destination.add_argument(
        "--dry-run",
        action="store_true",
        help="show what would change, without writing anything",
    )
    _add_output_options(slim)

    check = commands.add_parser(
        "check",
        parents=[files],
        help="fail if wheels hold unnecessary files or are too large",
        description="Exit with 1 if a wheel holds unnecessary files, or is larger "
        "than the maximum size.",
    )
    check.set_defaults(run=_check)
    check.add_argument("wheels", nargs="+", metavar="WHEEL", help="a .whl file")
    check.add_argument(
        "--max-size", metavar="SIZE", help="the largest size allowed, such as 500kB"
    )

    verify = commands.add_parser(
        "verify",
        help="import every module of two wheels and compare the results",
        description="Import every module that both wheels have, and exit with 1 if "
        "one stops working or loses a name. This runs the code of the package, so its "
        "dependencies have to be installed next to slimify.",
    )
    verify.set_defaults(run=_verify)
    verify.add_argument("before", metavar="BEFORE", help="the original wheel")
    verify.add_argument("after", metavar="AFTER", help="the slimmed wheel")

    badge = commands.add_parser(
        "badge",
        parents=[code],
        help="make a badge that shows how much smaller a wheel is",
        description="Print a badge that shows how much smaller a wheel is.",
    )
    badge.set_defaults(run=_badge)
    badge.add_argument("before", metavar="WHEEL", help="the original wheel")
    badge.add_argument(
        "after",
        nargs="?",
        metavar="SLIMMED",
        help="the slimmed wheel; without it, slimify works out the size itself",
    )
    badge.add_argument(
        "--format",
        choices=["markdown", "json"],
        default="markdown",
        help="Markdown for a README (the default), or JSON for a shields.io endpoint",
    )
    badge.add_argument(
        "-o", "--output", metavar="FILE", help="write the badge to a file"
    )
    return parser


def _add_output_options(parser: argparse.ArgumentParser) -> None:
    output = parser.add_mutually_exclusive_group()
    output.add_argument(
        "--all",
        action="store_true",
        help=f"list every file, not only the {SHOWN_PER_CATEGORY} largest of each kind",
    )
    output.add_argument(
        "--json", action="store_true", help="print the full report as JSON"
    )


def _inspect(options: argparse.Namespace, settings: Settings) -> int:
    reports, code = _for_each_wheel(
        options.wheels, lambda wheel: inspect_wheel(wheel, settings)
    )
    if options.json:
        print(json.dumps([_as_dict(report) for report in reports], indent=2))
    elif reports:
        print("\n\n".join(_as_text(report, show_all=options.all) for report in reports))
    return code


def _slim(options: argparse.Namespace, settings: Settings) -> int:
    def slim(wheel: str) -> SlimReport:
        if options.dry_run:
            return slim_wheel(wheel, None, settings)
        directory = Path(wheel).parent
        if options.output is not None:
            if Path(options.output).resolve() == directory.resolve():
                msg = "the output would replace it, use --in-place if you want that"
                raise SettingsError(msg)
            directory = Path(options.output)
        return slim_wheel(wheel, directory, settings)

    reports, code = _for_each_wheel(options.wheels, slim)
    if options.json:
        print(json.dumps([_slim_as_dict(report) for report in reports], indent=2))
    elif reports:
        texts = [_slim_as_text(report, show_all=options.all) for report in reports]
        print("\n\n".join(texts))
    return code


def _check(options: argparse.Namespace, settings: Settings) -> int:
    reports, code = _for_each_wheel(
        options.wheels, lambda wheel: inspect_wheel(wheel, settings)
    )
    for report in reports:
        problems = []
        if report.flagged:
            count, size = _count(report.flagged), _format_size(report.savings)
            problems.append(f"{count} to remove ({size}), see slimify inspect")
        if settings.max_size is not None and report.size > settings.max_size:
            limit = _format_size(settings.max_size)
            problems.append(f"larger than {limit}")
        name = f"{_printable(report.wheel.name)} ({_format_size(report.size)})"
        print(f"{name}: {'; '.join(problems) or 'ok'}")
        if problems:
            code = code or 1
    return code


def _verify(options: argparse.Namespace, _: Settings) -> int:
    result = verify_wheel(options.before, options.after)
    for difference in result.differences:
        print(f"{difference.module}: {_printable(difference.problem)}")
    if result.not_importable:
        print(
            f"Not compared, because the original can't be imported here: "
            f"{', '.join(result.not_importable)}"
        )
    compared, different = len(result.compared), len(result.differences)
    print(f"Compared {compared} module{'' if compared == 1 else 's'}: ", end="")
    print(f"{different} changed." if different else "no differences.")
    if not compared:
        return _fail("nothing could be compared, are the dependencies installed?")
    return 1 if different else 0


def _badge(options: argparse.Namespace, settings: Settings) -> int:
    if options.after is None:
        report = slim_wheel(options.before, None, settings)
        size, new_size = report.size, report.new_size
    else:
        size = inspect_wheel(options.before).size
        new_size = inspect_wheel(options.after).size
    make = badge_json if options.format == "json" else badge_markdown
    badge = make(size, new_size)
    if options.output is None:
        print(badge)
    else:
        Path(options.output).write_text(f"{badge}\n", encoding="utf-8")
    return 0


def _for_each_wheel(
    wheels: Iterable[str], action: Callable[[str], Result]
) -> tuple[list[Result], int]:
    """Go on after a wheel that can't be read, and return the exit code too."""
    results: list[Result] = []
    code = 0
    # Not every shell expands dist/*.whl, those on Windows for example don't.
    for wheel in [path for given in wheels for path in glob.glob(given) or [given]]:
        try:
            results.append(action(wheel))
        except (InvalidWheelError, SettingsError, OSError) as error:
            reason = error.strerror if isinstance(error, OSError) else None
            code = _fail(f"{wheel}: {reason or error}")
    return results, code


def _fail(message: str) -> int:
    print(f"slimify: {_printable(message)}", file=sys.stderr)
    return 2


def _as_dict(report: Report) -> dict[str, object]:
    return {
        "wheel": str(report.wheel),
        "size": report.size,
        "savings": report.savings,
        "savings_percent": round(report.savings_percent, 2),
        "flagged": [
            {
                "path": file.path,
                "category": file.category.value,
                "size": file.size,
                "savings": file.savings,
            }
            for file in report.flagged
        ],
        "in_use": list(report.in_use),
    }


def _slim_as_dict(report: SlimReport) -> dict[str, object]:
    return {
        "wheel": str(report.wheel),
        "output": None if report.output is None else str(report.output),
        "size": report.size,
        "new_size": report.new_size,
        "savings": report.savings,
        "savings_percent": round(report.savings_percent, 2),
        "removed": [
            {"path": file.path, "category": file.category.value, "size": file.size}
            for file in report.removed
        ],
        "changed": [
            {"path": file.path, "size": file.size, "new_size": file.new_size}
            for file in report.changed
        ],
        "skipped": [
            {"path": file.path, "reason": file.reason} for file in report.skipped
        ],
        "reads_docstrings": list(report.reads_docstrings),
    }


def _slim_as_text(report: SlimReport, *, show_all: bool) -> str:
    size, new_size = _format_size(report.size), _format_size(report.new_size)
    lines = [f"{_printable(report.wheel.name)} ({size})", ""]
    if report.removed:
        lines += [f"Removed {_count(report.removed)}:"]
        lines += _shortened([file.path for file in report.removed], show_all=show_all)
        lines += [""]
    if report.changed:
        saved = sum(file.size - file.new_size for file in report.changed)
        lines += [
            f"Shortened {_count(report.changed)} by {_format_size(saved)} "
            "before compression.",
            "",
        ]
    if report.skipped:
        lines += [f"Left {_count(report.skipped)} unchanged, to be safe:"]
        entries = [f"{file.path}: {file.reason}" for file in report.skipped]
        lines += [*_shortened(entries, show_all=show_all), ""]
    if report.reads_docstrings:
        lines += ["These files read docstrings, so compare the wheels with verify:"]
        lines += _shortened(report.reads_docstrings, show_all=show_all)
        lines += [""]

    if not report.savings:
        lines.append("Nothing to remove.")
    else:
        verb = "Would be" if report.output is None else "Now"
        lines.append(f"{verb} {new_size}, {report.savings_percent:.1f}% smaller.")
    if report.output is None:
        lines.append("This was a dry run, so nothing was written.")
    else:
        lines.append(f"Written to {_printable(str(report.output))}")
    return "\n".join(lines)


def _shortened(entries: Sequence[str], *, show_all: bool) -> list[str]:
    shown = entries if show_all else entries[:SHOWN_PER_CATEGORY]
    lines = [f"  {_printable(entry)}" for entry in shown]
    if hidden := len(entries) - len(shown):
        lines.append(f"  and {hidden} more (use --all to list them)")
    return lines


def _as_text(report: Report, *, show_all: bool) -> str:
    lines = [f"{_printable(report.wheel.name)} ({_format_size(report.size)})", ""]
    for category, title in TITLES.items():
        files = [file for file in report.flagged if file.category is category]
        if files:
            lines += [*_section(title, files, show_all=show_all), ""]

    if report.in_use:
        lines += [
            f"Not counted: {_count(report.in_use)} with such a name that the package "
            "itself seems to use.",
            "",
        ]
    if report.flagged:
        lines.append(
            f"Without {_count(report.flagged)}, the wheel would be about "
            f"{_format_size(report.savings)} ({report.savings_percent:.1f}%) smaller."
        )
    else:
        lines.append("No unnecessary files found.")
    return "\n".join(lines)


def _section(title: str, files: Sequence[FlaggedFile], *, show_all: bool) -> list[str]:
    shown = files if show_all else files[:SHOWN_PER_CATEGORY]
    total = _format_size(sum(file.savings for file in files))
    lines = [f"{title}: {_count(files)}, {total}"]
    lines += [f"  {_format_size(f.savings):>9}  {_printable(f.path)}" for f in shown]
    if hidden := files[len(shown) :]:
        size = _format_size(sum(file.savings for file in hidden))
        lines.append(f"  {size:>9}  in {len(hidden)} more (use --all to list them)")
    return lines


def _count(files: Sequence[object]) -> str:
    return f"{len(files)} file{'' if len(files) == 1 else 's'}"


def _format_size(size: int) -> str:
    """Format a number of bytes, in the decimal units that PyPI uses.

    >>> _format_size(999), _format_size(17_710_292)
    ('999 B', '17.7 MB')
    """
    if size < KILOBYTE:
        return f"{size} B"
    value = size / KILOBYTE
    for unit in ("kB", "MB"):
        if round(value, 1) < KILOBYTE:
            return f"{value:.1f} {unit}"
        value /= KILOBYTE
    return f"{value:.1f} GB"


def _printable(text: str) -> str:
    """Escape control characters, and characters that some terminals can't show."""
    return text.encode("unicode_escape").decode("ascii").replace("\\\\", "\\")
