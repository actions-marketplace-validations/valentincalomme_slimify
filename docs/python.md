# Use it from Python

Every command is also a function.

## Slim a wheel

```python
--8<-- "tests/usage/test_api.py:slim"
```

Without a directory, nothing is written and the report is the same. To replace a wheel, pass the directory that it is in.

`report.skipped` lists modules that slimify left as they were, with the reason. `report.reads_docstrings` lists modules that may notice that docstrings changed.

## List unnecessary files

```python
--8<-- "tests/usage/test_api.py:inspect"
```

## Compare two wheels

This runs the code of the package.

```python
--8<-- "tests/usage/test_api.py:verify"
```

## Use the settings of the project

This reads the same files and environment variables as the command line.

```python
--8<-- "tests/usage/test_api.py:settings"
```

## Errors

`InvalidWheelError` from `slimify.inspection` means that a file is not a wheel that slimify can read or rewrite. `SettingsError` from `slimify.settings` means that a setting is not understood.
