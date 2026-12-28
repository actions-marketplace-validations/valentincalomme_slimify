# Changelog

## Unreleased

- Add `slimify inspect`, which lists the unnecessary files in a built wheel and estimates how much smaller it would be without them.
- Add `slimify slim`, which writes a smaller wheel. It removes unnecessary files, and on request comments (`--level comments`) and docstrings (`--docstrings trim` or `remove`). `--dry-run` shows what would change.
- Add `slimify check`, which fails when a wheel holds unnecessary files or is too large.
- Add `slimify verify`, which imports every module of two wheels and reports differences.
- Add `slimify badge`, which makes a badge with the percentage saved.
- Read settings from `slimify.toml`, `.slimify.toml`, `pyproject.toml` and environment variables.
- Support Python 3.11.
