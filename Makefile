#---------------------------------------- Setup ---------------------------------------#

SRC_DIR = src/
TESTS_DIR = tests/

# The supported versions, oldest first. The upcoming one has no final release yet.
PYTHONS = 3.11 3.12 3.13 3.14 3.15
OLDEST_PYTHON = 3.11
NEWEST_PYTHON = 3.15
UPCOMING_PYTHON = 3.16

# Runs in an environment of its own, and leaves .venv and uv.lock as they are
ISOLATED = uv run --isolated --no-default-groups --group test
PYTEST = pytest --doctest-modules

MODULES = ${SRC_DIR} ${TESTS_DIR}

# Required .PHONY targets
.PHONY: all clean

#-------------------------------- Installation scripts --------------------------------#

.PHONY: init install build lock upgrade

# Run this command to setup the project
init: install

# Installs main and dev dependencies
install: lock
	uv sync --all-extras --dev --locked
	uv run pre-commit install --install-hooks

# Build the package
build:
	uvx --from build pyproject-build --installer uv

# Publish the package to Pypi
publish: build
	uvx twine upload dist/*

# Lock the dependency versions
lock:
	uv lock

# Upgrade all dependencies given the dependency constraints
upgrade:
	uv lock --upgrade
	make install
	@if ! git diff --exit-code --quiet uv.lock; then \
		uv run pre-commit autoupdate; \
		fi

#------------------------------------- CI scripts -------------------------------------#

.PHONY: ci fix qa test docs test-all test-lowest test-highest test-upcoming

# Run a local CI pipeline
ci: qa docs test build

# Code quality checks
qa:
	uv run lint-imports
	uv run ruff check --no-fix --preview ${MODULES}
	uv run mypy --incremental ${MODULES}
	uv run pyright

# Run tests (including doctests) and compute coverage
test:
	uv run pytest --cov=${SRC_DIR} --doctest-modules

# Run tests on one Python version, for example: make test-3.14
# uv downloads that version if needed
test-3.%:
	${ISOLATED} --python 3.$* ${PYTEST}

# Run tests with the lowest versions that pyproject.toml allows
test-lowest:
	${ISOLATED} --python ${OLDEST_PYTHON} --resolution lowest-direct ${PYTEST}

# Run tests with the newest versions that exist, instead of those in uv.lock
test-highest:
	${ISOLATED} --python ${NEWEST_PYTHON} --upgrade ${PYTEST}

# Run tests on the upcoming Python, where using something deprecated is an error
test-upcoming:
	${ISOLATED} --python ${UPCOMING_PYTHON} --upgrade ${PYTEST} \
		-W error::DeprecationWarning -W error::PendingDeprecationWarning

# Run tests on every supported version, and with the lowest and newest dependencies
test-all: $(addprefix test-,${PYTHONS}) test-lowest test-highest

# Build the documentation and break on any warnings/errors. The examples that need the
# linters are tested here, because the isolated tests don't have those.
docs:
	uv run pytest tests/usage/test_concise.py
	uv run mkdocs build --strict

# Fixes issues in the codebase
fix:
	uv run ruff check ${MODULES} --fix --preview
	uv run ruff format ${MODULES}
