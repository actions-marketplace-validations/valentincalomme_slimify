# Check wheels in CI

`slimify check` fails when a wheel holds unnecessary files, or when it is larger than you allow. This catches a data file or a test directory before it is published.

```console
--8<-- "tests/usage/check.console"
```

The exit code is 0 when all is well, 1 when a wheel fails, and 2 when something else is wrong, such as a file that can't be read.

## In GitHub Actions

Check the wheels after building them:

```yaml
- run: uv build
- run: uvx --from git+https://github.com/valentincalomme/slimify slimify check dist/*.whl --max-size 500kB
```

Or slim them before publishing:

```yaml
- run: uv build
- run: uvx --from git+https://github.com/valentincalomme/slimify slimify slim dist/*.whl --in-place
```

## Compare the wheels

`slimify verify` imports every module of both wheels, and exits with 1 if a module stops working or loses a name.

```console
--8<-- "tests/usage/verify.console"
```

This runs the code of the package, so its dependencies have to be installed in the same environment as slimify. Modules that can't be imported from the first wheel either are listed, and don't count.

Importing is a first check. To be sure, install the slimmed wheel and run your own tests against it.
