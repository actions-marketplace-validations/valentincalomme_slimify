# Slimify

Python Build Slimmer: Only What You Need.

## Inspect a wheel

Point slimify at a wheel you built. It lists the files that look unnecessary and estimates how much smaller the wheel would be without them. The wheel is not changed.

```console
$ slimify inspect dist/networkx-3.7-py3-none-any.whl
networkx-3.7-py3-none-any.whl (2.1 MB)

Tests: 307 files, 998.6 kB
   138.1 kB  networkx/drawing/tests/baseline/test_display_complex.png
    86.1 kB  networkx/algorithms/flow/tests/wlm3.gpickle.bz2
    ...
   528.9 kB  in 297 more (use --all to list them)

Not counted: 2 files with such a name that the package itself seems to use.

Without 307 files, the wheel would be about 998.6 kB (46.6%) smaller.
```

You can pass several wheels at once. Use `--all` to list every file, or `--json` for a report that other tools can read. The exit code is 0, also when files are found, and 2 when a wheel can't be read.

### What it looks for

| Category | Examples |
| --- | --- |
| `tests` | `tests/`, `test/`, `conftest.py`, and `test_*.py` files that define tests |
| `docs` | `docs/`, `examples/`, `benchmarks/`, `README.md` |
| `sources` | `.c`, `.cpp`, `.pyx` and similar, but not headers or `.pxd` files |
| `bytecode` | `__pycache__/`, and `.pyc` files next to their `.py` file |
| `leftovers` | `.gitignore`, `setup.py`, `pyproject.toml`, `.DS_Store` |

### What it leaves alone

A name alone can mislead: `django.test` is part of Django's public API. So slimify reads the code with `ast`, follows the imports from the rest of the package and from its entry points, and does not count the files it reaches. It also leaves out most files whose name appears in a string in the code, because the package may open them.

This is still an estimate. Slimify can't see imports in compiled code, names that are put together at runtime, or other packages that use your tests. Check the list before you exclude files.

## Background

Python packages sometimes contain unnecessary files which bloat the size needed to be downloaded over the internet.

Slimify is a package that provides several utilities regarding build size.

- Ability to warn/fail a build if the resulting artifact contains unnecessary file
- Ability to estimate the size reduction of a particular package
- Ability to suggest how to reduce the size (i.e. add ignore statements etc.)
- Ability to add build hooks that reduce the size of the package (i.e. remove assert statements, pyminify, replace spaces with tabs, remove comments, obfuscate/remame methods and variables, remove empty lines, increase line length, remove type hints (optional), remove docstrings (optional)
- Pre-commit hook to verify total size of build to catch potential random increases
- Find missing wheels
