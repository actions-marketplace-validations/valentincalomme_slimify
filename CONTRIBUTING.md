# Contributing

You need [uv](https://docs.astral.sh/uv/) 0.14 or later, and make. uv downloads every version of Python that you don't have yet.

| Command | What it does |
| --- | --- |
| `make install` | Set up `.venv` and the git hooks |
| `make test` | Run the tests, with coverage |
| `make qa` | Run the linters and type checkers |
| `make fix` | Fix what the linter can fix, and format the code |
| `make docs` | Build the documentation |
| `make test-3.14` | Run the tests on one version of Python |
| `make test-lowest` | Run the tests on the oldest Python, with the lowest versions that `pyproject.toml` allows |
| `make test-highest` | Run the tests on the newest Python, with the newest versions that exist |
| `make test-all` | Run the tests on every supported version, and with the lowest and highest dependencies |
| `make test-upcoming` | Run the tests on the Python that is still in development |

`make -j3 test-all` runs three at a time. CI calls the same commands.

The commands behind `make test-` use an environment of their own. They don't change `.venv` or `uv.lock`.

## When a new Python comes out

1. In the `Makefile`, add the version to `PYTHONS`, change `NEWEST_PYTHON`, and set `UPCOMING_PYTHON` to the next one.
2. Add it to the classifiers in `pyproject.toml` and to the versions in `.github/workflows/ci.yml`.
