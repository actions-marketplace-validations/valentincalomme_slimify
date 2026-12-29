"""Tests for measuring what gets installed along with a wheel."""

import itertools
import threading
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest
from pip._vendor.packaging.markers import Marker

from slimify import dependencies
from slimify.dependencies import (
    DependencyError,
    _applies,
    _download_size,
    download_wheel,
    measure_dependencies,
)
from slimify.inspection import InvalidWheelError
from tests.demo import build_package


@pytest.fixture
def index(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Return a directory where pip finds packages, and nowhere else."""
    monkeypatch.setenv("PIP_NO_INDEX", "1")
    monkeypatch.setenv("PIP_FIND_LINKS", str(tmp_path / "index"))
    monkeypatch.setenv("PIP_CONFIG_FILE", str(tmp_path / "none"))
    return tmp_path / "index"


def test_no_dependencies(tmp_path: Path, index: Path) -> None:
    """The wheel itself is not one of them."""
    result = measure_dependencies(build_package(tmp_path, "app", 10))
    assert (result.packages, result.direct, result.size) == ((), (), 0)
    assert result.environment.startswith("Python 3.")


def test_shared_dependencies(tmp_path: Path, index: Path) -> None:
    """What another dependency needs too is not freed, also when they go in circles."""
    sizes = {
        path.stem.split("-")[0]: path.stat().st_size
        for path in (
            build_package(index, "a", 1000, ["shared", "only_a", "app"]),
            build_package(index, "only_a", 2000, ["a"]),
            build_package(index, "b", 3000, ["Shared>=1", "c"]),
            build_package(index, "shared", 4000),
            build_package(index, "c", 5000),
        )
    }
    app = build_package(tmp_path, "app", 10, ["a", "b", "c"])
    result = measure_dependencies(app)

    assert {p.name: p.size for p in result.packages} == sizes
    assert result.size == sum(sizes.values())
    needed_by = {p.name: p.needed_by for p in result.packages}
    assert needed_by == {
        "a": ("app", "only_a"),
        "b": ("app",),
        "c": ("app", "b"),
        "only_a": ("a",),
        "shared": ("a", "b"),
    }
    assert [
        (d.package.name, d.total, d.freed, d.freed_packages) for d in result.direct
    ] == [
        (
            "a",
            sizes["a"] + sizes["only_a"] + sizes["shared"],
            sizes["a"] + sizes["only_a"],
            2,
        ),
        ("b", sizes["b"] + sizes["shared"] + sizes["c"], sizes["b"], 1),
        ("c", sizes["c"], 0, 0),
    ]


def test_extras_and_conditions(tmp_path: Path, index: Path) -> None:
    """Extras count when asked for, also those of a dependency."""
    build_package(index, "web", 10, ["fast; extra == 'speed'", "slow"])
    for name in ("fast", "slow", "tool"):
        build_package(index, name, 10)
    requires = [
        "web[speed]",
        "tool; extra == 'dev'",
        "absent; python_version < '3'",
        "absent; sys_platform == 'nowhere'",
    ]
    app = build_package(tmp_path, "app", 10, requires)
    plain = measure_dependencies(app)
    assert {p.name for p in plain.packages} == {"web", "fast", "slow"}
    [web] = plain.direct
    assert web.freed == plain.size

    more = measure_dependencies(app, ["dev"])
    assert {d.package.name for d in more.direct} == {"web", "tool"}


def test_errors(tmp_path: Path, index: Path) -> None:
    """What goes wrong is said in one sentence, with what pip says about it."""
    app = build_package(tmp_path, "app", 10, ["missing"])
    with pytest.raises(DependencyError, match=r"(?s)pip can.t find .*missing"):
        measure_dependencies(app)
    plain = build_package(tmp_path, "plain", 10)
    with pytest.raises(DependencyError, match="no extra called 'nope'"):
        measure_dependencies(plain, ["nope"])
    broken = tmp_path / "broken-1.0-py3-none-any.whl"
    broken.write_bytes(b"")
    with pytest.raises(InvalidWheelError):
        measure_dependencies(broken)


def test_needs_a_tool(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Without pip and uv, the message says what to install."""
    monkeypatch.setattr(dependencies.importlib.util, "find_spec", lambda _: None)
    monkeypatch.setattr(dependencies.shutil, "which", lambda _: None)
    with pytest.raises(DependencyError, match="install one of them"):
        measure_dependencies(build_package(tmp_path, "app", 10))


@pytest.fixture
def server() -> Iterator[str]:
    """Serve one file, which is only asked for its size."""

    class Handler(BaseHTTPRequestHandler):
        def do_HEAD(self) -> None:
            found = self.path.startswith("/a.whl")
            self.send_response(200 if found else 404)
            self.send_header("Content-Length", "1234")
            self.end_headers()

        def log_message(self, format: str, *args: object) -> None:
            """Stay quiet."""

    with HTTPServer(("127.0.0.1", 0), Handler) as http:
        threading.Thread(target=http.serve_forever, daemon=True).start()
        yield f"http://127.0.0.1:{http.server_port}"
        http.shutdown()


def test_download_size(server: str, monkeypatch: pytest.MonkeyPatch) -> None:
    """The file is not downloaded, and a password never ends up in a message."""
    monkeypatch.setenv("no_proxy", "127.0.0.1")
    assert _download_size(f"{server}/a.whl") == 1234
    with pytest.raises(DependencyError, match=r"size of b\.whl .*404") as error:
        _download_size(f"{server}/b.whl?token=secret")
    assert "secret" not in str(error.value)


ENVIRONMENTS = [
    {
        "implementation_name": "cpython",
        "os_name": "posix",
        "platform_machine": "x86_64",
        "platform_python_implementation": "CPython",
        "platform_system": system,
        "python_full_version": f"{version}.1",
        "python_version": version,
        "sys_platform": platform,
        "extra": extra,
    }
    for system, platform in (("Linux", "linux"), ("Windows", "win32"))
    for version in ("3.9", "3.13")
    for extra in ("", "dev-tools")
]
MARKERS = [
    "python_version < '3.10'",
    'python_version>="3.10"',
    "python_version == '3.*'",
    "python_version != '3.9.*'",
    "python_full_version > '3.13.0'",
    "'3.10' <= python_version",
    "python_version in '3.9 3.10'",
    "sys_platform == 'win32' or extra == 'dev_tools'",
    "(sys_platform != 'win32' and python_version < '3.13') and extra == ''",
    "platform_system not in 'Windows Darwin'",
    "extra == 'Dev.Tools'",
    "platform_python_implementation != 'PyPy'",
]


@pytest.mark.parametrize("marker", MARKERS)
def test_conditions_mean_the_same_as_for_pip(marker: str) -> None:
    """Conditions are read without a library, so compare with the real one."""
    results = {
        (_applies(marker, values), Marker(marker).evaluate(values))
        for values in ENVIRONMENTS
    }
    assert results <= {(True, True), (False, False)}


def test_unreadable_condition_counts() -> None:
    """Pip chose what to install, so when in doubt it is needed."""
    markers = ["python_version ~= '3.9'", "unknown == 'x'", "os_name", "x ==", "f()"]
    for marker, values in itertools.product(markers, ENVIRONMENTS):
        assert _applies(marker, values)


def test_what_counts(tmp_path: Path, index: Path) -> None:
    """Leaving out a package leaves out what only it needs, and including adds it."""
    build_package(index, "Big_One", 10, ["huge", "shared"])
    build_package(index, "other", 10, ["shared"])
    build_package(index, "huge", 10)
    build_package(index, "shared", 10)
    app = build_package(tmp_path, "app", 10, ["Big_One", "other"])

    def counted(include: tuple[str, ...], exclude: tuple[str, ...]) -> set[str]:
        result = measure_dependencies(app, (), include, exclude)
        assert len(result.packages) == 4
        assert result.counted_size == sum(p.size for p in result.counted)
        return {package.name for package in result.counted}

    assert counted((), ()) == {"Big_One", "other", "huge", "shared"}
    assert counted((), ("big.one",)) == {"other", "shared"}
    assert counted((), ("huge", "shared")) == {"Big_One", "other"}
    assert counted(("big-one",), ()) == {"Big_One", "huge", "shared"}
    assert counted(("big-one",), ("huge",)) == {"Big_One", "shared"}
    assert counted(("nothing",), ()) == set()
    result = measure_dependencies(app)
    assert result.missing(["big-one", "typo"]) == ["typo"]


def test_download_wheel(tmp_path: Path, index: Path) -> None:
    """Only names and versions are accepted, since pip takes much more."""
    build_package(index, "other", 10)
    for number, name in enumerate(("other", "other==1.0", "Other >=1,<2")):
        directory = tmp_path / str(number)
        directory.mkdir()
        assert download_wheel(name, directory).name == "other-1.0-py3-none-any.whl"
    with pytest.raises(DependencyError, match="pip can't find"):
        download_wheel("other==2", tmp_path / "0")
    for bad in ("--help", "-r x", "./other", "https://x.y/z.whl", "a @ file:///b", ""):
        with pytest.raises(DependencyError, match="not the name of a package"):
            download_wheel(bad, tmp_path)
