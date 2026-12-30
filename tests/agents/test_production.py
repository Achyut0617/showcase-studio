"""Exercise the actual pipeline, with media and network adapters isolated where indicated."""

import json
import shutil
import subprocess
import zipfile
from unittest.mock import Mock

import pytest

from showcase.agents import production, youtube
from showcase.agents.export import highlight_indices
from showcase.agents.preview_bundle import PREVIEW_ARTIFACTS
from showcase.agents.preview_review import inspect_preview
from showcase.agents.production import checked_review, preview_folder
from showcase.cli import main
from showcase.core.job import Job
from showcase.core.orchestrator import approve, reset, run_job
from showcase.core.stages import default_stages, read_approval


@pytest.fixture
def job(tmp_path, sample_source):
    return Job.create(sample_source, tmp_path / "jobs")


@pytest.fixture
def reviewed(job, fake_media):
    assert run_job(job, default_stages()) == "waiting_approval"
    return Job.load(job.path)


def test_no_early_approval(job):
    with pytest.raises(ValueError, match="review stage"):
        approve(job)
    assert not (job.path / "publish/approval.json").exists()


def test_approval_covers_media_and_only_reviewed_files_are_packaged(reviewed):
    job = reviewed
    folder = preview_folder(job)
    (folder / "private.txt").write_text("omit this")
    approve(job)
    assert read_approval(job)["review_digest"] == checked_review(job)
    assert run_job(job, default_stages()) == "done"
    archive, = job.publish_dir().glob("*.zip")
    with zipfile.ZipFile(archive) as bundle:
        assert set(bundle.namelist()) == {*PREVIEW_ARTIFACTS, "review.json", "review.html"}
        assert bundle.read("showcase.mp4") == (folder / "showcase.mp4").read_bytes()


@pytest.mark.parametrize("name", ["review.html", "showcase.mp4", "showcase.vtt", "review.json"])
def test_modified_edition_never_publishes(reviewed, name):
    approve(reviewed)
    (preview_folder(reviewed) / name).write_bytes(b"changed")
    assert read_approval(reviewed) is None
    assert run_job(reviewed, default_stages()) == "waiting_approval"
    assert not list(reviewed.publish_dir().glob("*.zip"))
    with pytest.raises(ValueError):
        approve(reviewed)


def test_job_metadata_and_replaced_report_invalidate_approval(reviewed):
    approve(reviewed)
    reviewed.project_name = "new-name"
    assert read_approval(reviewed) is None
    with pytest.raises(ValueError, match="changed"):
        approve(reviewed)


@pytest.mark.parametrize("command", ["demo", "record"])
def test_regenerating_content_reopens_the_video(reviewed, command):
    approve(reviewed)
    path = str(reviewed.path)
    assert main([command, path, "--check"]) == 0
    assert read_approval(reviewed)
    assert main([command, path]) == 0
    current = Job.load(reviewed.path)
    assert current.preview is None and current.review_digest is None
    assert current.status_of("write_script") == "pending"
    assert read_approval(current) is None


def test_voice_selection_survives_resume_and_changes_require_reset(job, fake_media):
    path = str(job.path)
    assert main(["resume", path, "--voice", "silent", "--until", "voice"]) == 0
    assert main(["resume", path, "--voice", "espeak-ng"]) == 2
    assert main(["resume", path]) == 0
    job = Job.load(job.path)
    assert inspect_preview(preview_folder(job))["voice"] == "silent"
    assert not list((job.path / "narration").glob("*.wav"))
    reset(job, "voice")
    assert main(["resume", path, "--voice", "espeak-ng"]) == 0
    assert (job.path / "narration/1.wav").exists()


def test_xtts_needs_explicit_opt_in_at_synthesis(job, fake_media, monkeypatch):
    path = str(job.path)
    assert main(["resume", path, "--voice", "xtts", "--until", "write_script"]) == 0
    original = production.synthesize
    synthesize = Mock(side_effect=original)
    monkeypatch.setattr(production, "synthesize", synthesize)
    assert main(["resume", path]) == 1
    synthesize.assert_not_called()
    assert main(["resume", path, "--voice", "xtts"]) == 0
    synthesize.assert_called_once()
    folder = preview_folder(Job.load(job.path))
    assert inspect_preview(folder)["voice"] == "xtts"
    assert "Personal XTTS" in (folder / "review.html").read_text(encoding="utf-8")


def test_audio_edits_after_voice_stage_block_encoding(job, fake_media):
    assert run_job(job, default_stages(), until="voice") == "stopped"
    (job.path / "narration/1.wav").write_bytes(b"modified")
    assert run_job(job, default_stages()) == "failed"
    assert "changed" in job.stages["edit_video"]["error"]
    assert not job.preview


def test_narration_override_and_local_privacy(job, fake_media):
    assert run_job(job, default_stages(), until="record") == "stopped"
    plan = job.path / "demo_script.json"
    data = json.loads(plan.read_text(encoding="utf-8"))
    data["chapters"][0]["shots"][0]["narration"] = "Custom introduction."
    plan.write_text(json.dumps(data), encoding="utf-8")
    assert run_job(job, default_stages()) == "waiting_approval"
    script = (job.path / "narration/script.txt").read_text(encoding="utf-8")
    assert job.source not in script and "Custom introduction." in script
    assert inspect_preview(preview_folder(job))["shots"][0]["text"] == "Custom introduction."


