"""Create private previews without changing the publishing or approval state."""

import json
import shutil
import subprocess
import tempfile
from pathlib import Path
from uuid import uuid4

from showcase.agents.captions import captions
from showcase.agents.encode import encode
from showcase.agents.media_check import inspect_video
from showcase.agents.preview_bundle import PREVIEW_SCHEMA_VERSION, inventory
from showcase.agents.timeline import timeline
from showcase.core.job import Job


def preview_prerequisites(job: Job, *, silent: bool, prepared: bool = False) -> None:
    """Check the recorded stage and the tools required for this voice mode."""
    if job.status_of("record") != "done":
        raise ValueError("Complete the record stage before exporting")
    tools = ["ffmpeg", "ffprobe"] + ([] if silent or prepared else ["espeak-ng"])
    missing = [name for name in tools if not shutil.which(name)]
    if missing:
        raise ValueError("Missing export tools: " + ", ".join(missing))


def preview_rows(root: Path) -> list[dict]:
    rows = timeline(root)
    missing = [f"{r['chapter']} (shot {i})" for i, r in enumerate(rows, 1) if r["missing"]]
    if missing:
        affected = ", ".join(missing[:5])
        suffix = f" and {len(missing) - 5} more" if len(missing) > 5 else ""
        raise ValueError(f"Missing clips: {affected}{suffix}. Check clips.json and record again.")
    return rows


def summarize_rows(rows: list[dict]) -> dict:
    return {
        "shot_count": len(rows),
        "simulated_shot_count": sum(row["simulated"] for row in rows),
        "duration_seconds": round(sum(row["seconds"] for row in rows), 3),
    }


def preflight_preview(job: Job, *, silent: bool = False) -> dict:
    """Validate export prerequisites without writing a preview."""
    preview_prerequisites(job, silent=silent)
    try:
        return summarize_rows(preview_rows(job.path))
    except (OSError, KeyError, TypeError, AttributeError) as exc:
        raise ValueError(f"Preview check failed: {exc}") from exc


def _bundle(out: Path, movie: Path, rows: list[dict], voice: str) -> None:
    streams = inspect_video(movie, sum(r["seconds"] for r in rows))
    out.mkdir()
    movie.rename(out / "showcase.mp4")
    (out / "showcase.srt").write_text(captions(rows), encoding="utf-8")
    (out / "showcase.vtt").write_text(captions(rows, web=True), encoding="utf-8")
    report = {
        "schema_version": PREVIEW_SCHEMA_VERSION,
        "voice": voice,
        "streams": streams,
        "shots": rows,
        "summary": summarize_rows(rows),
        "artifacts": inventory(out),
        "simulated": any(r["simulated"] for r in rows),
    }
    (out / "review.json").write_text(json.dumps(report, indent=2), encoding="utf-8")


def highlight_indices(rows: list[dict]) -> list[int]:
    """Keep whole shots, prioritizing the opening, closing and first shot of each kind."""
    first = {}
    for i, row in enumerate(rows, 1):
        first.setdefault(row["kind"], i)
    order = [1, len(rows), *first.values(), *range(1, len(rows) + 1)]
    remaining = 60000
    chosen = []
    for i in dict.fromkeys(order):
        duration = round(rows[i - 1]["seconds"] * 1000)
        if duration <= remaining:
            remaining -= duration
            chosen.append(i)
    return sorted(chosen)


def export_video(
    job: Job, *, silent: bool = False, audio_dir: Path | None = None,
    highlight: bool = False,
) -> Path:
    preview_prerequisites(job, silent=silent, prepared=audio_dir is not None)
    voice = "silent" if silent else ("espeak-ng" if audio_dir is None else job.voice)
    video = job.path / "video"
    video.mkdir(exist_ok=True)
    target = video / f"preview-{uuid4().hex[:12]}"
    try:
        rows = preview_rows(job.path)
        with tempfile.TemporaryDirectory(dir=video) as scratch:
            work = Path(scratch)
            encode(job.path, work, rows, silent, audio_dir=audio_dir)
            out = work / "bundle"
            _bundle(out, work / "showcase.mp4", rows, voice)
            if highlight:
                indices = highlight_indices(rows)
                if indices and len(indices) < len(rows):
                    from showcase.agents.encode import join_parts

                    join_parts(work, indices, "short.mp4")
                    _bundle(out / "highlight", work / "short.mp4",
                            [rows[i - 1] for i in indices], voice)
            out.rename(target)
    except subprocess.CalledProcessError as exc:
        detail = (exc.stderr or b"").decode(errors="replace")[-400:]
        raise ValueError(f"{exc.cmd[0]} failed: {detail}") from exc
    except (OSError, subprocess.TimeoutExpired, KeyError, TypeError, AttributeError) as exc:
        raise ValueError(f"Preview failed: {exc}") from exc
    return target
