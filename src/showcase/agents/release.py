"""Package the reviewed media locally. Upload only on a separate explicit request."""

import json
import shutil
import tempfile
import zipfile
from pathlib import Path

from showcase.agents.preview_bundle import artifact_details
from showcase.agents.preview_review import inspect_preview
from showcase.agents.production import checked_review, preview_folder
from showcase.agents.release_check import release_inventory, verify_archive
from showcase.core.job import Job


def package(job: Job) -> Path:
    """Keep raw recordings, logs, credentials and job files out of the release."""
    from showcase.core.stages import read_approval

    approval = read_approval(job)
    if approval is None:
        raise ValueError("Approve the reviewed preview before packaging")
    digest = approval["review_digest"]
    expected = release_inventory(job)
    publish = job.publish_dir()
    target = release_path(job)
    with tempfile.TemporaryDirectory(dir=publish) as tmp:
        archive = Path(tmp) / "release.zip"
        with zipfile.ZipFile(archive, "w") as bundle:
            for name in expected:
                bundle.write(preview_folder(job) / name, name)
        verify_archive(archive, expected)
        if checked_review(job) != digest or read_approval(job) != approval:
            raise ValueError("Review or approval changed during packaging")
        archive.replace(target)
    return target



def release_path(job: Job) -> Path:
    """Locate the current pipeline ZIP, not an arbitrary path from job metadata."""
    folder = preview_folder(job)
    return job.publish_dir() / f"{folder.name}.zip"


def verify_release(job: Job) -> dict:
    """Validate the packaged release against the currently approved preview."""
    from showcase.core.stages import read_approval

    approval = read_approval(job)
    if job.status_of("publish") != "done" or approval is None:
        raise ValueError("Approve the reviewed preview and resume to package it first")
    path = release_path(job)
    expected = release_inventory(job)
    details = verify_archive(path, expected)
    if read_approval(job) != approval:
        raise ValueError("Review or approval changed during release verification")
    return {
        "archive": str(path),
        **details,
        "file_count": len(expected),
        "has_highlight": any(name.startswith("highlight/") for name in expected),
        "review_digest": approval["review_digest"],
    }


def upload_youtube(job: Job, token_file: Path) -> str:
    from showcase.agents.youtube import UploadUnconfirmed, upload_private
    from showcase.core.stages import read_approval

    if job.status_of("publish") != "done" or read_approval(job) is None:
        raise ValueError("Approve the reviewed preview and resume to package it before upload")
    checked_review(job)
    folder = preview_folder(job)
    movie = folder / "showcase.mp4"
    review = inspect_preview(folder)
    title = f"{job.project_name} | Project walkthrough"[:100]
    description = "Project walkthrough generated with Showcase Studio."
    if review["simulated_shot_count"]:
        description += " Simulated commands are labeled on screen."
    publish = job.publish_dir()
    with tempfile.TemporaryDirectory(dir=publish) as tmp:
        snapshot = Path(tmp) / "showcase.mp4"
        shutil.copyfile(movie, snapshot)
        sha = artifact_details(snapshot)["sha256"]
        if sha != artifact_details(movie)["sha256"] or read_approval(job) is None:
            raise ValueError("Preview changed during upload preparation")
        receipt = publish / f"youtube-{sha}.json"
        try:
            with receipt.open("x", encoding="utf-8") as out:
                json.dump({"status": "pending", "sha256": sha}, out)
        except FileExistsError as exc:
            raise ValueError(f"Upload already attempted. Check YouTube and {receipt}") from exc
        try:
            video_id = upload_private(snapshot, title, description, token_file)
        except UploadUnconfirmed:
            raise
        except ValueError:
            receipt.unlink()
            raise
        result = {"status": "private", "sha256": sha, "video_id": video_id}
        done = Path(tmp) / "receipt.json"
        done.write_text(json.dumps(result, indent=2), encoding="utf-8")
        done.replace(receipt)
    return video_id