def test_highlight_keeps_complete_shots_in_order():
    rows = [{"kind": kind, "seconds": n} for kind, n in [
        ("title", 5), ("code", 23), ("code", 20), ("terminal", 20), ("title", 12),
    ]]
    assert highlight_indices(rows) == [1, 2, 4, 5]
    assert highlight_indices(rows[:2]) == [1, 2]


def test_private_upload_checks_approval_and_prevents_duplicates(reviewed, monkeypatch):
    args = ["upload-youtube", str(reviewed.path), "--token-file", "unused"]
    upload = Mock(return_value="private-id")
    monkeypatch.setattr(youtube, "upload_private", upload)
    assert main(args) == 2
    approve(reviewed)
    assert main(args) == 2
    assert run_job(reviewed, default_stages()) == "done"
    upload.assert_not_called()
    assert main(args) == 0
    assert main(args) == 2
    upload.assert_called_once()
    receipt, = reviewed.publish_dir().glob("youtube-*.json")
    assert json.loads(receipt.read_text())["video_id"] == "private-id"


def test_upload_preflight_failure_is_retryable_ambiguous_result_is_not(reviewed, monkeypatch):
    approve(reviewed)
    assert run_job(reviewed, default_stages()) == "done"
    args = ["upload-youtube", str(reviewed.path), "--token-file", "unused"]
    upload = Mock(side_effect=[ValueError("no token"), youtube.UploadUnconfirmed("timeout")])
    monkeypatch.setattr(youtube, "upload_private", upload)
    assert main(args) == 2
    assert not list(reviewed.publish_dir().glob("youtube-*.json"))
    assert main(args) == 2
    assert main(args) == 2
    assert upload.call_count == 2


def test_review_fails_on_inaudible_narration(tmp_path, monkeypatch):
    result = subprocess.CompletedProcess([], 0, stderr=b"max_volume: -91.0 dB")
    monkeypatch.setattr(production.subprocess, "run", lambda *a, **kw: result)
    production._decode(tmp_path / "movie.mp4", silent=True)
    with pytest.raises(ValueError, match="audible"):
        production._decode(tmp_path / "movie.mp4", silent=False)


@pytest.mark.skipif(not all(shutil.which(tool) for tool in ("ffmpeg", "ffprobe", "espeak-ng")),
                    reason="needs FFmpeg and eSpeak NG")
def test_real_narrated_walkthrough_and_highlight(job):
    assert run_job(job, default_stages(), until="record") == "stopped"
    plan = job.path / "demo_script.json"
    data = json.loads(plan.read_text(encoding="utf-8"))
    for chapter in data["chapters"]:
        if chapter["id"] in ("intro", "outro"):
            chapter["shots"][0]["seconds"] = 28
    plan.write_text(json.dumps(data), encoding="utf-8")
    assert run_job(job, default_stages()) == "waiting_approval", job.stages
    folder = preview_folder(job)
    assert inspect_preview(folder)["duration_ms"] > 60000
    short = folder / "highlight"
    assert 0 < inspect_preview(short)["duration_ms"] <= 60000
    assert (short / "review.html").is_file()
    assert checked_review(job)
    approve(job)
    assert run_job(job, default_stages()) == "done"
    archive, = job.publish_dir().glob("*.zip")
    with zipfile.ZipFile(archive) as release:
        assert "highlight/showcase.mp4" in release.namelist()
    from showcase.agents.release import verify_release

    verified = verify_release(job)
    assert verified["has_highlight"] and verified["file_count"] == 10
    from showcase.agents.portable_release import verify_package

    portable = verify_package(archive, expected_sha256=verified["sha256"])
    assert portable["expected_sha256_matched"]
    assert portable["editions"]["main"]["duration_ms"] > 60000
    assert portable["editions"]["highlight"]["duration_ms"] <= 60000
    destination = job.path / "received"
    assert main(["unpack-package", str(archive), str(destination),
                 "--sha256", verified["sha256"]]) == 0
    for original, received in ((folder, destination), (short, destination / "highlight")):
        assert inspect_preview(original) == inspect_preview(received)
        production.inspect_video(
            received / "showcase.mp4", inspect_preview(received)["duration_ms"] / 1000,
        )
        production._decode(received / "showcase.mp4", silent=False)
    # A ZIP can be readable but still contain unreviewed bytes.
    tampered = archive.with_suffix(".new")
    with zipfile.ZipFile(archive) as original, zipfile.ZipFile(tampered, "w") as changed:
        for name in original.namelist():
            content = original.read(name)
            if name == "highlight/showcase.srt":
                content = bytes([content[0] ^ 1]) + content[1:]
            changed.writestr(name, content)
    tampered.replace(archive)
    with pytest.raises(ValueError, match="checksum changed: highlight/showcase.srt"):
        verify_release(job)
    with pytest.raises(ValueError, match="checksum changed: highlight/showcase.srt"):
        verify_package(archive)
    (short / "showcase.srt").write_text("changed")
    assert read_approval(job) is None



