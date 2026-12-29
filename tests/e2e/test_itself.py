"""Slim slimify with slimify, and check that the result is still slimify."""

from pathlib import Path

import pytest

from slimify.settings import Docstrings, Level, Settings
from slimify.slimming import slim_wheel
from slimify.verification import verify_wheel
from tests.e2e.conftest import Environment, run, run_python

ROOT = Path(__file__).parents[2]


@pytest.fixture(scope="module")
def wheel(environment: Environment, tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Build the wheel of slimify from this repository."""
    directory = tmp_path_factory.mktemp("dist")
    python = environment.command("python")
    # This downloads the build backend.
    run([python, "-m", "pip", "wheel", "--no-deps", "-w", directory, ROOT])
    [path] = directory.iterdir()
    return path


@pytest.mark.network
@pytest.mark.parametrize("docstrings", [Docstrings.TRIM, Docstrings.REMOVE])
def test_slimmed_slimify_still_works(
    tmp_path: Path, environment: Environment, wheel: Path, docstrings: Docstrings
) -> None:
    """It passes its own tests, and slims its own wheel to the very same file."""
    settings = Settings(level=Level.COMMENTS, docstrings=docstrings)
    report = slim_wheel(wheel, tmp_path / "slimmed", settings)
    assert report.output is not None
    assert report.new_size < report.size
    assert report.skipped == ()
    assert verify_wheel(wheel, report.output).differences == ()

    site = tmp_path / "site"
    environment.pip("install", "--no-deps", "--target", site, report.output)
    origin = run_python(site, "-c", "import slimify; print(slimify.__file__)")
    assert Path(origin.strip()).is_relative_to(site), "another copy was tested"

    options = ["--level", "comments", "--docstrings", docstrings.value]
    output = tmp_path / "again"
    run_python(site, "-m", "slimify", "slim", wheel, "-o", output, *options)
    assert (output / wheel.name).read_bytes() == report.output.read_bytes()

    ignored = [f"--rootdir={ROOT}", f"--ignore={ROOT / 'tests' / 'e2e'}"]
    quiet = ["-q", "-p", "no:cacheprovider"]
    run_python(site, "-m", "pytest", *quiet, *ignored, ROOT / "tests")
