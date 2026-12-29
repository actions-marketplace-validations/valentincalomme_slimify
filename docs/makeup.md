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

## Count the dependencies too

A small wheel can still mean a large download, because of the packages that it needs. Add `--dependencies` to see them:

```console
--8<-- "tests/usage/dependencies.console"
```

- "Brings in" is the size of a dependency together with everything that it needs.
- "Saves if dropped" leaves out what is needed for another reason too. Here, dropping `dates` saves nothing, because `payments` and `reports` need it as well.
- Sizes are of the download, for the newest versions that fit together.

Dependencies differ between systems and versions of Python. Slimify counts them for the ones that it runs on, so run it in each environment that you care about, for example in CI. Add `--extras NAMES` to count the dependencies of extras.

This needs pip or uv, which looks up the packages in the index that it is set up for. Nothing is installed. A dependency that has no wheel is an error, since building one would run its code.

Small numbers are not everything: writing the code of a dependency yourself means that you maintain it. Look first at a large dependency that you use for something small, and at whether it can be an extra.

## For other tools

`--json` prints the full report, with sizes in bytes and the installed size of each part. `--markdown` prints tables for a pull request or the summary of a CI run:

```console
--8<-- "tests/usage/markdown.console"
```
