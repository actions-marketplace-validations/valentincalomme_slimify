"""Tests for the command line interface."""

import json
import subprocess
import sys
from pathlib import Path

import pytest

from slimify.cli import main
from tests.conftest import MakeWheel

FILES = {
    "demo/__init__.py": "",
    **{f"demo/tests/test_{n:02}.py": "def test(): ..." for n in range(12)},
}


def test_lists_files_and_savings(
    make_wheel: MakeWheel, capsys: pytest.CaptureFixture[str]
) -> None:
    """The report shows the largest files and sums up the rest."""
    assert main(["inspect", str(make_wheel(FILES))]) == 0
    output = capsys.readouterr().out
    assert output.startswith("demo-1.0-py3-none-any.whl (")
    assert "Tests: 12 files" in output
    assert "demo/tests/test_09.py" in output
    assert "demo/tests/test_10.py" not in output
    assert "in 2 more (use --all to list them)" in output
    assert "Without 12 files, the wheel would be about" in output


def test_all_lists_every_file(
    make_wheel: MakeWheel, capsys: pytest.CaptureFixture[str]
) -> None:
    """With --all, nothing is summed up."""
    assert main(["inspect", "--all", str(make_wheel(FILES))]) == 0
    output = capsys.readouterr().out
    assert all(path in output for path in FILES if "tests" in path)
    assert "more" not in output


def test_clean_wheel(make_wheel: MakeWheel, capsys: pytest.CaptureFixture[str]) -> None:
    """A tidy wheel is reported as such."""
    assert main(["inspect", str(make_wheel({"demo/__init__.py": ""}))]) == 0
    assert "No unnecessary files found." in capsys.readouterr().out


def test_json(make_wheel: MakeWheel, capsys: pytest.CaptureFixture[str]) -> None:
    """The JSON report is complete."""
    wheel = make_wheel(FILES)
    assert main(["inspect", "--json", str(wheel)]) == 0
    [report] = json.loads(capsys.readouterr().out)
    assert report["wheel"] == str(wheel)
    assert report["size"] == wheel.stat().st_size
    assert report["savings"] == sum(file["savings"] for file in report["flagged"])
    assert len(report["flagged"]) == 12
    assert report["flagged"][0]["category"] == "tests"
    assert report["in_use"] == []


def test_bad_file_does_not_stop_the_others(
    make_wheel: MakeWheel, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Every readable wheel is still reported, and the exit code tells."""
    missing = tmp_path / "missing.whl"
    assert main(["inspect", str(missing), str(make_wheel(FILES))]) == 2
    captured = capsys.readouterr()
    assert "missing.whl: No such file or directory" in captured.err
    assert "Tests: 12 files" in captured.out


def test_control_characters_are_escaped(
    make_wheel: MakeWheel, capsys: pytest.CaptureFixture[str]
) -> None:
    """A file name in a wheel can't send commands to the terminal."""
    wheel = make_wheel({"demo/tests/\x1b[2J\u00e9.txt": ""})
    main(["inspect", str(wheel)])
    assert r"demo/tests/\x1b[2J\xe9.txt" in capsys.readouterr().out


def test_runs_as_a_module() -> None:
    """`python -m slimify` works."""
    command = [sys.executable, "-m", "slimify", "--version"]
    result = subprocess.run(command, capture_output=True, text=True, check=True)
    assert result.stdout.strip() == "0.0.1"
