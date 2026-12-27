"""A deterministic narration draft shared by the pipeline and local exports."""

import json
import math
from pathlib import Path

from showcase.agents.demo.stage import DEMO_SCRIPT
from showcase.agents.demo.validate import problems
from showcase.agents.record.check import clip_problems
from showcase.agents.record.stage import CLIPS_MANIFEST
from showcase.agents.runner.redact import redact


def _line(shot: dict, plan: dict, code_map: dict) -> str:
    """Turn terse recorder directions into speech, preserving author edits."""
    if "narration" in shot:
        return shot["narration"]
    what = shot["what"]
    path = shot.get("path", "")
    summary = code_map.get("summary", {})
    if shot["kind"] == "title" and what == plan["project"]:
        return f"Welcome to {what.replace('-', ' ')}."
    if what.startswith("Source: https://github.com/"):
        return f"Explore the source on GitHub at {what.split('github.com/', 1)[1].rstrip('/')}."
    if what == f"Source: {plan['project']}":
        return f"Explore the {plan['project']} repository to try it yourself."
    if shot["kind"] == "diagram" and summary and what == "how the modules import each other":
        modules, edges = summary["modules"], summary["dependency_edges"]
        module_word = "module" if modules == 1 else "modules"
        import_word = "import" if edges == 1 else "imports"
        description = f"The code map tracks {modules} {module_word} and {edges} {import_word}."
        if edges:
            description += " Each arrow points to the module being imported."
        return description
    if shot["kind"] == "code":
        name = Path(path).name
        module = code_map.get("modules", {}).get(path, {})
        if what == f"{path}, used by many modules" and module:
            count = len(module.get("used_by", []))
            doc = module.get("doc")
            subject = "One module imports" if count == 1 else f"{count} modules import"
            line = f"{subject} {name}."
            if doc and len(doc) <= 110:
                line += f" {doc}"
            elif callers := module.get("used_by"):
                line += f" One example is {Path(callers[0]).name}."
            return line
        if what.startswith("pyproject script "):
            command = what.removeprefix("pyproject script ").strip("`")
            return f"When you run the {command} command, Python starts in {name}."
    if shot["kind"] == "terminal":
        if what == "start the project" and shot["command"].endswith(" --help"):
            return "This command asks the program to list its available options."
        if what in ("install the dependencies", "start the project", "run the tests"):
            return f"Use this command to {what}."
    return what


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
    analysis = root / "code_map.json"
    code_map = json.loads(analysis.read_text("utf-8")) if analysis.is_file() else {}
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
            text = label + redact(" ".join(_line(shot, plan, code_map).split()))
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
