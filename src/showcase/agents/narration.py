"""Write draft artifacts without a model, voice sample or media toolchain."""

import json

from showcase.agents.captions import captions
from showcase.agents.timeline import timeline
from showcase.core.job import Job


class WriteScriptStage:
    name = "write_script"

    def run(self, job: Job) -> None:
        rows = timeline(job.path)
        folder = job.path / "narration"
        folder.mkdir(exist_ok=True)
        (folder / "timeline.json").write_text(json.dumps(rows, indent=2), encoding="utf-8")
        lines = [f"{i}. {r['chapter']} — {r['text']}" for i, r in enumerate(rows, 1)]
        (folder / "script.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
        (folder / "draft.srt").write_text(captions(rows), encoding="utf-8")
        (folder / "draft.vtt").write_text(captions(rows, web=True), encoding="utf-8")
        missing = sum(r["missing"] for r in rows)
        log = f"{len(rows)} cues, {missing} missing clips. Review narration/script.txt\n"
        (job.path / "logs/write_script.log").write_text(log, encoding="utf-8")
