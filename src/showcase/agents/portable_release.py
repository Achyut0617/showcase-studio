"""Inspect a shared Showcase ZIP without the sender's job or extracting any files."""

import zipfile

from showcase.agents.release_check import RELEASE_FILES, checked_members


def package_editions(bundle: zipfile.ZipFile) -> tuple[str, ...]:
    """Require exactly every main member and, if present, a complete highlight."""
    prefixes = ("", "highlight/") if any(
        name.startswith("highlight/") for name in bundle.namelist()
    ) else ("",)
    expected = {prefix + name: {} for prefix in prefixes for name in RELEASE_FILES}
    checked_members(bundle, expected)
    return prefixes
