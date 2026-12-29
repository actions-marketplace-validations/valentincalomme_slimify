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

## Changelog

If people who use slimify will notice your change, describe it in the same pull request, with `just change added 12`. That makes a small file in [changes](changes/README.md), so two pull requests never change the same lines. [towncrier](https://towncrier.readthedocs.io) puts them together at a release.

You can also write the file by hand, without installing anything: `changes/12.added.md`, with one sentence in it.

`just changes` shows what the changelog will say. That text becomes the release notes on GitHub, and the [changelog page](docs/changelog.md) of the documentation.

## Releasing

1. On a branch, run `just release 0.2.0`. It sets the version, moves the files in `changes` into `CHANGELOG.md`, and updates the examples for the action and the hook. Read the changelog once more, put the most important changes first, and merge the branch into `main`.
2. Tag the merge commit and push the tag: `git tag v0.2.0 && git push origin v0.2.0`. Or make a release with that tag on the [releases page](https://github.com/valentincalomme/slimify/releases/new). **This publishes the release.** A version on PyPI can be hidden, but never replaced.

The `release` workflow does the rest. It checks that the tag is on `main` and matches the version, the changelog and the repository. It runs CI, publishes to PyPI, and makes the GitHub release.

Before 1.0, a new middle number (0.2.0) can break things, and a new last number (0.1.1) only fixes them. From 1.0 on, only a new first number breaks things.

To let people try a version first, release `0.2.0rc0` in the same way. `pip install slimify` ignores it. Its changes stay in `changes` until `0.2.0` itself.

To see what a release would look like, run `just release 0.2.0`, `just build` and `just notes 0.2.0`, and then `git restore --staged --worktree .` to undo it. Commit your own work first.

### How publishing is set up

PyPI trusts one workflow, `release.yml` in `valentincalomme/slimify`, with the environment `pypi`. No token is stored anywhere. If the repository or the workflow gets another name, change it in the [publishing settings on PyPI](https://pypi.org/manage/project/slimify/settings/publishing/), and in `pyproject.toml`.

If the environment has a required reviewer, a release waits for their approval before it goes to PyPI.
