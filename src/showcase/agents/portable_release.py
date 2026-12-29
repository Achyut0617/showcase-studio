"""Inspect a shared Showcase ZIP without the sender's job or extracting any files."""

import zipfile

from showcase.agents.release_check import RELEASE_FILES, check_member, checked_members


def package_editions(bundle: zipfile.ZipFile) -> tuple[str, ...]:
    """Require exactly every main member and, if present, a complete highlight."""
    prefixes = ("", "highlight/") if any(
        name.startswith("highlight/") for name in bundle.namelist()
    ) else ("",)
    expected = {prefix + name: {} for prefix in prefixes for name in RELEASE_FILES}
    checked_members(bundle, expected)
    return prefixes



MAX_TEXT_BYTES = 8 * 1024 * 1024


def read_text_member(bundle: zipfile.ZipFile, name: str) -> str:
    """Read bounded UTF-8 metadata without following links or extracting files."""
    entry = bundle.getinfo(name)
    check_member(entry)
    if entry.file_size > MAX_TEXT_BYTES:
        raise ValueError(f"Release metadata exceeds {MAX_TEXT_BYTES} bytes: {name}")
    with bundle.open(entry) as stream:
        data = stream.read(MAX_TEXT_BYTES + 1)
    if len(data) != entry.file_size or len(data) > MAX_TEXT_BYTES:
        raise ValueError(f"Invalid release metadata size: {name}")
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ValueError(f"Invalid UTF-8 release metadata: {name}") from exc
