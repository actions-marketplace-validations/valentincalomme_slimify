# See what a wheel is made of

`slimify inspect` shows what takes the space in a wheel, and which files it could do without. The wheel is not changed.

```console
--8<-- "tests/usage/inspect.console"
```

Add `--build` instead of a wheel to build the project in the current directory and look at the result.

## How to read it

- Sizes and shares are of the download, so after compression. They add up to the size of the wheel.
- Code, comments and docstrings are parts of the same modules. Slimify measures how much smaller each module gets without its comments, and then without its docstrings.
- "Compiled code" is files such as `.so` and `.pyd`, "Type stubs" is `.pyi` files, and "Other files" is everything else that is installed, such as data.
- "Metadata" is what installers need, and the end of the zip file.
- "Unnecessary" marks files that `slimify slim` removes. [Slim a wheel](slimming.md#unnecessary-files) explains how it finds them.

Comments and docstrings count in full here, licences included. What `slimify slim` can save is a little less, because it keeps some of them.

## For other tools

`--json` prints the full report, with sizes in bytes and the installed size of each part. `--markdown` prints tables for a pull request or the summary of a CI run:

```console
--8<-- "tests/usage/markdown.console"
```
