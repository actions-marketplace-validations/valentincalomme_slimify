"""A release only goes out when the tag, the version and the changelog agree."""

import datetime
import re
from pathlib import Path

import pytest
import release

ROOT = Path(__file__).parent.parent
DATE = datetime.date(2027, 2, 3)
BEFORE = "# Changelog\n\n## Unreleased\n\n- New.\n\n## 0.1.0 (2027-01-01)\n\n- Old.\n"
URL = "https://github.com/someone/slimify"


def test_cut_moves_the_unreleased_changes_to_the_version() -> None:
    """The changes get a version and a date, and Unreleased is empty again."""
    after = release.cut(BEFORE, "0.2.0", DATE)
    assert "## Unreleased\n\n## 0.2.0 (2027-02-03)\n\n- New.\n\n## 0.1.0" in after
    assert release.notes(after, "0.2.0") == "- New.\n"
    assert release.notes(after, "0.1.0") == "- Old.\n"


def test_a_trial_version_leaves_its_changes_unreleased() -> None:
    """They get a heading when the real version comes out."""
    assert release.cut(BEFORE, "0.2.0rc0", DATE) == BEFORE
    assert release.notes(BEFORE, "0.2.0rc0") == "- New.\n"
    release.check("v0.2.0rc0", "0.2.0rc0", BEFORE, URL, "someone/slimify")


@pytest.mark.parametrize(
    "version", ["0.1.0", "0.2", "v0.2.0", "0.2.0.dev0", "0.2.0-rc0"]
)
def test_cut_refuses_a_wrong_version(version: str) -> None:
    """A version is new, and is written the way PyPI writes it."""
    with pytest.raises(release.ReleaseError):
        release.cut(BEFORE, version, DATE)


def test_cut_refuses_an_empty_release() -> None:
    """A release without changes for users is a mistake."""
    after = release.cut(BEFORE, "0.2.0", DATE)
    with pytest.raises(release.ReleaseError, match="nothing under Unreleased"):
        release.cut(after, "0.3.0", DATE)


def test_bump_changes_only_the_version() -> None:
    """The rest of the module stays as it is."""
    source = '"""Doc."""\n\n__version__ = "0.1.0"\n'
    after = release.bump(source, "0.2.0rc0")
    assert after == '"""Doc."""\n\n__version__ = "0.2.0rc0"\n'
    assert release.current(after) == "0.2.0rc0"


def test_bump_refuses_a_module_without_a_version() -> None:
    """Otherwise the release would keep the old version."""
    with pytest.raises(release.ReleaseError, match="has no line"):
        release.bump("", "0.2.0")


@pytest.mark.parametrize("old", ["main", "v0.1.0"])
def test_pin_updates_the_action_and_the_hook(old: str) -> None:
    """People copy these examples, so they show the newest release."""
    page = f"- uses: valentincalomme/slimify@{old}\n    rev: {old}  # note\n"
    after = "- uses: valentincalomme/slimify@v0.2.0\n    rev: v0.2.0  # note\n"
    assert release.pin(page, "0.2.0") == after
    assert release.pin(page, "0.2.0rc0") == page


def test_the_documentation_has_both_examples() -> None:
    """If they move to another page, the script has to know."""
    assert len(release.PIN.findall(release.PINNED.read_text(encoding="utf-8"))) == 2


def test_prepare_leaves_all_files_alone_after_an_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A half prepared release is hard to notice."""
    for name, text in (("CHANGELOG", BEFORE), ("SOURCE", "nothing"), ("PINNED", "")):
        path = tmp_path / name
        path.write_text(text, encoding="utf-8")
        monkeypatch.setattr(release, name, path)
    with pytest.raises(release.ReleaseError):
        release.prepare("0.2.0")
    assert (tmp_path / "CHANGELOG").read_text(encoding="utf-8") == BEFORE


def test_check_accepts_a_tag_that_fits() -> None:
    """No error means that the release can go on."""
    release.check("v0.1.0", "0.1.0", BEFORE, URL, "someone/slimify")


@pytest.mark.parametrize(
    ("tag", "version", "repository", "message"),
    [
        ("v0.2.0", "0.1.0", "someone/slimify", "does not match"),
        ("v0.2.0", "0.2.0", "someone/slimify", "nothing under 0.2.0"),
        ("v0.1.0.dev0", "0.1.0.dev0", "someone/slimify", "not a version to release"),
        ("v0.1.0", "0.1.0", "someone/fork", "someone/fork"),
    ],
)
def test_check_refuses_a_tag_that_does_not_fit(
    tag: str, version: str, repository: str, message: str
) -> None:
    """Each mistake has a message that says what is wrong."""
    with pytest.raises(release.ReleaseError, match=message):
        release.check(tag, version, BEFORE, URL, repository)


def test_the_changelog_has_a_place_for_new_changes() -> None:
    """Contributors add their line there."""
    assert release.UNRELEASED in release.CHANGELOG.read_text(encoding="utf-8")


@pytest.mark.parametrize("name", ["README.md", "CHANGELOG.md"])
def test_links_also_work_outside_the_repository(name: str) -> None:
    """PyPI shows the README and GitHub releases show the changelog."""
    text = (ROOT / name).read_text(encoding="utf-8")
    assert re.findall(r"\]\((?!https://)[^)]*\)", text) == []
