"""A deterministic narration draft shared by the pipeline and local exports."""

import json
import math
from pathlib import Path

from showcase.agents.demo.stage import DEMO_SCRIPT
from showcase.agents.demo.validate import problems
from showcase.agents.record.check import clip_problems
from showcase.agents.record.stage import CLIPS_MANIFEST


def timeline(root: Path) -> list[dict]:
    plan = json.loads((root / DEMO_SCRIPT).read_text(encoding="utf-8"))
    issues = problems(plan) or clip_problems(root)
    if issues:
        raise ValueError(issues[0])
    manifest = json.loads((root / CLIPS_MANIFEST).read_text(encoding="utf-8"))
    if manifest["project"] != plan["project"] or manifest["simulated"] != plan["simulated"]:
        raise ValueError("Plan and clips disagree. Re-record this job.")
    clips = {(c["chapter"], c["shot"]): c for c in manifest["clips"]}
    if len(clips) != len(manifest["clips"]):
        raise ValueError("Duplicate clip in manifest")
    rows = []
    for chapter in plan["chapters"]:
        for index, shot in enumerate(chapter["shots"], 1):
            clip = clips.pop((chapter["id"], index), None)
            if clip and (clip["kind"] != shot["kind"] or clip["what"] != shot["what"]):
                raise ValueError("Clip differs from the plan. Re-record this job.")
            missing = not clip and shot["kind"] in ("terminal", "code")
            simulated = bool(shot.get("simulated") or (clip and clip["simulated"])
                             or (plan["simulated"] and shot["kind"] == "terminal"))
            label = "Clip unavailable. " if missing else ""
            if simulated:
                label += "Simulated. "
            text = label + " ".join(shot["what"].split())
            length = float((clip or shot)["seconds"])
            if not math.isfinite(length) or not 0 <= length <= 3600:
                raise ValueError("Invalid shot duration")
            rows.append({
                "chapter": chapter["title"], "kind": shot["kind"], "text": text,
                "file": clip["file"] if clip else None, "simulated": simulated,
                "missing": missing, "seconds": max(2.0, length, len(text.split()) / 2.5),
            })
    if clips or not rows:
        raise ValueError("No matching timeline. Re-plan and record this job.")
    return rows
