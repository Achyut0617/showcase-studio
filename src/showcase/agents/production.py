"""Resumable narration, local editing and technical review."""

import hashlib
import json
import re
import subprocess
import tempfile
from pathlib import Path

from showcase.agents.captions import captions
from showcase.agents.export import export_video, preview_rows
from showcase.agents.media_check import inspect_video
from showcase.agents.preview_bundle import artifact_details
from showcase.agents.preview_review import inspect_preview
from showcase.agents.review_page import render_review, write_review_page
from showcase.agents.speech import synthesize
from showcase.core.job import Job


def _audio_manifest(job: Job, folder: Path, rows: list[dict]) -> dict:
    files = {} if job.voice == "silent" else {
        str(i): artifact_details(folder / f"{i}.wav") for i in range(1, len(rows) + 1)
    }
    return {"voice": job.voice, "rows": rows, "files": files}


class VoiceStage:
    name = "voice"

    def __init__(self, *, personal: bool = False):
        self.personal = personal

    def run(self, job: Job) -> None:
        if job.voice == "xtts" and not self.personal:
            raise ValueError("Personal narration requires explicit --voice xtts on resume")
        rows = preview_rows(job.path)
        root = job.path / "narration"
        if json.loads((root / "timeline.json").read_text("utf-8")) != rows:
            raise ValueError("Timeline changed. Reset from write_script before synthesizing")
        with tempfile.TemporaryDirectory(dir=root) as scratch:
            work = Path(scratch)
            try:
                synthesize(rows, work, job.voice)
            except subprocess.SubprocessError as exc:
                raise ValueError(f"{job.voice} could not render narration: {exc}") from exc
            manifest = _audio_manifest(job, work, rows)
            for i in manifest["files"]:
                (work / f"{i}.wav").replace(root / f"{i}.wav")
            (work / "audio.json").write_text(json.dumps(manifest, indent=2), "utf-8")
            (work / "audio.json").replace(root / "audio.json")
        log = f"{job.voice}: {len(rows)} shots. See narration/audio.json\n"
        (job.path / "logs/voice.log").write_text(log, "utf-8")


class EditVideoStage:
    name = "edit_video"

    def run(self, job: Job) -> None:
        audio = job.path / "narration"
        try:
            manifest = json.loads((audio / "audio.json").read_text("utf-8"))
            expected = _audio_manifest(job, audio, preview_rows(job.path))
        except (OSError, ValueError) as exc:
            raise ValueError(f"Check recordings and reset from write_script: {exc}") from exc
        if expected != manifest:
            raise ValueError("Audio or timeline changed. Reset from write_script")
        folder = export_video(job, silent=job.voice == "silent", audio_dir=audio, highlight=True)
        job.preview = folder.name
        (job.path / "logs/edit_video.log").write_text(f"Rendered {folder}\n", "utf-8")


def preview_folder(job: Job) -> Path:
    if not isinstance(job.preview, str) or not re.fullmatch(r"preview-[0-9a-f]{12}", job.preview):
        raise ValueError("No pipeline preview. Reset this job from write_script and resume")
    folder = job.path / "video" / job.preview
    if folder.resolve() != job.path.resolve() / "video" / job.preview:
        raise ValueError("Preview must be inside the job")
    return folder


def editions(job: Job) -> list[Path]:
    main = preview_folder(job)
    short = main / "highlight"
    if short.resolve() != main.resolve() / "highlight":
        raise ValueError("Invalid highlight path")
    return [main, short] if short.is_dir() else [main]


def review_digest(job: Job) -> str:
    """Bind the review to the reports, their verified media and the displayed pages."""
    digest = hashlib.sha256(json.dumps([job.project_name, job.preview]).encode("utf-8"))
    for folder in editions(job):
        inspect_preview(folder)
        for name in ("review.json", "review.html"):
            digest.update(artifact_details(folder / name)["sha256"].encode("ascii"))
    return digest.hexdigest()


def _decode(movie: Path, silent: bool) -> None:
    """Decode the entire file, checking for errors and empty narration."""
    result = subprocess.run(
        ["ffmpeg", "-nostdin", "-hide_banner", "-nostats", "-xerror", "-i", str(movie),
         "-af", "volumedetect", "-f", "null", "-"],
        timeout=600, capture_output=True, check=True,
    )
    peak = re.search(rb"max_volume:\s+(-?[\d.]+) dB", result.stderr)
    if not silent and (not peak or float(peak[1]) <= -90):
        raise ValueError("Narrated video has no audible sound")


class ReviewStage:
    name = "review"

    def run(self, job: Job) -> None:
        lines = []
        for folder in editions(job):
            review = inspect_preview(folder)
            if review["voice"] != job.voice:
                raise ValueError("Unexpected voice in rendered preview")
            for ext in ("srt", "vtt"):
                text = (folder / f"showcase.{ext}").read_text("utf-8")
                if text != captions(review["shots"], web=ext == "vtt"):
                    raise ValueError(f"{ext} captions disagree with rendered shots")
            movie = folder / "showcase.mp4"
            inspect_video(movie, review["duration_ms"] / 1000)
            _decode(movie, job.voice == "silent")
            page = folder / "review.html"
            if not page.exists():
                write_review_page(folder)
            elif page.is_symlink() or page.read_text("utf-8") != render_review(review):
                raise ValueError(f"Unexpected review page. Move {page} aside and resume")
            lines.append(f"{page}: checksums, streams, decode and captions passed. "
                         f"{review['simulated_shot_count']} simulated shots.")
        job.review_digest = review_digest(job)
        (job.path / "logs/review.log").write_text("\n".join(lines) + "\n", "utf-8")


def checked_review(job: Job) -> str:
    if job.status_of("review") != "done" or not job.review_digest:
        raise ValueError("Complete the review stage before approval. "
                         "For older jobs, reset from write_script and resume")
    if job.review_digest != review_digest(job):
        raise ValueError("Reviewed files changed. Reset from edit_video and review again")
    return job.review_digest
