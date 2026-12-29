"""Keep the local preview inventory consistent between export and verification."""

import json
import re
from hashlib import file_digest
from pathlib import Path

PREVIEW_ARTIFACTS = ("showcase.mp4", "showcase.srt", "showcase.vtt")
PREVIEW_SCHEMA_VERSION = 1


def artifact_details(path: Path) -> dict:
    if path.is_symlink() or not path.is_file():
        raise OSError("Expected a regular file, not a symlink or special file")
    with path.open("rb") as handle:
        size = handle.seek(0, 2)
        handle.seek(0)
        digest = file_digest(handle, "sha256").hexdigest()
    return {"bytes": size, "sha256": digest}


def inventory(folder: Path) -> dict:
    return {name: artifact_details(folder / name) for name in PREVIEW_ARTIFACTS}



def _unique_keys(pairs: list[tuple]) -> dict:
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"Duplicate review key: {key}")
        result[key] = value
    return result


def parse_review(raw: str) -> dict:
    """Decode a versioned report from any text source."""
    report = json.loads(raw, object_pairs_hook=_unique_keys)
    if (not isinstance(report, dict) or type(report.get("schema_version")) is not int
            or report["schema_version"] != PREVIEW_SCHEMA_VERSION):
        raise ValueError("Preview format is unsupported; export the job again")
    return report


def load_review(folder: Path) -> dict:
    """Read the versioned report without following symlinks."""
    path = folder / "review.json"
    try:
        if path.is_symlink() or not path.is_file():
            raise OSError("Expected a regular review.json file")
        return parse_review(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise ValueError(f"Could not read preview review.json: {exc}") from exc


def verify_preview(folder: Path) -> dict:
    """Check files against the export report; this is not a signature check."""
    return verify_inventory(folder, load_review(folder))


def validated_inventory(report: dict) -> dict:
    """Validate artifact metadata independently of where media is stored."""
    expected = report.get("artifacts")
    if not isinstance(expected, dict) or set(expected) != set(PREVIEW_ARTIFACTS):
        raise ValueError("Preview report is missing its artifact inventory; export again")
    for name in PREVIEW_ARTIFACTS:
        entry = expected[name]
        if (not isinstance(entry, dict) or set(entry) != {"bytes", "sha256"}
                or type(entry["bytes"]) is not int or entry["bytes"] < 0
                or not isinstance(entry["sha256"], str)
                or not re.fullmatch(r"[0-9a-f]{64}", entry["sha256"])):
            raise ValueError(f"Invalid artifact metadata for {name}")
    return expected


def verify_inventory(folder: Path, report: dict) -> dict:
    """Check the inventory from an already-loaded report."""
    expected = validated_inventory(report)
    for name in PREVIEW_ARTIFACTS:
        try:
            actual = artifact_details(folder / name)
        except OSError as exc:
            raise ValueError(f"Cannot read {name}: {exc}") from exc
        if actual != expected[name]:
            raise ValueError(f"Preview file differs from its recorded checksum or size: {name}")
    return expected
