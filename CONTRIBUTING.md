# Contributing

You need [uv](https://docs.astral.sh/uv/) 0.14 or later and [just](https://just.systems). `uv tool install rust-just` installs just. uv downloads every version of Python that you don't have yet. [prek](https://prek.j178.dev) runs the git hooks, and `just install` sets it up.

| Command | What it does |
| --- | --- |
| `just` | List all commands |
| `just install` | Set up `.venv` and the git hooks |
| `just check` | Run the linters, type checker and tests |
| `just fix` | Fix what the linter can fix, and format the code |
| `just check-commits` | Check the messages of the commits that are not on `main` yet |
| `just docs` | Build the documentation |
| `just test-on 3.14` | Run the tests on one version of Python |
| `just test-lowest` | Run the tests on the oldest Python, with the lowest versions that `pyproject.toml` allows |
| `just test-highest` | Run the tests on the newest Python, with the newest versions that exist |
| `just test-all` | Run the tests on every supported version, and with the lowest and highest dependencies |
| `just test-upcoming` | Run the tests on the Python that is still in development |

All test commands except `test-all` also take options for pytest, as in `just test-on 3.14 -k badge`. CI calls the same commands.

`test-on`, `test-lowest`, `test-highest`, `test-all` and `test-upcoming` use an environment of their own. They don't change `.venv` or `uv.lock`.

## Pull requests and commits

A pull request makes one change that you can describe in one sentence. If its title needs the word "and", it is probably two. Start each one from `main`, not from another open pull request.

Pull requests are squashed: each becomes one commit on `main`, with the title of the pull request as its first line and your commits listed below it. So the title and every commit have the same format:

```text
feat: limit the size of a wheel

Wheels grow without anyone noticing. A limit makes CI fail before
such a wheel is released.
```

- The first line is `type: description`, with at most 72 characters. The description starts with a verb in lowercase, as in "add" or "fix", and has no period at the end.
- Leave out a scope, as in `feat(cli):`. Put an exclamation mark before the colon if the change breaks something for users, as in `feat!: remove licenses by default`.
- If the first line doesn't say why, explain it after an empty line. Also mention what you tried and dropped. The next person or agent who works on the branch can't see that in the code.

| Type | Use it when |
| --- | --- |
| `feat` | Users can do something new |
| `fix` | Something that was wrong for users now works |
| `perf` | It does the same, but faster or with less memory |
| `refactor` | The code changed, but what it does stayed the same |
| `docs` | Only documentation changed |
| `test` | Only tests changed |
| `build` | The package, its dependencies or the way it is built changed |
| `ci` | The workflows on GitHub changed |
| `chore` | Nothing above fits |

`just install` adds a git hook that checks each message when you commit. A pull request checks its title and all its commits. Messages that git writes for a merge or a revert are fine as they are.

If a commit fails the check, `just check-commits` shows which one. Change the last message with `git commit --amend`, or older ones with `git rebase -i origin/main`, and push with `--force-with-lease`.

### Changelog entries

An entry is a file in `changes` with one line of text. The file is named after the pull request and the kind of change, as in `12.added.md`. `just lint` checks these rules:

| Kind | Starts with | Example |
| --- | --- | --- |
| `added` | Add | Add `slimify badge`, which makes a badge with the percentage saved. |
| `changed` | Any verb | Show sizes in kB instead of KiB. |
| `deprecated` | Deprecate | Deprecate `--fast`. Use `--level 1` instead. |
| `removed` | Remove | Remove support for Python 3.11. |
| `fixed` | Fix | Fix reading `slimify.toml` on Windows. |
| `security` | Fix | Fix writing files outside the output folder. |

It ends with a period and has at most 250 characters.

### What belongs where

Ask who needs to know it, and when.

| Place | What it holds |
| --- | --- |
| Commit | Why this step was made, for someone who traces a line of code later |
| Pull request description | The whole change, the alternatives you rejected, and how you tested it |
| Changelog entry | What users will notice, in their words. Internal work stays out |
| Documentation | How it works now, for users |
| This guide | A rule that the next contributor has to follow. If a tool can check it, make it a check instead |
| Spec or decision record | A choice that shapes later work and is costly to reverse, such as "slimify only removes unnecessary files by default". Write it before you build |
| Code comment | A surprise that only matters at that line |

Commits and pull requests describe a moment. Documentation, this guide and specs have to stay true. When someone needs to know something without searching the history, move it to one of those.

## When a new Python comes out

1. In the `justfile`, add the version to `test-all`, change `newest`, and set `upcoming` to the next one.
2. Add it to the classifiers in `pyproject.toml` and to the versions in `.github/workflows/ci.yml`.
