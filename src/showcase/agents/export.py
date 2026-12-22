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
from showcase.agents.timeline import timeline
from showcase.core.job import Job


def preview_prerequisites(job: Job, *, silent: bool) -> None:
    """Check the recorded stage and the tools required for this voice mode."""
    if job.status_of("record") != "done":
        raise ValueError("Complete the record stage before exporting")
    tools = ["ffmpeg", "ffprobe"] + ([] if silent else ["espeak-ng"])
    missing = [name for name in tools if not shutil.which(name)]
    if missing:
        raise ValueError("Missing export tools: " + ", ".join(missing))


def export_video(job: Job, *, silent: bool = False) -> Path:
    preview_prerequisites(job, silent=silent)
    video = job.path / "video"
    video.mkdir(exist_ok=True)
    target = video / f"preview-{uuid4().hex[:12]}"
    try:
        rows = timeline(job.path)
        if any(r["missing"] for r in rows):
            raise ValueError("Missing clips. Check clips.json and record again.")
        with tempfile.TemporaryDirectory(dir=video) as scratch:
            work = Path(scratch)
            encode(job.path, work, rows, silent)
            movie = work / "showcase.mp4"
            streams = inspect_video(movie, sum(r["seconds"] for r in rows))
            out = work / "bundle"
            out.mkdir()
            movie.rename(out / movie.name)
            (out / "showcase.srt").write_text(captions(rows), encoding="utf-8")
            (out / "showcase.vtt").write_text(captions(rows, web=True), encoding="utf-8")
            report = {"voice": "silent" if silent else "espeak-ng", "streams": streams,
                      "shots": rows, "simulated": any(r["simulated"] for r in rows)}
            (out / "review.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
            out.rename(target)
    except subprocess.CalledProcessError as exc:
        detail = (exc.stderr or b"").decode(errors="replace")[-400:]
        raise ValueError(f"{exc.cmd[0]} failed: {detail}") from exc
    except (OSError, subprocess.TimeoutExpired, KeyError, TypeError, AttributeError) as exc:
        raise ValueError(f"Preview failed: {exc}") from exc
    return target
