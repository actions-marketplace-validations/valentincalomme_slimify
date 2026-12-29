"""The steps of a release that need more than one command. Nothing here publishes."""

import argparse
import datetime
import os
import re
import subprocess
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).parent.parent
CHANGELOG = ROOT / "CHANGELOG.md"
SOURCE = ROOT / "src" / "slimify" / "__init__.py"
# This page shows how to use the action and the hook, which are chosen by tag.
PINNED = ROOT / "docs" / "limits.md"

UNRELEASED = "## Unreleased\n"
VERSION = re.compile(r"\d+\.\d+\.\d+(rc\d+)?")
ASSIGNMENT = re.compile(r'^(__version__ = ")([^"]+)(")$', re.MULTILINE)
PIN = re.compile(r"(uses: valentincalomme/slimify@|\brev: )(?:main|v[\w.]+)")


class ReleaseError(Exception):
    """Something has to be fixed before this version can be released."""


def notes(changelog: str, version: str) -> str:
    """Return the text under the heading of a version.

    A trial version such as 0.2.0rc0 has no heading: its changes are still unreleased.
    """
    version = "Unreleased" if "rc" in version else version
    heading = rf"^## {re.escape(version)}(?: \([\d-]+\))?\n(.*?)(?=^## |\Z)"
    match = re.search(heading, changelog, re.MULTILINE | re.DOTALL)
    if not match or not match[1].strip():
        msg = f"CHANGELOG.md says nothing under {version}."
        raise ReleaseError(msg)
    return match[1].strip() + "\n"


def cut(changelog: str, version: str, date: datetime.date) -> str:
    """Move what is under Unreleased to a version, and start a new Unreleased.

    A trial version leaves the changelog as it is.
    """
    if not VERSION.fullmatch(version):
        msg = f"{version} is not a version such as 0.1.0 or 0.1.0rc0."
        raise ReleaseError(msg)
    if re.search(rf"^## {re.escape(version)}(?!\S)", changelog, re.MULTILINE):
        msg = f"CHANGELOG.md already has {version}."
        raise ReleaseError(msg)
    notes(changelog, "Unreleased")
    if "rc" in version:
        return changelog
    heading = f"{UNRELEASED}\n## {version} ({date})\n"
    return changelog.replace(UNRELEASED, heading, 1)


def current(source: str) -> str:
    """Return the version in the source code, the only place that has it."""
    match = ASSIGNMENT.search(source)
    if not match:
        msg = f'{SOURCE.name} has no line such as __version__ = "0.1.0".'
        raise ReleaseError(msg)
    return match[2]


def bump(source: str, version: str) -> str:
    """Set the version in the source code."""
    current(source)
    return ASSIGNMENT.sub(rf"\g<1>{version}\g<3>", source)


def pin(page: str, version: str) -> str:
    """Let the examples for the action and the hook use the tag of a version.

    They keep the last real release when a trial version comes out.
    """
    return page if "rc" in version else PIN.sub(rf"\g<1>v{version}", page)


def check(
    tag: str, version: str, changelog: str, expected: str, repository: str | None
) -> None:
    """Refuse a tag that doesn't fit the version, the changelog or the repository."""
    if not VERSION.fullmatch(version):
        msg = f"{version} in {SOURCE.name} is not a version to release."
        raise ReleaseError(msg)
    if tag != f"v{version}":
        msg = f"{tag} does not match the version in {SOURCE.name} ({version})."
        raise ReleaseError(msg)
    notes(changelog, version)
    if repository and expected != f"https://github.com/{repository}":
        msg = (
            f"This repository is {repository}, but pyproject.toml says {expected}. "
            "PyPI only accepts a release from the repository that it knows."
        )
        raise ReleaseError(msg)


def on_main() -> bool:
    """Tell whether the current commit is part of main."""
    command = ["git", "merge-base", "--is-ancestor", "HEAD", "origin/main"]
    return subprocess.run(command, cwd=ROOT, check=False).returncode == 0


def prepare(version: str) -> None:
    """Change the changelog, the version and the documentation for a release."""
    today = datetime.datetime.now(datetime.UTC).date()
    # Work everything out first, so that an error leaves all files as they are.
    changes = {
        CHANGELOG: cut(CHANGELOG.read_text(encoding="utf-8"), version, today),
        SOURCE: bump(SOURCE.read_text(encoding="utf-8"), version),
        PINNED: pin(PINNED.read_text(encoding="utf-8"), version),
    }
    for path, text in changes.items():
        path.write_text(text, encoding="utf-8", newline="\n")


def main() -> None:
    """Run one step."""
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for name, argument in (
        ("prepare", "version"),
        ("notes", "version"),
        ("check", "tag"),
    ):
        commands.add_parser(name).add_argument(argument)
    args = parser.parse_args()
    changelog = CHANGELOG.read_text(encoding="utf-8")
    if args.command == "prepare":
        prepare(args.version)
    elif args.command == "notes":
        sys.stdout.write(notes(changelog, args.version))
    else:
        project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
        check(
            args.tag,
            current(SOURCE.read_text(encoding="utf-8")),
            changelog,
            project["project"]["urls"]["Repository"],
            os.environ.get("GITHUB_REPOSITORY"),
        )
        if not on_main():
            msg = f"{args.tag} is not on main. Releases come from main."
            raise ReleaseError(msg)


if __name__ == "__main__":
    try:
        main()
    except ReleaseError as error:
        prefix = "::error::" if os.environ.get("GITHUB_ACTIONS") else ""
        sys.exit(f"{prefix}{error}")
