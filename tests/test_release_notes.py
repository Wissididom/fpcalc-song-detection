import importlib.util
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "release_notes.py"
spec = importlib.util.spec_from_file_location("release_notes", SCRIPT)
release_notes = importlib.util.module_from_spec(spec)
spec.loader.exec_module(release_notes)

CHANGELOG = """# Changelog

## [Unreleased]

## [1.2.0] - 2027-01-02

### Added
- Something new.

## [1.1.0] - 2026-12-01

- Older.

[1.2.0]: https://example.com/compare/v1.1.0...v1.2.0
"""


@pytest.fixture
def project(tmp_path):
    (tmp_path / "fpcalc_song_detection").mkdir()
    (tmp_path / "fpcalc_song_detection" / "__init__.py").write_text('"""Doc."""\n\n__version__ = "1.2.0"\n')
    (tmp_path / "CHANGELOG.md").write_text(CHANGELOG)
    return tmp_path


def test_release_notes(project):
    assert release_notes.release_notes("v1.2.0", project) == "### Added\n- Something new."


def test_release_notes_last_section_without_link_references(project):
    (project / "fpcalc_song_detection" / "__init__.py").write_text('__version__ = "1.1.0"\n')
    assert release_notes.release_notes("v1.1.0", project) == "- Older."


def test_release_notes_tag_must_match_version(project):
    with pytest.raises(ValueError, match="doesn't match __version__ 1.2.0"):
        release_notes.release_notes("v1.3.0", project)
    with pytest.raises(ValueError, match="expected v1.2.0"):
        release_notes.release_notes("1.2.0", project)


@pytest.mark.parametrize("changelog", ["# Changelog\n\n## [Unreleased]\n- x\n", "## [1.2.0] - 2027-01-02\n\n## [1.1.0]\n- y\n"])
def test_release_notes_needs_a_non_empty_section(project, changelog):
    (project / "CHANGELOG.md").write_text(changelog)
    with pytest.raises(ValueError, match="no \\(or an empty\\) section for 1.2.0"):
        release_notes.release_notes("v1.2.0", project)


def test_package_version_of_this_repository():
    from fpcalc_song_detection import __version__

    assert release_notes.package_version() == __version__
