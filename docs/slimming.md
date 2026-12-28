# Slim a wheel

`slimify slim` writes a smaller copy of a wheel, under the same name. Say where it goes with one of these:

- `-o DIRECTORY` writes it to another directory.
- `--in-place` replaces the wheel.
- `--dry-run` writes nothing, and reports what would change.

You can pass several wheels. A wheel that can't be made smaller is copied as it is.

## Try it first

A dry run does all the work and then throws the result away, so its numbers are exact.

```console
--8<-- "tests/usage/dry_run.console"
```

## Unnecessary files

By default slimify only removes files, and leaves your code as it is.

| Category | Examples |
| --- | --- |
| `tests` | `tests/`, `test/`, `conftest.py`, and `test_*.py` files that define tests |
| `docs` | `docs/`, `examples/`, `benchmarks/`, `README.md` |
| `sources` | `.c`, `.cpp`, `.pyx` and similar, but not headers or `.pxd` files |
| `bytecode` | `__pycache__/`, and `.pyc` files next to their `.py` file |
| `leftovers` | `.gitignore`, `setup.py`, `pyproject.toml`, `.DS_Store` |
| `chosen` | files that you asked to remove with `--remove` |

A name alone can mislead: `django.test` is part of Django's public API. So slimify reads the code with `ast`, follows the imports from the rest of the package and from its entry points, and leaves the files it reaches alone. It also leaves most files alone whose name appears in a string in the code, because the package may open them.

## Choose files yourself

Other packages may use your tests, and slimify can't see that. Use `--keep` for files that have to stay, and `--remove` for files that can go too. Both can be repeated, and `--keep` wins.

```console
--8<-- "tests/usage/keep.console"
```

A pattern is compared with the path once installed, such as `greetings/tests/data.csv`. A `*` matches any text, slashes included. The name of a directory covers everything in it. Put patterns between quotes, or your shell may fill them in.

Files that you keep are not changed either.

## Comments

With `--level comments`, comments are removed too. This includes directives such as `noqa` and `type: ignore`, which only matter to the people who develop the package.

These stay:

- licence and copyright notices, wherever they are
- the `#!` line and the encoding at the top of a file

Lines are left empty rather than removed, so that line numbers in tracebacks still match your repository.

## Docstrings

What to do with docstrings depends on the package, so it is a separate setting.

| `--docstrings` | What happens | Fits |
| --- | --- | --- |
| `keep` (default) | Nothing changes | Libraries that people use in an editor |
| `trim` | Sections such as `Args`, `Returns` and `Raises` go, and the rest stays | Libraries with a documentation site |
| `remove` | Docstrings go | Tools that are only used as a command |

Trimming understands the Google, NumPy and Sphinx styles. Examples and notes stay. Your documentation site is built from the repository, so it stays complete, but editors no longer show descriptions of parameters.

This is a module before slimming:

```python
--8<-- "tests/usage/docstrings/original.txt"
```

=== "Comments removed"

    ```python
    --8<-- "tests/usage/docstrings/keep.txt"
    ```

=== "Docstrings trimmed too"

    ```python
    --8<-- "tests/usage/docstrings/trim.txt"
    ```

=== "Docstrings removed too"

    ```python
    --8<-- "tests/usage/docstrings/remove.txt"
    ```

Some docstrings always stay, because people see them:

- those of functions with a `command`, `group` or `callback` decorator, which Click and Typer show as help
- the docstring of a module that uses its own `__doc__`, for example as the description of a command

If other code reads docstrings while running, slimify says so. Compare the wheels in that case:

```console
--8<-- "tests/usage/verify.console"
```

## Protect code

Two comments tell slimify to leave code alone:

- A comment that starts with `# slimify: keep` stays. Behind a docstring, or on the line with `def` or `class`, it keeps the docstring too.
- `# slimify: skip-file` anywhere in a file keeps the whole file as it is.

## When to slim

Slim a wheel after all other steps that change it, such as `auditwheel`, and before you sign or upload it. Slimify refuses wheels with a signature inside, because changing them would break it.
