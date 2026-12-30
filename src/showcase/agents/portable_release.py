"""Inspect a shared Showcase ZIP without the sender's job or extracting any files."""

import hmac
import re
import zipfile
from pathlib import Path

from showcase.agents.captions import captions
from showcase.agents.preview_bundle import parse_review, validated_inventory
from showcase.agents.preview_review import summarize_review
from showcase.agents.release_check import (
    RELEASE_FILES,
    check_member,
    checked_members,
    scan_archive,
    verify_member,
)
from showcase.agents.review_page import render_review


def package_editions(bundle: zipfile.ZipFile) -> tuple[str, ...]:
    """Require exactly every main member and, if present, a complete highlight."""
    prefixes = ("", "highlight/") if any(
        name.startswith("highlight/") for name in bundle.namelist()
    ) else ("",)
    expected = {prefix + name: {} for prefix in prefixes for name in RELEASE_FILES}
    checked_members(bundle, expected)
    return prefixes



MAX_TEXT_BYTES = 8 * 1024 * 1024
DEFAULT_MAX_UNPACKED_BYTES = 1024 * 1024 * 1024


def check_package_budget(bundle: zipfile.ZipFile, max_unpacked_bytes: int) -> int:
    """Bound decompression work before reading any member data."""
    if type(max_unpacked_bytes) is not int or max_unpacked_bytes <= 0:
        raise ValueError("Unpacked size limit must be a positive integer")
    total = 0
    for entry in bundle.infolist():
        check_member(entry)
        total += entry.file_size
        if total > max_unpacked_bytes:
            raise ValueError(
                f"Release exceeds unpacked size limit of {max_unpacked_bytes} bytes"
            )
    return total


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



def read_edition(bundle: zipfile.ZipFile, prefix: str) -> tuple[dict, dict]:
    """Validate a package edition's embedded report and derive its summary."""
    name = prefix + "review.json"
    try:
        report = parse_review(read_text_member(bundle, name))
        return summarize_review(report), validated_inventory(report)
    except (ValueError, RecursionError) as exc:
        raise ValueError(f"Invalid {name}: {exc}") from exc



def verify_edition(bundle: zipfile.ZipFile, prefix: str) -> dict:
    """Verify media bytes against the edition's own manifest."""
    review, inventory = read_edition(bundle, prefix)
    for name, expected in inventory.items():
        verify_member(bundle, bundle.getinfo(prefix + name), expected)
    for ext in ("srt", "vtt"):
        name = f"{prefix}showcase.{ext}"
        actual = read_text_member(bundle, name).replace("\r\n", "\n")
        if actual != captions(review["shots"], web=ext == "vtt"):
            raise ValueError(f"Captions disagree with reviewed shots: {name}")
    page = prefix + "review.html"
    if read_text_member(bundle, page).replace("\r\n", "\n") != render_review(review):
        raise ValueError(f"Review page differs from generated template: {page}")
    return review



def check_highlight(main: dict, highlight: dict) -> None:
    """A highlight must contain whole original shots in order, at most one minute."""
    if (highlight["duration_ms"] > 60000
            or highlight["voice"] != main["voice"]
            or highlight["shot_count"] >= main["shot_count"]):
        raise ValueError("Highlight duration, voice or shot count disagrees with main edition")
    keys = ("chapter", "kind", "text", "seconds", "simulated")
    originals = iter(tuple(shot[key] for key in keys) for shot in main["shots"])
    for shot in highlight["shots"]:
        candidate = tuple(shot[key] for key in keys)
        if not any(original == candidate for original in originals):
            raise ValueError("Highlight shots are not an ordered subset of the main edition")



def verify_bundle(bundle: zipfile.ZipFile, max_unpacked_bytes: int) -> dict:
    """Validate the exact open archive before any recipient file is written."""
    prefixes = package_editions(bundle)
    unpacked = check_package_budget(bundle, max_unpacked_bytes)
    reviews = {prefix: verify_edition(bundle, prefix) for prefix in prefixes}
    if "highlight/" in reviews:
        check_highlight(reviews[""], reviews["highlight/"])
    return {
        "file_count": len(bundle.infolist()),
        "unpacked_bytes": unpacked,
        "editions": {
            ("highlight" if prefix else "main"): {
                key: review[key] for key in (
                    "voice", "duration_ms", "shot_count", "simulated_shot_count",
                )
            }
            for prefix, review in reviews.items()
        },
    }


def validate_expected_digest(expected_sha256: str | None) -> None:
    if expected_sha256 is not None and not re.fullmatch(r"[0-9a-fA-F]{64}", expected_sha256):
        raise ValueError("Expected a 64-character hexadecimal SHA-256")


def package_result(path: Path, details: dict, summaries: dict, expected_sha256: str | None) -> dict:
    """Give verification and extraction the same archive trust claims."""
    if expected_sha256 is not None and not hmac.compare_digest(
        details["sha256"], expected_sha256.lower(),
    ):
        raise ValueError("Release archive SHA-256 does not match the supplied digest")
    return {
        "archive": str(path),
        **details,
        **summaries,
        "expected_sha256_matched": expected_sha256 is not None,
        "approval_verified": False,
    }


def verify_package(
    path: Path, *, expected_sha256: str | None = None,
    max_unpacked_bytes: int = DEFAULT_MAX_UNPACKED_BYTES,
) -> dict:
    """Check internal consistency, optionally matching an independently shared hash."""
    validate_expected_digest(expected_sha256)
    details, summaries = scan_archive(
        path, lambda bundle: verify_bundle(bundle, max_unpacked_bytes),
    )
    return package_result(path, details, summaries, expected_sha256)
