"""Read-only helpers for comparing a release with the reviewed files."""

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
