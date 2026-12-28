"""Write the files that the examples start from: a wheel, and settings if any."""

import shutil
from pathlib import Path

from tests.demo import build_wheel

HERE = Path(__file__).parent


def prepare(directory: Path, *settings: str) -> None:
    """Fill a directory."""
    build_wheel(directory / "dist")
    for name in settings:
        shutil.copy(HERE / name, directory)
