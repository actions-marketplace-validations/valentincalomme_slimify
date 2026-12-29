"""Tests for comparing two wheels."""

from pathlib import Path

from slimify.verification import Difference, verify_wheel
from tests.demo import build_wheel


def test_same_wheel(tmp_path: Path) -> None:
    """Modules in a data directory are found too, and tests that need pytest work."""
    wheel = build_wheel(
        tmp_path,
        {
            "greetings-1.0.data/purelib/extra.py": "import greetings",
            "greetings/__main__.py": "raise SystemExit",
            "greetings/not-a-module.py": "raise SystemExit",
        },
    )
    result = verify_wheel(wheel, wheel)
    assert result.differences == ()
    assert result.not_importable == ()
    assert result.compared == (
        "extra",
        "greetings",
        "greetings.cli",
        "greetings.core",
        "greetings.tests",
        "greetings.tests.test_core",
    )


def test_finds_differences(tmp_path: Path) -> None:
    """Errors, lost names and crashes are told apart, and later modules still run."""
    good = {f"greetings/{name}.py": "x = 1\ny = 2" for name in "abcd"}
    bad = {
        "greetings/a.py": "x = 1 / 0",
        "greetings/b.py": "x = 1",
        "greetings/c.py": "import os\nos._exit(3)",
        "greetings/d.py": "raise SystemExit",
    }
    result = verify_wheel(
        build_wheel(tmp_path / "old", good), build_wheel(tmp_path / "new", bad)
    )
    assert result.differences == (
        Difference("greetings.a", "ZeroDivisionError: division by zero"),
        Difference("greetings.b", "lost y"),
        Difference("greetings.c", "stopped the Python process"),
        Difference("greetings.d", "SystemExit: "),
    )
    assert "greetings.tests.test_core" in result.compared


def test_ignores_what_was_already_broken(tmp_path: Path) -> None:
    """A module that needs something else can't be compared."""
    wheel = build_wheel(tmp_path, {"greetings/a.py": "import not_installed"})
    result = verify_wheel(wheel, wheel)
    assert result.not_importable == ("greetings.a",)
    assert result.differences == ()
