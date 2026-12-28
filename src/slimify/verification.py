"""Compare two wheels by importing every module of both."""

import json
import os
import subprocess
import sys
import tempfile
import zipfile
from dataclasses import dataclass
from pathlib import Path

from slimify.inspection import open_wheel
from slimify.settings import Settings

__all__ = ["Difference", "Verification", "verify_wheel"]

TIMEOUT = 300

# Writes a line before and after each import, so that a crash can be told apart.
IMPORTER = """
import importlib, json, sys, warnings
warnings.simplefilter("ignore")
modules = json.loads(sys.stdin.read())
with open(sys.argv[1], "a", encoding="utf-8") as log:
    for module in modules:
        print(json.dumps([module, "started", None]), file=log, flush=True)
        names = None
        try:
            names = sorted(vars(importlib.import_module(module)))
            outcome = "ok"
        except BaseException as error:
            outcome = f"{type(error).__name__}: {error}"
        print(json.dumps([module, outcome, names]), file=log, flush=True)
"""


@dataclass(frozen=True)
class Difference:
    """A module that no longer behaves the same when it is imported."""

    module: str
    problem: str


@dataclass(frozen=True)
class Verification:
    """The result of comparing two wheels."""

    compared: tuple[str, ...]
    """Modules that could be imported from the first wheel and are in both."""
    not_importable: tuple[str, ...]
    """Modules that could not be imported from the first wheel either."""
    differences: tuple[Difference, ...]


def verify_wheel(
    before: str | os.PathLike[str], after: str | os.PathLike[str]
) -> Verification:
    """Import every module that both wheels have, and compare the results.

    This runs the code of the package, in the Python environment that slimify runs
    in. The dependencies of the package have to be installed there.

    Raises `InvalidWheelError` if a file is not a wheel, and `OSError` if it can't be
    opened.
    """
    modules = sorted(_modules(before) & _modules(after))
    old, new = _import_all(before, modules), _import_all(after, modules)

    differences = []
    for module in modules:
        old_outcome, old_names = old[module]
        new_outcome, new_names = new[module]
        if old_outcome != "ok":
            continue
        if new_outcome != "ok":
            differences.append(Difference(module, new_outcome))
        elif missing := sorted(old_names - new_names):
            differences.append(Difference(module, f"lost {', '.join(missing)}"))
    return Verification(
        compared=tuple(m for m in modules if old[m][0] == "ok"),
        not_importable=tuple(m for m in modules if old[m][0] != "ok"),
        differences=tuple(differences),
    )


def _modules(wheel: str | os.PathLike[str]) -> set[str]:
    with open_wheel(wheel, Settings()) as contents:
        return {
            module
            for module in contents.modules
            if all(part.isidentifier() for part in module.split("."))
            and not module.endswith("__main__")
        }


def _import_all(
    wheel: str | os.PathLike[str], modules: list[str]
) -> dict[str, tuple[str, set[str]]]:
    outcomes: dict[str, tuple[str, set[str]]] = {}
    with tempfile.TemporaryDirectory(
        prefix="slimify-", ignore_cleanup_errors=True
    ) as directory:
        site, log = Path(directory, "site"), Path(directory, "log")
        with zipfile.ZipFile(wheel) as archive:
            archive.extractall(site)
        roots = [site, *site.glob("*.data/purelib"), *site.glob("*.data/platlib")]
        paths = [*map(str, roots), os.environ.get("PYTHONPATH", "")]
        environment = {
            **os.environ,
            "PYTHONPATH": os.pathsep.join(filter(None, paths)),
            "PYTHONDONTWRITEBYTECODE": "1",
        }
        while remaining := [m for m in modules if m not in outcomes]:
            log.write_text("", encoding="utf-8")
            failure = "stopped the Python process"
            try:
                subprocess.run(
                    [sys.executable, "-c", IMPORTER, str(log)],
                    input=json.dumps(remaining).encode(),
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    cwd=site,
                    env=environment,
                    timeout=TIMEOUT,
                    check=False,
                )
            except subprocess.TimeoutExpired:
                failure = "did not finish"
            for line in log.read_text(encoding="utf-8").splitlines():
                module, outcome, names = json.loads(line)
                if outcome == "started":
                    outcome = failure
                outcomes[module] = (outcome, set(names or ()))
            if remaining[0] not in outcomes:
                msg = "Python could not be started to import the modules"
                raise OSError(msg)
    return outcomes
