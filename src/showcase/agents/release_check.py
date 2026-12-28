"""Read-only helpers for comparing a release with the reviewed files."""

import zipfile
from pathlib import Path

from showcase.agents.preview_bundle import PREVIEW_ARTIFACTS, artifact_details
from showcase.agents.production import editions, preview_folder
from showcase.core.job import Job

RELEASE_FILES = (*PREVIEW_ARTIFACTS, "review.json", "review.html")


def release_inventory(job: Job) -> dict[str, dict]:
    """Only these reviewed members may leave a job in a release archive."""
    root = preview_folder(job)
    return {
        (folder / name).relative_to(root).as_posix(): artifact_details(folder / name)
        for folder in editions(job)
        for name in RELEASE_FILES
    }



def checked_members(bundle: zipfile.ZipFile, expected: dict) -> list[zipfile.ZipInfo]:
    """Reject ambiguous or unexpected paths; no extraction is ever performed."""
    entries = bundle.infolist()
    names = [entry.filename for entry in entries]
    if len(names) != len(set(names)):
        raise ValueError("Release contains duplicate member names")
    missing = set(expected) - set(names)
    unexpected = set(names) - set(expected)
    if missing or unexpected:
        detail = []
        if missing:
            detail.append("missing " + ", ".join(sorted(missing)))
        if unexpected:
            detail.append("unexpected " + ", ".join(repr(name) for name in sorted(unexpected)))
        raise ValueError("Release inventory differs: " + "; ".join(detail))
    return entries
