"""The command line interface."""

import argparse
import json
import sys
from collections.abc import Sequence

from slimify import __version__
from slimify.inspection import (
    Category,
    FlaggedFile,
    InvalidWheelError,
    Report,
    inspect_wheel,
)

SHOWN_PER_CATEGORY = 10
KILOBYTE = 1000

TITLES = {
    Category.TESTS: "Tests",
    Category.DOCS: "Documentation, examples and benchmarks",
    Category.SOURCES: "Sources of compiled code",
    Category.BYTECODE: "Bytecode",
    Category.LEFTOVERS: "Development leftovers",
}


def main(argv: Sequence[str] | None = None) -> int:
    """Run the command line interface and return the exit code."""
    parser = argparse.ArgumentParser(
        prog="slimify", description="Keep Python wheels tidy and small."
    )
    parser.add_argument("--version", action="version", version=__version__)
    commands = parser.add_subparsers(dest="command", required=True)

    inspect = commands.add_parser(
        "inspect",
        help="list unnecessary files in built wheels and estimate the savings",
        description="List the files in built wheels that look unnecessary, and "
        "estimate how much smaller each wheel would be without them. "
        "The wheels are not changed.",
    )
    inspect.add_argument("wheels", nargs="+", metavar="WHEEL", help="a .whl file")
    output = inspect.add_mutually_exclusive_group()
    output.add_argument(
        "--all",
        action="store_true",
        help=f"list every file, not only the {SHOWN_PER_CATEGORY} largest of each kind",
    )
    output.add_argument(
        "--json", action="store_true", help="print the full report as JSON"
    )
    options = parser.parse_args(argv)

    reports: list[Report] = []
    failed = False
    for wheel in options.wheels:
        try:
            reports.append(inspect_wheel(wheel))
        except (InvalidWheelError, OSError) as error:
            reason = error.strerror if isinstance(error, OSError) else None
            print(f"slimify: {_printable(wheel)}: {reason or error}", file=sys.stderr)
            failed = True

    if options.json:
        print(json.dumps([_as_dict(report) for report in reports], indent=2))
    elif reports:
        print("\n\n".join(_as_text(report, show_all=options.all) for report in reports))
    return 2 if failed else 0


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
