# Configuration

Settings come from four places. Each one wins over the next:

1. options on the command line
2. environment variables
3. a file in the current directory
4. the defaults

## In a file

Slimify uses the first of these files that exists: `slimify.toml`, `.slimify.toml`, and `pyproject.toml` if it has a `tool.slimify` table. Files are not combined. Use `--config FILE` for a file in another place.

=== "slimify.toml"

    ```toml
    --8<-- "tests/usage/slimify.toml"
    ```

=== "pyproject.toml"

    ```toml
    --8<-- "tests/usage/pyproject.toml"
    ```

A key or value that slimify doesn't know is an error, so a typing mistake never passes unnoticed.

## In the environment

```console
--8<-- "tests/usage/environment.console"
```

Separate patterns with commas, as in `SLIMIFY_KEEP="greetings/tests/*,greetings/docs"`.

## All settings

| Key | Variable | Values | Default |
| --- | --- | --- | --- |
| `level` | `SLIMIFY_LEVEL` | `files` or `comments` | `files` |
| `docstrings` | `SLIMIFY_DOCSTRINGS` | `keep`, `trim` or `remove` | `keep` |
| `keep` | `SLIMIFY_KEEP` | patterns of files to leave alone | none |
| `remove` | `SLIMIFY_REMOVE` | patterns of extra files to remove | none |
| `max-size` | `SLIMIFY_MAX_SIZE` | a size such as `500kB` or `2MB`, for `slimify check` | no limit |

[Slim a wheel](slimming.md) explains the first four, and [Check wheels in CI](ci.md) the last.

A list of patterns replaces the list from a lower place, it does not add to it.
