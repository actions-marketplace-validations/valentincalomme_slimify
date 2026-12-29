"""Install the example wheel before and after slimming, and compare what it does."""

import zipfile
from pathlib import Path

import pytest

from slimify.settings import Settings
from slimify.slimming import slim_wheel
from slimify.verification import verify_wheel
from tests.demo import FILES, build_wheel
from tests.e2e.conftest import Environment, run, run_python


def behaviour(environment: Environment, wheel: Path, tests: Path) -> dict[str, str]:
    """Install a wheel, and use it in every way that it offers."""
    environment.pip("install", "--force-reinstall", wheel)
    greet = environment.command("greet")
    # On Windows the tests can be on another drive, where pytest finds no root itself.
    options = ["-q", "-p", "no:cacheprovider", f"--rootdir={tests.parent}"]
    run_python(environment.site, "-m", "pytest", *options, tests)
    return {
        "greeting": run([greet, "Ada", "--language", "fr"]),
        "help": run([greet, "--help"]),
        # A traceback shows line numbers, and the code on those lines.
        "error": run([greet, "Ada", "--language", "xx"], check=False),
    }


@pytest.fixture
def package_tests(tmp_path: Path) -> Path:
    """Write the tests of the package to a file, since slimming removes them."""
    path = tmp_path / "test_greetings.py"
    path.write_text(FILES["greetings/tests/test_core.py"], encoding="utf-8")
    return path


@pytest.mark.parametrize("docstrings", [(), ("sections", "doctests"), ("all",)])
@pytest.mark.parametrize("comments", [(), ("all",)])
def test_slimmed_wheel_does_the_same(
    tmp_path: Path,
    environment: Environment,
    package_tests: Path,
    comments: tuple[str, ...],
    docstrings: tuple[str, ...],
) -> None:
    """It gets smaller, it installs, and its commands, errors and tests are the same."""
    wheel = build_wheel(tmp_path / "dist")
    expected = behaviour(environment, wheel, package_tests)
    assert expected["greeting"] == "Bonjour, Ada!  #3\n"
    assert "Print a greeting." in expected["help"]
    assert "ValueError: unknown language" in expected["error"]
    assert (environment.site / "greetings" / "tests").exists()

    settings = Settings(comments=comments, docstrings=docstrings)
    report = slim_wheel(wheel, tmp_path / "slimmed", settings)
    assert report.output is not None
    assert report.output.stat().st_size < wheel.stat().st_size
    assert behaviour(environment, report.output, package_tests) == expected
    assert not (environment.site / "greetings" / "tests").exists()
    assert verify_wheel(wheel, report.output).differences == ()

    # pip only finds everything back if RECORD is right.
    environment.pip("check")
    environment.pip("uninstall", "--yes", "greetings")
    assert not (environment.site / "greetings").exists()
    assert not environment.command("greet").exists()


def test_slimmed_wheel_is_a_healthy_archive(tmp_path: Path) -> None:
    """Every checksum in the zip file is right."""
    report = slim_wheel(build_wheel(tmp_path), tmp_path / "slimmed")
    assert report.output is not None
    with zipfile.ZipFile(report.output) as archive:
        assert archive.testzip() is None