def test_packaging_validates_archive_before_replacing_existing_release(reviewed, monkeypatch):
    from showcase.agents import release

    approve(reviewed)
    first = release.package(reviewed)
    before = first.read_bytes()

    def reject(*args):
        raise ValueError("injected archive corruption")

    monkeypatch.setattr(release, "verify_archive", reject)
    with pytest.raises(ValueError, match="archive corruption"):
        release.package(reviewed)
    assert first.read_bytes() == before



def test_direct_package_cannot_bypass_approval(reviewed):
    from showcase.agents.release import package

    with pytest.raises(ValueError, match="Approve"):
        package(reviewed)
    assert not list(reviewed.publish_dir().glob("*.zip"))


def test_package_refuses_withdrawn_approval(reviewed, monkeypatch):
    from showcase.agents import release

    approve(reviewed)
    original = release.verify_archive

    def withdraw(*args):
        result = original(*args)
        (reviewed.publish_dir() / "approval.json").unlink()
        return result

    monkeypatch.setattr(release, "verify_archive", withdraw)
    with pytest.raises(ValueError, match="approval changed"):
        release.package(reviewed)
    assert not list(reviewed.publish_dir().glob("*.zip"))



def test_verify_release_is_read_only_and_binds_to_review(reviewed):
    from showcase.agents.release import release_path, verify_release

    approve(reviewed)
    assert run_job(reviewed, default_stages()) == "done"
    path = release_path(reviewed)
    before = path.read_bytes()
    result = verify_release(reviewed)
    assert result["file_count"] == 5 and result["has_highlight"] is False
    assert result["review_digest"] == checked_review(reviewed)
    assert result["bytes"] == len(before)
    assert path.read_bytes() == before
    (reviewed.publish_dir() / "approval.json").unlink()
    with pytest.raises(ValueError, match="Approve"):
        verify_release(reviewed)



def test_verify_release_command_reports_checksum_and_errors(reviewed, capsys):
    from showcase.agents.release import release_path

    approve(reviewed)
    assert run_job(reviewed, default_stages()) == "done"
    assert main(["verify-release", str(reviewed.path), "--json"]) == 0
    result = json.loads(capsys.readouterr().out)
    assert len(result["sha256"]) == 64
    assert result["file_count"] == 5
    assert main(["verify-release", str(reviewed.path)]) == 0
    assert "release verified: 5 files" in capsys.readouterr().out
    release_path(reviewed).write_bytes(b"bad zip")
    assert main(["verify-release", str(reviewed.path), "--json"]) == 2
    out = capsys.readouterr()
    assert "release archive" in out.err and not out.out



def test_corrupt_package_blocks_upload_before_auth(reviewed, monkeypatch, capsys):
    from showcase.agents import youtube
    from showcase.agents.release import release_path

    approve(reviewed)
    assert run_job(reviewed, default_stages()) == "done"
    release_path(reviewed).write_bytes(b"not a release")
    upload = Mock()
    monkeypatch.setattr(youtube, "upload_private", upload)
    assert main(["upload-youtube", str(reviewed.path), "--token-file", "unused"]) == 2
    assert "release archive" in capsys.readouterr().err
    upload.assert_not_called()
    assert not list(reviewed.publish_dir().glob("youtube-*.json"))



def test_status_distinguishes_packaged_and_missing_release(reviewed, capsys):
    from showcase.agents.release import release_path

    approve(reviewed)
    assert run_job(reviewed, default_stages()) == "done"
    assert main(["status", str(reviewed.path), "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["release"]["present"] is True
    release_path(reviewed).unlink()
    assert main(["status", str(reviewed.path)]) == 0
    assert "local release missing" in capsys.readouterr().out
    assert main(["status", str(reviewed.path), "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["release"]["present"] is False


@pytest.mark.skipif(not all(shutil.which(tool) for tool in ("ffmpeg", "ffprobe")),
                    reason="needs FFmpeg and FFprobe")
def test_real_silent_package_recipient_roundtrip(job, capsys):
    assert main(["resume", str(job.path), "--voice", "silent"]) == 0
    job = Job.load(job.path)
    assert job.status_of("review") == "done"
    approve(job)
    assert run_job(job, default_stages()) == "done"
    archive, = job.publish_dir().glob("*.zip")
    capsys.readouterr()
    assert main(["verify-package", str(archive), "--json"]) == 0
    result = json.loads(capsys.readouterr().out)
    destination = job.path / "received"
    assert main(["unpack-package", str(archive), str(destination),
                 "--sha256", result["sha256"], "--json"]) == 0
    received = json.loads(capsys.readouterr().out)
    assert received["expected_sha256_matched"]
    assert inspect_preview(destination) == inspect_preview(preview_folder(job))
    review = inspect_preview(destination)
    production.inspect_video(destination / "showcase.mp4", review["duration_ms"] / 1000)
    production._decode(destination / "showcase.mp4", silent=True)
