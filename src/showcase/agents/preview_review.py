"""Review a verified local preview without loading the original job."""

import math
from pathlib import Path

from showcase.agents.preview_bundle import load_review, verify_inventory


def read_preview(folder: Path) -> dict:
    """Load and verify the exact same report snapshot."""
    report = load_review(folder)
    verify_inventory(folder, report)
    return report


def review_shots(report: dict) -> list[dict]:
    """Return display-safe shot metadata, rejecting incomplete reports."""
    shots = report.get("shots")
    if not isinstance(shots, list) or not shots:
        raise ValueError("Preview report has no shots")
    result = []
    for number, shot in enumerate(shots, 1):
        if (not isinstance(shot, dict)
                or any(not isinstance(shot.get(key), str) or not shot[key].strip()
                       for key in ("chapter", "kind", "text"))
                or any(type(shot.get(key)) is not bool for key in ("simulated", "missing"))
                or shot["missing"]):
            raise ValueError(f"Invalid or missing shot metadata at shot {number}")
        seconds = shot.get("seconds")
        if (type(seconds) not in (int, float) or not math.isfinite(seconds)
                or seconds <= 0 or round(seconds * 1000) <= 0):
            raise ValueError(f"Invalid duration at shot {number}")
        result.append({key: shot[key] for key in (
            "chapter", "kind", "text", "seconds", "simulated",
        )})
    return result


def timed_shots(shots: list[dict]) -> list[dict]:
    """Share the integer millisecond clock used by exported subtitles."""
    result = []
    start = 0
    for number, shot in enumerate(shots, 1):
        end = start + round(shot["seconds"] * 1000)
        result.append({**shot, "number": number, "start_ms": start, "end_ms": end})
        start = end
    return result


def chapters_for(shots: list[dict]) -> list[dict]:
    """Group consecutive shots by chapter; do not merge non-adjacent titles."""
    chapters = []
    for shot in shots:
        if not chapters or chapters[-1]["title"] != shot["chapter"]:
            chapters.append({
                "title": shot["chapter"], "start_ms": shot["start_ms"],
                "end_ms": shot["end_ms"], "shot_count": 0, "simulated_shot_count": 0,
            })
        chapter = chapters[-1]
        chapter["end_ms"] = shot["end_ms"]
        chapter["shot_count"] += 1
        chapter["simulated_shot_count"] += int(shot["simulated"])
    return chapters
