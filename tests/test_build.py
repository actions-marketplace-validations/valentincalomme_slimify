"""Tests for building a wheel."""

import importlib.util
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from slimify import _build, cli
from slimify._build import BuildError, build_wheel
from tests.demo import WHEEL_NAME
from tests.demo import build_wheel as demo_wheel

ROOT = Path(__file__).parents[1]


@pytest.fixture
def commands(monkeypatch: pytest.MonkeyPatch) -> list[list[str]]:
    """Replace the build tool, and return the commands that it is given."""
    calls: list[list[str]] = []

    def fake(command: list[str], **_: object) -> subprocess.CompletedProcess[bytes]:
        calls.append(command)
        if "broken" not in command[-1]:
            demo_wheel(Path(command[-2]))
        return subprocess.CompletedProcess(command, 0, b"some output")

    monkeypatch.setattr(_build.subprocess, "run", fake)
    monkeypatch.setattr(shutil, "which", lambda _: None)
    monkeypatch.setattr(importlib.util, "find_spec", lambda _: None)
    return calls


def test_prefers_build(
    tmp_path: Path, commands: list[list[str]], monkeypatch: pytest.MonkeyPatch
) -> None:
    """It is what the hook installs."""
    spec = importlib.util.spec_from_loader("build", None, origin="here")
    monkeypatch.setattr(importlib.util, "find_spec", lambda _: spec)
    monkeypatch.setattr(shutil, "which", lambda _: "uv")
    assert build_wheel(ROOT, tmp_path).name == WHEEL_NAME
    assert commands[0][:3] == [sys.executable, "-m", "build"]


def test_uses_uv_otherwise(
    tmp_path: Path, commands: list[list[str]], monkeypatch: pytest.MonkeyPatch
) -> None:
    """A directory called build is not the build tool."""
    spec = importlib.util.spec_from_loader("build", None)
    monkeypatch.setattr(importlib.util, "find_spec", lambda _: spec)
    monkeypatch.setattr(shutil, "which", lambda _: "uv")
    build_wheel(ROOT, tmp_path)
    assert commands[0][:2] == ["uv", "build"]


@pytest.mark.usefixtures("commands")
def test_needs_a_tool(tmp_path: Path) -> None:
    """The message says what to install."""
    with pytest.raises(BuildError, match="install build or uv"):
        build_wheel(ROOT, tmp_path)


@pytest.mark.usefixtures("commands")
def test_shows_why_a_build_fails(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The output of the tool is what helps."""
    monkeypatch.setattr(shutil, "which", lambda _: "uv")
    with pytest.raises(BuildError, match="could not be built:\nsome output"):
        build_wheel(Path("broken"), tmp_path)


@pytest.mark.usefixtures("commands")
def test_commands_can_build(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """The wheel is looked at, and does not stay behind."""
    monkeypatch.setattr(shutil, "which", lambda _: "uv")
    monkeypatch.chdir(tmp_path)
    assert cli.main(["inspect", "--build", "--json"]) == 0
    [report] = json.loads(capsys.readouterr().out)
    assert not Path(report["wheel"]).exists()
    assert cli.main(["check", "--build"]) == 1
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize("arguments", [["check"], ["inspect", "x.whl", "--build"]])
def test_needs_wheels_or_build(
    arguments: list[str], capsys: pytest.CaptureFixture[str]
) -> None:
    """One of the two, not none and not both."""
    assert cli.main(arguments) == 2
    assert "--build to build one" in capsys.readouterr().err
