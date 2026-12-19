"""Check a job's clips before the editor trusts them.

``clip_problems`` lists, in plain words, every clip that is missing, cannot be
parsed, is shorter than clips.json says, or is marked simulated without the
label on screen. An empty list means the clips are fine to edit into a video.
"""

from __future__ import annotations

import json
from pathlib import Path

from showcase.agents.record.cast import read_cast
from showcase.agents.record.stage import CLIPS_MANIFEST
from showcase.agents.record.terminal import SIMULATED_BANNER

TOLERANCE = 0.05  # seconds


def clip_problems(job_path: Path) -> list[str]:
    job_path = Path(job_path)
    path = job_path / CLIPS_MANIFEST
    if not path.is_file():
        return [f"no {CLIPS_MANIFEST} yet - record the clips first"]
    try:
        manifest = json.loads(path.read_text(encoding="utf-8"))
    except ValueError as exc:
        return [f"{CLIPS_MANIFEST} is not valid JSON: {exc}"]
    out = []
    for entry in manifest.get("clips", []):
        name = entry.get("file", "?")
        clip = (job_path / name).resolve()
        if job_path.resolve() not in clip.parents or not clip.is_file():
            out.append(f"{name}: missing")
            continue
        try:
            cast = read_cast(clip.read_text(encoding="utf-8"))
        except (ValueError, KeyError, TypeError) as exc:
            out.append(f"{name}: not a readable clip ({exc})")
            continue
        if cast.duration + TOLERANCE < float(entry.get("seconds", 0)):
            out.append(f"{name}: lasts {cast.duration:g}s, clips.json says "
                       f"{entry['seconds']:g}s")
        labelled = bool(cast.events) and cast.events[0][1].startswith(SIMULATED_BANNER)
        if entry.get("simulated") and not labelled:
            out.append(f"{name}: marked simulated but the label is not on screen")
        if manifest.get("simulated") and entry.get("kind") == "terminal" and not labelled:
            out.append(f"{name}: the run was simulated, so this clip must carry the label")
    return out
