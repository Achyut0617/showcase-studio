
import pytest

from showcase.agents.preview_bundle import artifact_details
from showcase.agents.release_check import RELEASE_FILES, release_inventory
from showcase.core.job import Job


@pytest.fixture
def job(tmp_path):
    job = Job.create("example", tmp_path / "jobs")
    job.preview = "preview-012345abcdef"
    folder = job.path / "video" / job.preview
    folder.mkdir()
    for name in RELEASE_FILES:
        (folder / name).write_bytes(name.encode())
    return job, folder


def test_release_inventory_excludes_non_review_files(job):
    job, folder = job
    (folder / "private.txt").write_text("not included")
    highlight = folder / "highlight"
    highlight.mkdir()
    for name in RELEASE_FILES:
        (highlight / name).write_bytes(name.encode())
    inventory = release_inventory(job)
    assert set(inventory) == {*RELEASE_FILES, *(f"highlight/{name}" for name in RELEASE_FILES)}
    assert inventory["highlight/showcase.mp4"] == artifact_details(highlight / "showcase.mp4")
