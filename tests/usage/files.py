"""Write the files that the examples start from: wheels, and settings if any."""

import shutil
from pathlib import Path

from tests.demo import build_wheel

HERE = Path(__file__).parent

# Makes help for each command from its docstring.
SHELL = """\
from greetings.core import greet


def summary(function):
    return function.__doc__.splitlines()[0]


HELP = {"greet": summary(greet)}
"""


def prepare(directory: Path, *settings: str) -> None:
    """Fill a directory."""
    build_wheel(directory / "dist")
    build_wheel(directory / "shell", {"greetings/shell.py": SHELL})
    for name in settings:
        shutil.copy(HERE / name, directory)
