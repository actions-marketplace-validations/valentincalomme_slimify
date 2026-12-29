# Contributing

You need [uv](https://docs.astral.sh/uv/) 0.14 or later and [just](https://just.systems). `uv tool install rust-just` installs just. uv downloads every version of Python that you don't have yet. [prek](https://prek.j178.dev) runs the git hooks, and `just install` sets it up.

| Command | What it does |
| --- | --- |
| `just` | List all commands |
| `just install` | Set up `.venv` and the git hooks |
| `just check` | Run the linters, type checker and tests |
| `just fix` | Fix what the linter can fix, and format the code |
| `just docs` | Build the documentation |
| `just test-on 3.14` | Run the tests on one version of Python |
| `just test-lowest` | Run the tests on the oldest Python, with the lowest versions that `pyproject.toml` allows |
| `just test-highest` | Run the tests on the newest Python, with the newest versions that exist |
| `just test-all` | Run the tests on every supported version, and with the lowest and highest dependencies |
| `just test-upcoming` | Run the tests on the Python that is still in development |

All test commands except `test-all` also take options for pytest, as in `just test-on 3.14 -k badge`. CI calls the same commands.

`test-on`, `test-lowest`, `test-highest`, `test-all` and `test-upcoming` use an environment of their own. They don't change `.venv` or `uv.lock`.

## When a new Python comes out

1. In the `justfile`, add the version to `test-all`, change `newest`, and set `upcoming` to the next one.
2. Add it to the classifiers in `pyproject.toml` and to the versions in `.github/workflows/ci.yml`.
