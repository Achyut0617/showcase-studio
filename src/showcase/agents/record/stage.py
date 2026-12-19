"""The record stage: write a clip for every terminal and code shot in demo_script.json.

Clips go to ``clips/`` as asciicast v2 files, listed in ``clips.json`` in plan
order with how long each lasts and whether it is simulated. Terminal clips
replay what the run stage captured; nothing is run again here. Title and
diagram shots are left to the editor stage.
"""

from __future__ import annotations

import json
import os
import shutil
from pathlib import Path

from showcase.agents.demo.stage import DEMO_SCRIPT
from showcase.agents.demo.validate import problems
from showcase.agents.docs.writer import load_analysis
from showcase.agents.record.codeview import CodeViewError, code_clip
from showcase.agents.record.terminal import TYPING_CPS, simulated_clip, terminal_clip
from showcase.core.job import Job

CLIPS_DIR = "clips"
CLIPS_MANIFEST = "clips.json"
RECORDED_KINDS = ("terminal", "code")
MIN_CPS, MAX_CPS = 5, 60


def _cps_from_env() -> float:
    """SHOWCASE_TYPING_CPS: how fast commands are typed in clips; a typo fails with its name."""
    raw = (os.environ.get("SHOWCASE_TYPING_CPS") or f"{TYPING_CPS:g}").strip()
    try:
        cps = float(raw)
    except ValueError:
        raise ValueError(f"SHOWCASE_TYPING_CPS must be a number, got {raw!r}") from None
    if not MIN_CPS <= cps <= MAX_CPS:
        raise ValueError(f"SHOWCASE_TYPING_CPS must be {MIN_CPS} to {MAX_CPS} characters "
                         f"a second, got {cps:g}")
    return cps


def _steps_by_command(run_report: dict | None) -> dict[str, dict]:
    steps = (run_report or {}).get("steps", [])
    return {s["command"].strip(): s for s in steps
            if isinstance(s, dict) and isinstance(s.get("command"), str)}


def _slug(text: str) -> str:
    keep = "".join(c if c.isalnum() else "-" for c in text.lower()).strip("-")
    return "-".join(filter(None, keep.split("-")))[:30] or "chapter"


class RecordStage:
    name = "record"

    def __init__(self, typing_cps: float | None = None) -> None:
        self._cps = typing_cps or _cps_from_env()

    def run(self, job: Job) -> None:
        path = job.path / DEMO_SCRIPT
        if not path.is_file():
            raise ValueError(f"{DEMO_SCRIPT} not found - run the plan_demo stage first")
        data = json.loads(path.read_text(encoding="utf-8"))
        found = problems(data)
        if found:
            raise ValueError(f"{DEMO_SCRIPT} has {len(found)} problem(s), first: {found[0]} "
                             f"(see `showcase demo {job.path} --check`)")
        analysis = load_analysis(job.path)
        out = job.path / CLIPS_DIR
        shutil.rmtree(out, ignore_errors=True)  # a re-record never mixes old and new clips
        out.mkdir()
        clips, skipped = self._record_all(data, analysis, out)
        manifest = {"project": data["project"], "simulated": data["simulated"],
                    "clips": clips, "skipped": skipped,
                    "total_seconds": round(sum(c["seconds"] for c in clips), 1)}
        (job.path / CLIPS_MANIFEST).write_text(json.dumps(manifest, indent=2), "utf-8")
        self._log(job, manifest)

    def _record_all(self, data: dict, analysis, out: Path) -> tuple[list[dict], list[dict]]:
        steps = _steps_by_command(analysis.run_report)
        reason = data.get("simulated_reason")
        clips, skipped = [], []
        for ci, chapter in enumerate(data["chapters"], start=1):
            for si, shot in enumerate(chapter["shots"], start=1):
                if shot["kind"] not in RECORDED_KINDS:
                    continue
                seconds = float(shot.get("seconds") or 0) or 5.0
                name = f"{ci:02d}-{_slug(chapter['id'])}-{si:02d}.cast"
                entry = {"chapter": chapter["id"], "shot": si, "kind": shot["kind"],
                         "what": shot["what"], "file": f"{CLIPS_DIR}/{name}"}
                try:
                    cast, simulated = self._clip(shot, steps, analysis.repo, reason, seconds)
                except CodeViewError as exc:
                    skipped.append({**entry, "why": str(exc)})
                    continue
                (out / name).write_text(cast.to_text(), encoding="utf-8")
                clips.append({**entry, "seconds": cast.duration, "simulated": simulated})
        return clips, skipped

    def _clip(self, shot: dict, steps: dict, repo: Path, reason, seconds: float):
        if shot["kind"] == "code":
            return code_clip(repo, shot["path"], seconds), False
        command = shot["command"].strip()
        step = steps.get(command)
        if shot.get("simulated") or step is None:
            why = reason if step is not None or reason else "the run report has no such step"
            return simulated_clip(command, why, seconds, cps=self._cps), True
        return terminal_clip(command, step, seconds, cps=self._cps), False

    def _log(self, job: Job, manifest: dict) -> None:
        sim = sum(1 for c in manifest["clips"] if c["simulated"])
        lines = [f"record: {len(manifest['clips'])} clip(s), {manifest['total_seconds']:g}s"
                 + (f", {sim} labelled simulated" if sim else "")]
        for c in manifest["clips"]:
            flag = "  simulated" if c["simulated"] else ""
            lines.append(f"  {c['file']:<34} {c['seconds']:>5g}s{flag}")
        for s in manifest["skipped"]:
            lines.append(f"  [skipped] {s['chapter']} shot {s['shot']}: {s['why']}")
        (job.path / "logs" / f"{self.name}.log").write_text("\n".join(lines) + "\n", "utf-8")
