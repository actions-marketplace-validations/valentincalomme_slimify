# Changelog

What changed in each release, for people who use slimify.

## Unreleased

### Added

- Add `slimify inspect`, which shows what a wheel is made of, lists its unnecessary files and estimates how much smaller it would be without them.
- Add `slimify slim`, which writes a smaller wheel. It removes unnecessary files, and on request comments (`--comments`) and parts of docstrings (`--docstrings`). `--dry-run` shows what would change.
- Add `slimify check`, which fails when a wheel holds unnecessary files or is too large.
- Add a GitHub Action, and a hook for prek and pre-commit, that fail when a wheel is too large.
- Add `slimify verify`, which imports every module of two wheels and reports differences.
- Add `slimify inspect --dependencies`, which shows the size with everything that gets installed, and what each dependency brings in.
- Add `max-total-size` for `slimify check`, a limit for a wheel with its dependencies. `include-dependencies` and `exclude-dependencies` choose which ones count.
- Add `slimify inspect --package`, which looks inside any package from the index.
- Add `slimify diagnose`, which finds the docstrings and files that a package breaks without, and shows what needs them.
- Add `slimify badge`, which makes a badge with the percentage saved.
- Read settings from `slimify.toml`, `.slimify.toml`, `pyproject.toml` and environment variables.
- Support Python 3.11, 3.14 and 3.15.
