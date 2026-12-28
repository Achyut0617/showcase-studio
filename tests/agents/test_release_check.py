import zipfile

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



@pytest.mark.parametrize("names, message", [
    (["a", "a"], "duplicate"),
    ([], "missing a"),
    (["a", "../secret"], "unexpected"),
    (["a", "extra/"], "unexpected"),
])
def test_archive_members_must_match_exactly(tmp_path, names, message):
    from showcase.agents.release_check import checked_members

    with zipfile.ZipFile(tmp_path / "release.zip", "w") as bundle:
        for name in names:
            if names.count(name) > 1 and name in bundle.namelist():
                with pytest.warns(UserWarning, match="Duplicate"):
                    bundle.writestr(name, b"test")
            else:
                bundle.writestr(name, b"test")
        with pytest.raises(ValueError, match=message):
            checked_members(bundle, {"a": {}})
