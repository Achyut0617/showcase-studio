import io
import zipfile

import pytest

from showcase.agents import unpack_release
from tests.agents.test_portable_release import (
    edition_entries,
    highlight_package_entries,
    write_zip,
)


def test_copy_member_streams_and_refuses_overwrite(tmp_path, monkeypatch):
    archive = tmp_path / "release.zip"
    write_zip(archive, {"showcase.mp4": b"abcdefgh"})
    target = tmp_path / "movie.mp4"
    monkeypatch.setattr(unpack_release, "CHUNK_BYTES", 2)
    with zipfile.ZipFile(archive) as bundle:
        entry = bundle.getinfo("showcase.mp4")
        unpack_release.copy_member(bundle, entry, target)
        assert target.read_bytes() == b"abcdefgh"
        with pytest.raises(FileExistsError):
            unpack_release.copy_member(bundle, entry, target)
    assert target.read_bytes() == b"abcdefgh"


@pytest.mark.parametrize("content", [b"x", b"12345"])
def test_copy_checks_declared_size(tmp_path, monkeypatch, content):
    archive = tmp_path / "release.zip"
    write_zip(archive, {"showcase.mp4": b"abc"})
    with zipfile.ZipFile(archive) as bundle:
        entry = bundle.getinfo("showcase.mp4")
        monkeypatch.setattr(bundle, "open", lambda *args: io.BytesIO(content))
        with pytest.raises(ValueError, match="size changed"):
            unpack_release.copy_member(bundle, entry, tmp_path / "movie.mp4")


def test_publish_staged_reserves_destination_without_overwrite(tmp_path):
    staged = tmp_path / "staging"
    staged.mkdir()
    (staged / "showcase.mp4").write_bytes(b"new")
    destination = tmp_path / "review"
    destination.mkdir()
    (destination / "showcase.mp4").write_bytes(b"existing")
    with pytest.raises(FileExistsError):
        unpack_release.publish_staged(staged, destination, ["showcase.mp4"])
    assert (destination / "showcase.mp4").read_bytes() == b"existing"


def test_publish_failure_rolls_back_partial_output(tmp_path, monkeypatch):
    staged = tmp_path / "staging"
    staged.mkdir()
    (staged / "highlight").mkdir()
    (staged / "showcase.mp4").write_bytes(b"main")
    (staged / "highlight/showcase.mp4").write_bytes(b"short")
    destination = tmp_path / "review"

    def fail(source, output, **kwargs):
        output.write(b"partial")
        if "highlight" in str(source.name):
            raise OSError("disk full")

    monkeypatch.setattr(unpack_release.shutil, "copyfileobj", fail)
    with pytest.raises(OSError, match="disk full"):
        unpack_release.publish_staged(
            staged, destination, ["showcase.mp4", "highlight/showcase.mp4"],
        )
    assert not destination.exists()


@pytest.mark.parametrize("highlight", [False, True])
def test_unpack_creates_exact_review_bundle(tmp_path, highlight):
    from showcase.agents.portable_release import verify_package
    from showcase.agents.preview_review import inspect_preview

    archive = tmp_path / "release.zip"
    entries = highlight_package_entries() if highlight else edition_entries()
    write_zip(archive, entries)
    destination = tmp_path / "review"
    digest = verify_package(archive)["sha256"]
    result = unpack_release.unpack_package(archive, destination, expected_sha256=digest)
    assert result["expected_sha256_matched"] and not result["approval_verified"]
    assert result["file_count"] == len(entries)
    assert {p.relative_to(destination).as_posix(): p.read_bytes()
            for p in destination.rglob("*") if p.is_file()} == entries
    assert inspect_preview(destination)["shot_count"] == (3 if highlight else 1)
    assert result["review_pages"]["main"] == str(destination / "review.html")
    if highlight:
        assert inspect_preview(destination / "highlight")["shot_count"] == 2
        assert result["review_pages"]["highlight"] == str(destination / "highlight/review.html")
    assert not list(tmp_path.glob(".showcase-unpack-*"))


def test_digest_mismatch_never_exposes_unpacked_files(tmp_path):
    archive = tmp_path / "release.zip"
    write_zip(archive, edition_entries())
    destination = tmp_path / "review"
    with pytest.raises(ValueError, match="does not match"):
        unpack_release.unpack_package(archive, destination, expected_sha256="0" * 64)
    assert not destination.exists()
    assert not list(tmp_path.glob(".showcase-unpack-*"))


