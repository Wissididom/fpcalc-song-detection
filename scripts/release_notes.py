#!/usr/bin/env python3
"""
Check a release tag and print its release notes.

    python3 scripts/release_notes.py v1.2.3

Fails unless the tag is v<version> for the version in
fpcalc_song_detection/__init__.py and CHANGELOG.md has a non-empty
"## [<version>]" section. Prints that section's text (without the
heading). Only uses the standard library, so CI can run it without
installing anything.
"""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def package_version(root=ROOT):
    text = (root / "fpcalc_song_detection" / "__init__.py").read_text(encoding="utf-8")
    match = re.search(r'^__version__ = "([^"]+)"', text, re.MULTILINE)
    if not match:
        raise ValueError("__version__ not found in fpcalc_song_detection/__init__.py")
    return match.group(1)


def changelog_section(changelog, version):
    """The text of the "## [version]" section, without its heading."""
    match = re.search(rf"^## \[{re.escape(version)}\][^\n]*\n(.*?)(?=^## \[|\Z)", changelog, re.MULTILINE | re.DOTALL)
    if not match or not match.group(1).strip():
        raise ValueError(f"CHANGELOG.md has no (or an empty) section for {version}")
    # drop link reference definitions ("[1.2.3]: https://...") at the end
    return re.sub(r"(?m)^\[[^\]]+\]: \S+\s*$", "", match.group(1)).strip()


def release_notes(tag, root=ROOT):
    version = package_version(root)
    if tag != f"v{version}":
        raise ValueError(f"tag {tag} doesn't match __version__ {version} (expected v{version})")
    return changelog_section((root / "CHANGELOG.md").read_text(encoding="utf-8"), version)


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(f"usage: {sys.argv[0]} TAG")
    try:
        print(release_notes(sys.argv[1]))
    except (OSError, ValueError) as e:
        sys.exit(f"error: {e}")
