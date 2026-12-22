"""Keep the local preview inventory consistent between export and verification."""

from hashlib import file_digest
from pathlib import Path

PREVIEW_ARTIFACTS = ("showcase.mp4", "showcase.srt", "showcase.vtt")
PREVIEW_SCHEMA_VERSION = 1


def artifact_details(path: Path) -> dict:
    with path.open("rb") as handle:
        size = handle.seek(0, 2)
        handle.seek(0)
        digest = file_digest(handle, "sha256").hexdigest()
    return {"bytes": size, "sha256": digest}


def inventory(folder: Path) -> dict:
    return {name: artifact_details(folder / name) for name in PREVIEW_ARTIFACTS}
