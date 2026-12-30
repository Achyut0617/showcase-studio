import stat
import zipfile
from hashlib import sha256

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



@pytest.mark.parametrize("content, message", [(b"wrong", "checksum"), (b"x", "size")])
def test_verify_member_detects_changes(tmp_path, content, message):
    from showcase.agents.release_check import verify_member

    path = tmp_path / "release.zip"
    with zipfile.ZipFile(path, "w") as bundle:
        bundle.writestr("a", content)
    with zipfile.ZipFile(path) as bundle:
        with pytest.raises(ValueError, match=message):
            verify_member(bundle, bundle.getinfo("a"),
                          {"bytes": 5, "sha256": sha256(b"right").hexdigest()})


def test_verify_member_rejects_symlink(tmp_path):
    from showcase.agents.release_check import verify_member

    path = tmp_path / "release.zip"
    info = zipfile.ZipInfo("a")
    info.create_system = 3
    info.external_attr = (stat.S_IFLNK | 0o777) << 16
    with zipfile.ZipFile(path, "w") as bundle:
        bundle.writestr(info, b"file")
    with zipfile.ZipFile(path) as bundle:
        with pytest.raises(ValueError, match="not a regular file"):
            verify_member(bundle, bundle.getinfo("a"), {})



def test_verify_archive_validates_and_fingerprints_zip(job, tmp_path):
    from showcase.agents.release_check import verify_archive

    job, folder = job
    expected = release_inventory(job)
    path = tmp_path / "release.zip"
    with zipfile.ZipFile(path, "w") as bundle:
        for name in expected:
            bundle.write(folder / name, name)
    assert verify_archive(path, expected) == artifact_details(path)


@pytest.mark.parametrize("exists", [True, False])
def test_invalid_archive_error_is_actionable(tmp_path, exists):
    from showcase.agents.release_check import verify_archive

    path = tmp_path / "release.zip"
    if exists:
        path.write_bytes(b"not a zip")
    with pytest.raises(ValueError, match="release archive|Release archive"):
        verify_archive(path, {})



def test_verify_archive_detects_replacement_while_reading(job, tmp_path, monkeypatch):
    from showcase.agents import release_check

    job, folder = job
    expected = release_inventory(job)
    path = tmp_path / "release.zip"
    with zipfile.ZipFile(path, "w") as bundle:
        for name in expected:
            bundle.write(folder / name, name)
    original = release_check.file_digest

    def replace_during_hash(stream, algorithm):
        result = original(stream, algorithm)
        replacement = tmp_path / "other.zip"
        replacement.write_bytes(b"changed")
        replacement.replace(path)
        return result

    monkeypatch.setattr(release_check, "file_digest", replace_during_hash)
    with pytest.raises(ValueError, match="changed during verification"):
        release_check.verify_archive(path, expected)



def test_rejects_unsupported_compression(tmp_path):
    from showcase.agents.release_check import verify_member

    path = tmp_path / "release.zip"
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_BZIP2) as bundle:
        bundle.writestr("a", b"test")
    with zipfile.ZipFile(path) as bundle:
        with pytest.raises(ValueError, match="Unsupported release compression"):
            verify_member(bundle, bundle.getinfo("a"), {})



def test_check_member_refuses_encrypted_metadata():
    from showcase.agents.release_check import check_member

    entry = zipfile.ZipInfo("review.json")
    entry.flag_bits = 1
    with pytest.raises(ValueError, match="encrypted"):
        check_member(entry)



def test_scan_archive_returns_result_and_digest(tmp_path):
    from showcase.agents.release_check import scan_archive

    path = tmp_path / "release.zip"
    with zipfile.ZipFile(path, "w") as bundle:
        bundle.writestr("a", b"hello")
    details, members = scan_archive(path, lambda bundle: bundle.namelist())
    assert details == artifact_details(path)
    assert members == ["a"]


def test_scan_archive_refuses_symlink_to_original(tmp_path):
    from showcase.agents.release_check import scan_archive

    path = tmp_path / "release.zip"
    with zipfile.ZipFile(path, "w") as bundle:
        bundle.writestr("a", b"hello")
    alias = tmp_path / "alias.zip"
    try:
        alias.symlink_to(path)
    except OSError:
        pytest.skip("symlinks unavailable")
    with pytest.raises(ValueError, match="not a regular file"):
        scan_archive(alias, lambda bundle: None)


def test_scan_detects_in_place_change_even_if_mtime_restored(tmp_path):
    import os

    from showcase.agents.release_check import scan_archive

    path = tmp_path / "release.zip"
    with zipfile.ZipFile(path, "w") as bundle:
        bundle.writestr("a", b"hello")
    old = path.stat()

    def mutate(bundle):
        with path.open("r+b") as stream:
            stream.write(b"XX")
        os.utime(path, ns=(old.st_atime_ns, old.st_mtime_ns))

    with pytest.raises(ValueError, match="changed during verification"):
        scan_archive(path, mutate)