@pytest.mark.parametrize("extra", ["../escape", "highlight/review.html", "/absolute"])
def test_unpack_refuses_unexpected_paths_without_writing(tmp_path, extra):
    archive = tmp_path / "release.zip"
    write_zip(archive, {**edition_entries(), extra: b"unsafe"})
    destination = tmp_path / "review"
    with pytest.raises(ValueError, match="inventory differs"):
        unpack_release.unpack_package(archive, destination)
    assert not destination.exists()
    assert not list(tmp_path.glob(".showcase-unpack-*"))
    assert not (tmp_path / "escape").exists()


def test_unpack_never_overwrites_destination_or_follows_symlink(tmp_path):
    archive = tmp_path / "release.zip"
    write_zip(archive, edition_entries())
    destination = tmp_path / "review"
    destination.mkdir()
    with pytest.raises(ValueError, match="already exists"):
        unpack_release.unpack_package(archive, destination)
    assert not list(destination.iterdir())
    alias = tmp_path / "alias"
    try:
        alias.symlink_to(destination, target_is_directory=True)
    except OSError:
        pytest.skip("symlinks unavailable")
    with pytest.raises(ValueError, match="already exists"):
        unpack_release.unpack_package(archive, alias)
    assert not list(destination.iterdir())


def test_unpack_respects_size_budget_and_existing_parent(tmp_path):
    archive = tmp_path / "release.zip"
    write_zip(archive, edition_entries())
    destination = tmp_path / "review"
    with pytest.raises(ValueError, match="unpacked size limit"):
        unpack_release.unpack_package(archive, destination, max_unpacked_bytes=1)
    with pytest.raises(ValueError, match="parent must already exist"):
        unpack_release.unpack_package(archive, destination / "nested")
    assert not destination.exists()
    assert not list(tmp_path.glob(".showcase-unpack-*"))


def test_unpack_staging_failure_cleans_up(tmp_path, monkeypatch):
    archive = tmp_path / "release.zip"
    write_zip(archive, edition_entries())
    destination = tmp_path / "review"

    def fail(bundle, entry, path):
        path.write_bytes(b"partial")
        raise OSError("disk full")

    monkeypatch.setattr(unpack_release, "copy_member", fail)
    with pytest.raises(ValueError, match="disk full"):
        unpack_release.unpack_package(archive, destination)
    assert not destination.exists()
    assert not list(tmp_path.glob(".showcase-unpack-*"))


def test_unpack_cli_reports_review_paths_and_never_overwrites(tmp_path, capsys):
    import json

    from showcase.cli import main

    archive = tmp_path / "release.zip"
    write_zip(archive, highlight_package_entries())
    destination = tmp_path / "review"
    assert main(["unpack-package", str(archive), str(destination), "--json"]) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["review_pages"]["main"] == str(destination / "review.html")
    assert result["review_pages"]["highlight"] == str(destination / "highlight/review.html")
    assert main(["unpack-package", str(archive), str(destination)]) == 2
    out = capsys.readouterr()
    assert "already exists" in out.err and not out.out
    other = tmp_path / "other"
    assert main(["unpack-package", str(archive), str(other), "--sha256", "0" * 64]) == 2
    assert not other.exists()
    assert "does not match" in capsys.readouterr().err


def test_unpack_cli_plain_output_is_actionable(tmp_path, capsys):
    from showcase.cli import main

    archive = tmp_path / "release.zip"
    write_zip(archive, edition_entries())
    destination = tmp_path / "review"
    assert main(["unpack-package", str(archive), str(destination)]) == 0
    output = capsys.readouterr().out
    assert "original job approval not checked" in output
    assert str(destination / "review.html") in output


def test_unpack_interrupt_does_not_suggest_job_resume(tmp_path, capsys, monkeypatch):
    from showcase import cli

    def interrupt(*args, **kwargs):
        raise KeyboardInterrupt

    monkeypatch.setattr(cli, "unpack_package", interrupt)
    assert cli.main(["unpack-package", "release.zip", str(tmp_path / "review")]) == 130
    assert "Retry the command" in capsys.readouterr().err
